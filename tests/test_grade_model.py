import joblib
import numpy as np
import pytest

from graide.cli import DEFAULT_CHECKPOINT
from graide.config import GRADE_CLASSES
from graide.features import measure_side
from graide.features.corners import CORNER, corner_vector, normalise_corner, patches
from graide.features.model import (
    FORMAT,
    _cross_validate,
    constant_baselines,
    load_grade_model,
    score_to_probabilities,
)


def _card():
    image = np.full((880, 630, 3), (40, 200, 240), np.uint8)
    image[28:-28, 28:-28] = (120, 80, 60)
    image[:6, 600:] = (0, 0, 255)  # mark the top-right corner
    return image


def test_corners_are_rotated_to_the_top_left():
    image = _card()
    corners, edges = patches(image, measure_side(image).starts)
    assert len(corners) == 4 and len(edges) == 12
    assert all(c.shape[:2] == (CORNER, CORNER) for c in corners)
    # The red mark on the top edge near the top-right corner ends up on the left edge after rotation.
    assert (corners[1][:, :6, 2] == 255).any()


def test_outside_the_rounded_corner_is_blacked_out():
    crop = np.tile(
        np.linspace(100, 250, CORNER, dtype=np.uint8)[None, :, None], (CORNER, 1, 3)
    )
    out = normalise_corner(crop)
    assert out[0, 0].max() == 0 and out[CORNER // 2, CORNER // 2].max() > 0


def test_score_becomes_ordered_probabilities():
    p = score_to_probabilities(3.0, 1.0)
    assert np.isclose(p.sum(), 1.0)
    assert p.argmax() == 3 and p[2] > p[0] and p[4] > p[0]


def test_bundled_grade_v3_checkpoint_contract():
    bundle = joblib.load(DEFAULT_CHECKPOINT)
    assert (
        tuple(bundle["class_order"])
        == GRADE_CLASSES
        == ("6_or_below", "7", "8", "9", "10")
    )
    assert bundle["model"].n_features_in_ == 2048
    assert bundle["photo_offset"].shape == (2048,)
    assert callable(load_grade_model(DEFAULT_CHECKPOINT))


def test_corner_vector_orders_mean_and_max_per_side():
    front = np.repeat(np.arange(1, 5)[:, None], 512, axis=1)
    back = front + 10
    vector = corner_vector({"front": {"corners": front}, "back": {"corners": back}})
    assert vector.shape == (2048,)
    np.testing.assert_array_equal(vector, np.repeat([2.5, 4, 12.5, 14], 512))


def test_grade_checkpoint_rejects_missing_and_unknown_files(tmp_path):
    path = tmp_path / "checkpoint.joblib"
    with pytest.raises(FileNotFoundError):
        load_grade_model(path)
    joblib.dump({"format": "unknown"}, path)
    with pytest.raises(ValueError, match="Not a GrAIde grade model"):
        load_grade_model(path)


def test_bundled_grade_model_rejects_unreadable_image(tmp_path):
    predict = load_grade_model(DEFAULT_CHECKPOINT)
    with pytest.raises(ValueError, match="Could not read the front image"):
        predict(tmp_path / "missing.jpg", tmp_path / "also-missing.jpg")


def test_corner_probabilities_penalize_grades_above_centering_cap(
    tmp_path, monkeypatch
):
    class ConstantRegressor:
        def predict(self, values):
            return np.full(len(values), 4.0)

    measurement = measure_side(_card())
    embedding = {
        side: {"measurement": measurement, "corners": np.zeros((4, 512))}
        for side in ("front", "back")
    }
    bundle = {
        "format": FORMAT,
        "model": ConstantRegressor(),
        "residual_sd": 1.0,
        "cross_validation": {"exact_accuracy": 0.2, "within_one_bin_accuracy": 0.7},
        "cards": 165,
    }
    monkeypatch.setattr(joblib, "load", lambda _path: bundle)
    monkeypatch.setattr("graide.features.model.card_embedding", lambda *_: embedding)
    monkeypatch.setattr("graide.explainability.centering_cap", lambda _: 9)
    monkeypatch.setattr("graide.explainability.annotate", lambda *_, **__: None)
    predict = load_grade_model(DEFAULT_CHECKPOINT)
    result = predict(tmp_path / "front.jpg", tmp_path / "back.jpg")
    weights = score_to_probabilities(4.0, 1.0)
    weights[-1] *= 0.25
    probabilities = result["probabilities"]
    assert tuple(probabilities) == GRADE_CLASSES
    assert result["card_stats"]["centering_cap"] == 9
    np.testing.assert_allclose(list(probabilities.values()), weights / weights.sum())


def test_resnet_initialization_error_is_retryable(monkeypatch):
    from types import SimpleNamespace

    import torchvision.models

    from graide.features import corners

    monkeypatch.setattr(corners, "_network", None)
    network = SimpleNamespace(eval=lambda: None, fc=None)
    attempts = 0

    def initialize(*, weights):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise OSError("offline")
        return network

    monkeypatch.setattr(torchvision.models, "resnet18", initialize)
    with pytest.raises(corners.CornerModelError, match="internet connection"):
        corners._net()
    assert corners._net() is network
    assert corners._net() is network
    assert attempts == 2


def test_constant_baselines_and_lowest_bin_distances():
    # Mode = 10 and mean bin = 2 (PSA 8). The lowest bin is index 0.
    truth = np.array([0, 0, 1, 3, 4, 4, 4])
    assert constant_baselines(truth) == {
        "always_most_common_grade": {
            "exact_accuracy": 3 / 7,
            "within_one_bin_accuracy": 4 / 7,
            "bin_mae": 12 / 7,
        },
        "always_middle_grade": {
            "exact_accuracy": 0.0,
            "within_one_bin_accuracy": 2 / 7,
            "bin_mae": 12 / 7,
        },
    }


def test_repeated_cross_validation_keeps_artwork_out_of_training():
    class CheckGroups:
        def fit(self, inputs, labels):
            self.groups = set(inputs[:, 0])
            return self

        def predict(self, inputs):
            assert self.groups.isdisjoint(inputs[:, 0])
            return inputs[:, 1]

    groups = np.repeat(np.arange(25), 2)
    truth = groups % len(GRADE_CLASSES)
    features = np.column_stack((groups, truth))
    scores = _cross_validate(features, truth, groups, lambda _: CheckGroups(), False)
    assert scores == _cross_validate(
        features, truth, groups, lambda _: CheckGroups(), False
    )
    assert scores == {
        "exact_accuracy": 1.0,
        "within_one_bin_accuracy": 1.0,
        "bin_mae": 0.0,
    }
