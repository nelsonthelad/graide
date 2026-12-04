import hashlib
import json
from copy import deepcopy
from pathlib import Path

import pytest

from graide.collection.validate import load_validated_manifest
from graide.config import GRADE_CLASSES, grade_to_class
from graide.evaluation.__main__ import main
from graide.evaluation.baseline import evaluate_majority
from graide.evaluation.metrics import score_predictions
from graide.evaluation.splits import audit_assignments, build_split


class DatasetFixture:
    """Small v1 data set with real checksummed image files."""

    def __init__(self, root):
        self.root = root
        (root / "images").mkdir()
        self.images = {}
        self.rows = []
        self.next_certificate = 100_000_000

    def card(self, card_id, grade=None, *, identity=None, artwork=None):
        identity_id = identity or f"print-{card_id}"
        if not any(row.get("printed_identity_id") == identity_id for row in self.rows):
            self.rows.append(
                {
                    "record_type": "printed_identity",
                    "printed_identity_id": identity_id,
                    "set_code": "synthetic",
                    "card_number": identity_id,
                    "language": "en",
                    "variant_code": "standard",
                    "artwork_group_id": artwork or identity_id,
                }
            )
        row = {
            "record_type": "physical_card",
            "physical_card_id": card_id,
            "printed_identity_id": identity_id,
        }
        if grade is not None:
            row.update(
                psa_grade=grade,
                psa_class=grade_to_class(grade),
                psa_certificate=str(self.next_certificate),
            )
            self.next_certificate += 1
        self.rows.append(row)

    def capture(
        self,
        card_id,
        capture_id=None,
        *,
        source="psa_scan",
        front=None,
        back=None,
        quarantine=False,
    ):
        capture_id = capture_id or f"scan-{card_id}"
        images = {}
        for side, name in (("front", front), ("back", back)):
            name = name or f"{capture_id}-{side}"
            if name not in self.images:
                path = f"images/{name}.pgm"
                pixels = f"P2\n# {name}\n2 2\n255\n0 10 20 30\n".encode()
                (self.root / path).write_bytes(pixels)
                self.images[name] = {
                    "path": path,
                    "sha256": hashlib.sha256(pixels).hexdigest(),
                }
            images[side] = self.images[name]
        row = {
            "record_type": "capture",
            "physical_card_id": card_id,
            "capture_id": capture_id,
            "source": source,
            "provenance": "synthetic:fixture",
            "date": "2026-12-04",
            "date_kind": "retrieved",
            "status": "complete",
            "images": images,
        }
        if quarantine:
            row.update(status="quarantined", quarantine_reason="synthetic review")
        self.rows.append(row)

    def write(self, name="manifest.jsonl", *, reverse=False):
        path = self.root / name
        rows = reversed(self.rows) if reverse else self.rows
        path.write_text(
            "".join(json.dumps({"schema_version": 1, **row}) + "\n" for row in rows),
            encoding="utf-8",
        )
        return path


@pytest.fixture
def example(tmp_path):
    data = DatasetFixture(tmp_path)
    for index in range(25):
        card_id = f"ordinary-{index:02}"
        data.card(card_id, 6 + index % 5)
        data.capture(card_id)
    data.card("same-print", 7, identity="print-ordinary-00")
    data.capture("same-print")
    data.capture("same-print", "repeat-same-print")
    data.card("same-art", 8, artwork="print-ordinary-00")
    data.capture("same-art", front="bridge")
    data.card("same-bytes", 9)
    data.capture("same-bytes", back="bridge")
    data.card("owned", 10)
    data.capture("owned", front="reserved")
    data.capture("owned", "phone-owned", source="phone_slab")
    data.card("owned-hash-neighbor", 6)
    data.capture("owned-hash-neighbor", back="reserved")
    data.card("raw")
    data.capture("raw", source="phone_raw")
    data.card("quarantined", 9)
    data.capture("quarantined", quarantine=True)
    data.card("listing", 8)
    data.capture("listing", source="ebay")
    return data


def test_grouping_and_seed_reproducibility(example):
    manifest = load_validated_manifest(example.write(), example.root)
    shuffled = load_validated_manifest(
        example.write("reverse.jsonl", reverse=True), example.root
    )
    split = build_split(manifest, seed=13)
    assert build_split(manifest, seed=13) == split
    assert split["manifest_sha256"] != shuffled.sha256
    assert build_split(shuffled, seed=13)["assignments"] == split["assignments"]
    assert build_split(manifest, seed=42)["assignments"] != split["assignments"]

    cards = split["assignments"]["physical_cards"]
    captures = split["assignments"]["captures"]
    assert (
        len(
            {
                cards[key]
                for key in ("ordinary-00", "same-print", "same-art", "same-bytes")
            }
        )
        == 1
    )
    assert (
        captures["scan-same-print"]
        == captures["repeat-same-print"]
        == cards["same-print"]
    )
    assert split["audit"]["cross_partition_overlaps"] == 0
    assert split["audit"]["repeated_image_hashes"] == 2
    assert cards["owned"] == cards["owned-hash-neighbor"] == "phone_eval"
    assert cards["raw"] == cards["quarantined"] == cards["listing"] == "excluded"
    assert split["samples"]["phone"] == [
        {"sample_id": "owned", "capture_id": "phone-owned", "psa_class": "10"}
    ]
    assert split["samples"]["phone_matched_scan"] == [
        {"sample_id": "owned", "capture_id": "scan-owned", "psa_class": "10"},
    ]
    assert all(split["samples"][partition] for partition in ("train", "val", "test"))
    scored_ids = [
        sample["sample_id"]
        for partition in ("train", "val", "test")
        for sample in split["samples"][partition]
    ]
    assert len(scored_ids) == len(set(scored_ids)) == 28
    assert "owned" not in scored_ids and "owned-hash-neighbor" not in scored_ids


def test_independent_audit_reports_cross_partition_keys(example):
    manifest = load_validated_manifest(example.write(), example.root)
    assignments = deepcopy(build_split(manifest)["assignments"])
    original = assignments["physical_cards"]["ordinary-00"]
    other = "test" if original != "test" else "train"
    assignments["physical_cards"]["same-print"] = other
    assignments["physical_cards"]["same-bytes"] = other
    assignments["captures"]["scan-same-bytes"] = other
    with pytest.raises(ValueError) as raised:
        audit_assignments(manifest, assignments)
    assert "printed_identity_id 'print-ordinary-00'" in str(raised.value)
    assert "physical_card_id 'same-print'" in str(raised.value)
    assert "capture_id 'scan-same-print'" in str(raised.value)
    assert "sha256" in str(raised.value)


@pytest.mark.parametrize(
    ("groups", "nonempty"),
    [
        (0, set()),
        (1, {"train"}),
        (2, {"train", "test"}),
        (3, {"train", "val", "test"}),
    ],
)
def test_tiny_pilot_keeps_groups_intact_and_reports_missing_coverage(
    tmp_path, groups, nonempty
):
    data = DatasetFixture(tmp_path)
    for index in range(groups):
        data.card(f"card-{index}", 9)
        data.capture(f"card-{index}")
    split = build_split(load_validated_manifest(data.write(), tmp_path))
    assert {
        name for name in ("train", "val", "test") if split["samples"][name]
    } == nonempty
    assert split["coverage"]["eligible_groups"] == groups
    assert split["coverage"]["limitations"]
    summary, _ = evaluate_majority(split)
    assert summary["metrics"]["val"]["status"] == (
        "available" if groups == 3 else "unavailable"
    )


def test_quarantined_phone_capture_still_reserves_related_scan(tmp_path):
    data = DatasetFixture(tmp_path)
    data.card("owned", 9)
    data.capture("owned")
    data.capture("owned", "phone-incomplete", source="phone_slab", quarantine=True)
    split = build_split(load_validated_manifest(data.write(), tmp_path))
    assert split["assignments"]["captures"]["scan-owned"] == "phone_eval"
    assert (
        split["samples"]["train"]
        == split["samples"]["phone"]
        == split["samples"]["phone_matched_scan"]
        == []
    )


def test_empty_training_never_guesses_probabilities(tmp_path):
    data = DatasetFixture(tmp_path)
    data.card("owned", 7)
    data.capture("owned", source="phone_slab")
    split = build_split(load_validated_manifest(data.write(), tmp_path))
    summary, predictions = evaluate_majority(split)
    assert summary["majority_class"] is None
    assert summary["training_probabilities"] is None
    assert summary["metrics"]["phone"]["support"] == 1
    assert summary["metrics"]["phone"]["status"] == "unavailable"
    assert predictions["phone"] == []


def test_majority_uses_training_labels_only_and_ties_follow_class_order():
    samples = {
        "train": [
            {"sample_id": "a", "psa_class": "8"},
            {"sample_id": "b", "psa_class": "7"},
        ],
        "val": [{"sample_id": "v", "psa_class": "8"}],
        "test": [{"sample_id": "t", "psa_class": "9"}],
        "phone": [{"sample_id": "p", "psa_class": "10"}],
        "phone_matched_scan": [{"sample_id": "p", "psa_class": "10"}],
    }
    split = {"samples": samples, "coverage": {"limitations": []}}
    summary, predictions = evaluate_majority(split)
    assert summary["majority_class"] == "7"
    assert summary["training_probabilities"] == [0, 0.5, 0.5, 0, 0]
    assert summary["metrics"]["val"]["exact_accuracy"] == 0
    for cohort in ("val", "test", "phone", "phone_matched_scan"):
        samples[cohort][0]["psa_class"] = "7"
    changed, changed_predictions = evaluate_majority(split)
    assert predictions == changed_predictions
    assert changed["training_class_counts"] == summary["training_class_counts"]
    assert changed["metrics"]["val"]["exact_accuracy"] == 1


def prediction(sample_id, index):
    return {
        "sample_id": sample_id,
        "probabilities": [int(i == index) for i in range(5)],
    }


def test_metrics_match_hand_computation_and_align_by_id():
    scores = score_predictions(
        {"a": "6_or_below", "b": "8", "c": "10"},
        [prediction("c", 1), prediction("a", 1), prediction("b", 2)],
    )
    assert scores["support"] == 3
    assert scores["exact_accuracy"] == pytest.approx(1 / 3)
    assert scores["within_one_bin_accuracy"] == pytest.approx(2 / 3)
    assert scores["bin_mae"] == pytest.approx(4 / 3)
    assert list(scores["class_counts"].values()) == [1, 0, 1, 0, 1]
    assert scores["confusion_matrix"] == [
        [0, 1, 0, 0, 0],
        [0, 0, 0, 0, 0],
        [0, 0, 1, 0, 0],
        [0, 0, 0, 0, 0],
        [0, 1, 0, 0, 0],
    ]


@pytest.mark.parametrize(
    ("predictions", "error"),
    [
        ([], "Missing predictions"),
        ([prediction("unexpected", 0)], "Unexpected prediction sample ID"),
        ([prediction("a", 0), prediction("a", 1)], "Duplicate prediction"),
        ([{"sample_id": "a", "probabilities": [1, 0]}], "Invalid probability vector"),
        (
            [{"sample_id": "a", "probabilities": [1, 1, 0, 0, 0]}],
            "Invalid probability vector",
        ),
        (
            [{"sample_id": "a", "probabilities": [float("nan"), 0, 0, 0, 0]}],
            "Invalid probability vector",
        ),
        (
            [{"sample_id": "a", "probabilities": [True, 0, 0, 0, 0]}],
            "Invalid probability vector",
        ),
    ],
)
def test_scoring_rejects_misaligned_predictions(predictions, error):
    with pytest.raises(ValueError, match=error):
        score_predictions({"a": "7"}, predictions)


def test_scoring_rejects_different_class_order():
    with pytest.raises(ValueError, match="Prediction class order"):
        score_predictions(
            {"a": "7"}, [prediction("a", 1)], class_order=GRADE_CLASSES[::-1]
        )


def test_cli_freezes_splits_and_exports_fingerprinted_report(example, capsys):
    path = example.write()
    split_path = example.root / "data/splits/frozen.json"
    summary_path = example.root / "results/metrics/majority.json"
    predictions_path = example.root / "results/predictions/majority.json"
    input_args = ["--manifest", str(path), "--data-root", str(example.root)]
    split_args = ["split", *input_args, "--output", str(split_path)]
    baseline_args = [
        "baseline",
        *input_args,
        "--split",
        str(split_path),
        "--output",
        str(summary_path),
        "--predictions",
        str(predictions_path),
    ]
    assert main(split_args) == 0
    frozen = split_path.read_bytes()
    assert main(split_args) == 0
    assert main([*split_args, "--seed", "8"]) == 1
    assert "already frozen" in capsys.readouterr().err
    assert split_path.read_bytes() == frozen

    assert main(baseline_args) == 0
    summary = json.loads(summary_path.read_text())
    prediction_bytes = predictions_path.read_bytes()
    predictions = json.loads(prediction_bytes)
    assert summary["manifest_schema_version"] == 1
    assert summary["manifest_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert (
        summary["split_sha256"]
        == hashlib.sha256(frozen).hexdigest()
        == predictions["split_sha256"]
    )
    assert summary["predictions_sha256"] == hashlib.sha256(prediction_bytes).hexdigest()
    assert predictions["class_order"] == list(GRADE_CLASSES)
    artifact = json.loads(frozen)
    for cohort, rows in predictions["cohorts"].items():
        assert [row["sample_id"] for row in rows] == [
            sample["sample_id"] for sample in artifact["samples"][cohort]
        ]
        assert all(sum(row["probabilities"]) == pytest.approx(1) for row in rows)

    artifact["assignments"]["captures"]["phone-owned"] = "train"
    split_path.write_text(json.dumps(artifact), encoding="utf-8")
    assert main(baseline_args) == 1
    assert "differs from the frozen assignments" in capsys.readouterr().err
    assert predictions_path.read_bytes() == prediction_bytes
    split_path.write_bytes(frozen)
    with path.open("ab") as stream:
        stream.write(b"\n")
    assert main(baseline_args) == 1
    assert "manifest fingerprint does not match" in capsys.readouterr().err


def test_validate_manifest_with_existing_synthetic_files():
    root = Path(__file__).resolve().parents[1] / "data"
    manifest = load_validated_manifest(root / "manifests/synthetic.v1.jsonl", root)
    split = build_split(manifest)
    assert split["assignments"]["captures"]["raw-incomplete"] == "phone_eval"
    assert split["samples"]["phone_matched_scan"][0]["capture_id"] == "psa-scan"
    assert split["samples"]["train"] == []
