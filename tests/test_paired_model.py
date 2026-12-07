import hashlib
import json

import pytest
import torch
from PIL import Image, ImageDraw, PngImagePlugin

from graide.app.capture import Capture
from graide.app.grading import grade_capture
from graide.config import GRADE_CLASSES
from graide.evaluation.__main__ import main as split_main
from graide.models import load_paired_model, paired, training
from graide.models.__main__ import main as model_main
from graide.models.data import load_prepared_dataset
from graide.preprocessing.__main__ import main as preprocess_main

QUAD = [[10, 8], [129, 8], [129, 174], [10, 174]]


def _synthetic_capture(root, capture_id, grade):
    images = {}
    for side, inset in (("front", 7), ("back", 14)):
        path = root / f"{capture_id}-{side}.png"
        image = Image.new("RGB", (140, 180), (40, 40, 40))
        draw = ImageDraw.Draw(image)
        background = (230, 42, 35) if grade == 7 else (28, 100, 225)
        draw.rectangle((10, 8, 129, 174), fill=background)
        draw.rectangle(
            (10 + inset, 36, 112, 141), fill=tuple(c // 2 for c in background)
        )
        pnginfo = PngImagePlugin.PngInfo()
        pnginfo.add_text("fixture", f"{capture_id}:{side}")
        image.save(path, pnginfo=pnginfo)
        images[side] = {
            "path": path.name,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    return images


@pytest.fixture(scope="module")
def prepared_fixture(tmp_path_factory):
    root = tmp_path_factory.mktemp("paired-fixture")
    manifest = root / "manifest.jsonl"
    overrides = {}
    rows = []
    for i in range(10):
        grade = 7 if i % 2 == 0 else 9
        identity, card, capture = f"print-{i}", f"card-{i}", f"scan-{i}"
        rows.extend(
            [
                {
                    "record_type": "printed_identity",
                    "printed_identity_id": identity,
                    "set_code": "synthetic",
                    "card_number": str(i),
                    "language": "en",
                    "variant_code": "standard",
                    "artwork_group_id": identity,
                },
                {
                    "record_type": "physical_card",
                    "physical_card_id": card,
                    "printed_identity_id": identity,
                    "psa_certificate": f"00{i}",
                    "psa_grade": grade,
                    "psa_class": str(grade),
                },
                {
                    "record_type": "capture",
                    "physical_card_id": card,
                    "capture_id": capture,
                    "source": "psa_scan",
                    "provenance": "synthetic:smoke",
                    "date": "2026-12-04",
                    "date_kind": "retrieved",
                    "status": "complete",
                    "images": _synthetic_capture(root, capture, grade),
                },
            ]
        )
        overrides[capture] = {side: QUAD for side in ("front", "back")}
    manifest.write_text(
        "".join(json.dumps({"schema_version": 1, **row}) + "\n" for row in rows)
    )
    split = root / "split.json"
    source = ["--manifest", str(manifest), "--data-root", str(root)]
    assert split_main(["split", *source, "--output", str(split)]) == 0
    overrides_file = root / "overrides.json"
    overrides_file.write_text(json.dumps(overrides))
    assert (
        preprocess_main(
            [
                *source,
                "--output-dir",
                str(root / "interim"),
                "--overrides",
                str(overrides_file),
                "--review-limit",
                "0",
            ]
        )
        == 0
    )
    (summary,) = (root / "interim").glob("*/summary.json")
    return root, manifest, split, summary


def _input_args(fixture):
    root, manifest, split, summary = fixture
    return [
        "--manifest",
        str(manifest),
        "--data-root",
        str(root),
        "--split",
        str(split),
        "--preprocessing-summary",
        str(summary),
    ]


def _read(path):
    return json.loads(path.read_bytes())


def test_training_evaluation_and_demo_smoke(prepared_fixture, tmp_path, monkeypatch):
    root, manifest, split, summary = prepared_fixture
    metadata = _read(summary)
    frozen = _read(split)
    # Record a review case in an otherwise ready run to exercise the shared subset.
    removed_samples = [frozen["samples"][cohort][0] for cohort in ("train", "test")]
    rejected = {sample["capture_id"] for sample in removed_samples}
    for row in metadata["captures"]:
        if row["capture_id"] in rejected:
            row.update(status="review")
    reviewed_summary = summary.with_name("smoke-summary.json")
    reviewed_summary.write_text(json.dumps(metadata))
    fixture = (root, manifest, split, reviewed_summary)
    inputs = _input_args(fixture)
    dataset = load_prepared_dataset(manifest, root, split, reviewed_summary)
    sample = dataset.samples["train"][0]
    observed = None
    original_save = training.save_checkpoint

    def observe_save(path, model, info):
        nonlocal observed
        observed = paired.predict_pair(model, sample.front, sample.back, "cpu")
        original_save(path, model, info)

    monkeypatch.setattr(training, "save_checkpoint", observe_save)
    original_threads = torch.get_num_threads()
    torch.set_num_threads(2)
    try:
        run = tmp_path / "train"
        assert (
            model_main(
                [
                    "train",
                    *inputs,
                    "--output-dir",
                    str(run),
                    "--scratch",
                    "--epochs",
                    "8",
                    "--batch-size",
                    "8",
                    "--learning-rate",
                    "0.001",
                ]
            )
            == 0
        )
        report = _read(run / "training.json")
        assert (
            report["best_epoch"]
            == min(report["history"], key=lambda item: item["validation_loss"])["epoch"]
        )
        assert report["history"][-1]["train_loss"] < 0.1
        assert (
            report["support"]["train"]["eligible"]
            == len(frozen["samples"]["train"]) - 1
        )
        checkpoint = run / "best.pt"
        predict = load_paired_model(checkpoint)
        probabilities = predict(sample.front, sample.back)["probabilities"]
        assert tuple(probabilities) == GRADE_CLASSES
        assert sum(probabilities.values()) == pytest.approx(1)
        assert list(probabilities.values()) == pytest.approx(observed)
        assert max(probabilities, key=probabilities.get) == sample.psa_class

        scores = tmp_path / "scores"
        assert (
            model_main(
                [
                    "evaluate",
                    *inputs,
                    "--checkpoint",
                    str(checkpoint),
                    "--output-dir",
                    str(scores),
                ]
            )
            == 0
        )
        evaluation = _read(scores / "evaluation.json")
        assert (
            evaluation["resnet18_metrics"]["test"]["support"]
            == len(frozen["samples"]["test"]) - 1
        )
        assert (
            evaluation["majority"]["training_class_counts"]
            == report["training_class_counts"]
        )
        prediction_files = [
            _read(scores / f"{model}-predictions.json")
            for model in ("resnet18", "majority")
        ]
        for doc in prediction_files:
            assert doc["class_order"] == list(GRADE_CLASSES)
            assert "train" not in doc["cohorts"]
            assert [row["sample_id"] for row in doc["cohorts"]["test"]] == [
                member.sample_id for member in dataset.samples["test"]
            ]
        assert evaluation["resnet18_metrics"]["phone"]["status"] == "unavailable"

        def rectified(**kwargs):
            for side, image in (("front", sample.front), ("back", sample.back)):
                (kwargs["output_dir"] / f"{side}.png").write_bytes(image.read_bytes())
            return {"rectified_paths": {"front": "front.png", "back": "back.png"}}

        monkeypatch.setattr(
            "graide.app.grading.preprocessing.preprocess_capture", rectified
        )
        demo = grade_capture(
            Capture("synthetic", {}), checkpoint, tmp_path / "demo", lambda _: None
        )
        assert [entry["value"] for entry in demo["probabilities"]] == pytest.approx(
            observed
        )
        assert demo["criteria"] == demo["annotations"] == []

        # A checkpoint must no longer score if the eligible/preprocessed input snapshot changes.
        assert (
            model_main(
                [
                    "evaluate",
                    *_input_args(prepared_fixture),
                    "--checkpoint",
                    str(checkpoint),
                    "--output-dir",
                    str(tmp_path / "different-summary"),
                ]
            )
            == 1
        )
    finally:
        torch.set_num_threads(original_threads)


def test_rejects_changed_rectified_file(prepared_fixture):
    root, manifest, split, summary = prepared_fixture
    dataset = load_prepared_dataset(manifest, root, split, summary)
    front = dataset.samples["val"][0].front
    original = front.read_bytes()
    try:
        front.write_bytes(original + b"modified")
        with pytest.raises(ValueError, match="rectified image checksum mismatch"):
            load_prepared_dataset(manifest, root, split, summary)
    finally:
        front.write_bytes(original)


def test_no_validation_pairs_produces_report_without_checkpoint(
    prepared_fixture, tmp_path
):
    root, manifest, split, summary = prepared_fixture
    data = load_prepared_dataset(manifest, root, split, summary)
    data.samples["val"] = []
    output = tmp_path / "unavailable"
    assert not training.train(data, output, training.TrainingConfig())
    assert not (output / "best.pt").exists()
    assert _read(output / "training.json")["status"] == "unavailable"
