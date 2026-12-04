import json
from pathlib import Path

import pytest

from graide.collection.validate import main, validate_dataset

DATA = Path(__file__).resolve().parents[1] / "data"
MANIFEST = DATA / "manifests" / "synthetic.v1.jsonl"
ANNOTATIONS = DATA / "annotations" / "synthetic.v1.jsonl"
INVALID_MANIFEST = Path(__file__).with_name("fixtures") / "invalid_manifest.v1.jsonl"


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def write_rows(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def cli_args(manifest=MANIFEST):
    return ["--manifest", str(manifest), "--annotations", str(ANNOTATIONS), "--data-root", str(DATA)]


def test_synthetic_examples(capsys):
    result = validate_dataset(MANIFEST, ANNOTATIONS, DATA)
    assert result.errors == ()
    assert result.usable_capture_ids == ("psa-scan", "raw-photo", "slab-repeat")
    assert result.quarantined_capture_ids == ("raw-incomplete",)
    assert main(cli_args()) == 0
    output = capsys.readouterr()
    assert "0 error(s), 3 usable capture(s), 1 quarantined capture(s)" in output.out
    assert output.err == ""

    rows = read_rows(MANIFEST)
    identities = [row for row in rows if row["record_type"] == "printed_identity"]
    assert len({row["variant_code"] for row in identities}) == 2
    assert len({row["artwork_group_id"] for row in identities}) == 1
    cards = {row["physical_card_id"]: row for row in rows if row["record_type"] == "physical_card"}
    captures = {row["capture_id"]: row for row in rows if row["record_type"] == "capture"}
    slab_id = captures["psa-scan"]["physical_card_id"]
    assert captures["slab-repeat"]["physical_card_id"] == slab_id
    assert cards[slab_id]["psa_grade"] == 8.5
    assert cards[slab_id]["psa_class"] == "8"
    raw = cards[captures["raw-photo"]["physical_card_id"]]
    assert {"psa_grade", "psa_class"}.isdisjoint(raw)
    ratings = [row for row in read_rows(ANNOTATIONS) if row["kind"] == "human_rating"]
    assert {row["capture_id"] for row in ratings} == {"raw-photo"}
    assert len({row["annotator_id"] for row in ratings}) == 2


def test_cli_rejects_deliberately_malformed_fixture(capsys):
    assert main(cli_args(INVALID_MANIFEST)) == 1
    output = capsys.readouterr()
    assert ":3 ['invalid-grade-card']: psa_grade must be" in output.err
    assert ":4 ['invalid-pair']: missing pair members: back" in output.err
    assert ":5 ['invalid-reference']: unknown physical_card_id 'missing-card'" in output.err
    assert "3 error(s), 0 usable capture(s)" in output.out


@pytest.mark.parametrize(
    ("selector", "changes", "error"),
    [
        (("printed_identity_id", "synthetic-print-reverse"),
         {"printed_identity_id": "synthetic-print-standard"}, "duplicate printed_identity ID"),
        (("printed_identity_id", "synthetic-print-reverse"),
         {"variant_code": "standard"}, "duplicate printed identity tuple"),
        (("physical_card_id", "synthetic-raw"),
         {"psa_certificate": "00000000", "psa_grade": 7, "psa_class": "7"}, "conflicting PSA grades"),
        (("physical_card_id", "synthetic-raw"),
         {"printed_identity_id": "missing"}, "unknown printed_identity_id"),
        (("physical_card_id", "synthetic-slab"), {"psa_class": "9"}, "psa_class must be '8'"),
        (("physical_card_id", "synthetic-slab"), {"psa_grade": True}, "psa_grade must be"),
        (("physical_card_id", "synthetic-slab"), {"psa_grade": 8.25}, "half-point increments"),
        (("physical_card_id", "synthetic-raw"),
         {"psa_grade": 7, "psa_class": "7"}, "requires psa_certificate"),
        (("capture_id", "raw-incomplete"), {"status": "complete"}, "missing pair members"),
        (("capture_id", "raw-photo"), {"schema_version": 2}, "schema_version must be 1"),
    ],
)
def test_invalid_manifest_records(tmp_path, selector, changes, error):
    rows = read_rows(MANIFEST)
    id_field, identifier = selector
    row = next(
        row for row in rows
        if row.get(id_field) == identifier and id_field == f"{row['record_type']}_id"
    )
    row.update(changes)
    candidate = tmp_path / "manifest.jsonl"
    write_rows(candidate, rows)
    result = validate_dataset(candidate, ANNOTATIONS, DATA)
    assert any(error in diagnostic for diagnostic in result.errors)
    assert not result.usable_capture_ids


@pytest.mark.parametrize(
    ("image_changes", "error"),
    [
        ({"path": "manifests/synthetic-images/missing.pgm"}, "image file does not exist"),
        ({"path": "../outside.pgm"}, "must be a data-root-relative POSIX path"),
        ({"sha256": "0" * 64}, "SHA-256 checksum mismatch"),
        (None, "front and back must use distinct image paths"),
    ],
)
def test_invalid_image_pairs(tmp_path, image_changes, error):
    rows = read_rows(MANIFEST)
    images = next(row["images"] for row in rows if row.get("capture_id") == "raw-photo")
    if image_changes is None:
        images["back"] = images["front"]
    else:
        images["back"].update(image_changes)
    path = tmp_path / "manifest.jsonl"
    write_rows(path, rows)
    result = validate_dataset(path, ANNOTATIONS, DATA)
    assert any(error in diagnostic for diagnostic in result.errors)


@pytest.mark.parametrize(
    ("identifier", "changes", "error"),
    [
        ("raw-edge", {"annotation_id": "raw-centering"}, "duplicate annotation ID"),
        ("raw-edge", {"capture_id": "missing"}, "unknown capture_id"),
        ("raw-edge", {"capture_id": "raw-incomplete"}, "has no back image"),
        ("raw-centering", {"coordinate_system": "rectified"}, "coordinate_system must be one of image_px"),
        ("raw-flaw", {"payload": {"label": "scratch", "box": {"x": 7, "y": 9, "width": 2, "height": 1}}},
         "box exceeds image bounds"),
        ("raw-rating-b", {"annotator_id": "synthetic-rater-a"}, "duplicate human rating"),
        ("raw-rating-b", {"side": "back"}, "unknown fields: side"),
    ],
)
def test_invalid_annotation_records(tmp_path, identifier, changes, error):
    rows = read_rows(ANNOTATIONS)
    row = next(row for row in rows if row["annotation_id"] == identifier)
    row.update(changes)
    path = tmp_path / "annotations.jsonl"
    write_rows(path, rows)
    result = validate_dataset(MANIFEST, path, DATA)
    assert any(error in diagnostic for diagnostic in result.errors)


def test_rejects_duplicate_image_slots_in_json(tmp_path):
    path = tmp_path / "manifest.jsonl"
    contents = MANIFEST.read_text(encoding="utf-8").replace('"back":', '"front":', 1)
    path.write_text(contents, encoding="utf-8")
    result = validate_dataset(path, ANNOTATIONS, DATA)
    assert any("duplicate JSON key 'front'" in diagnostic for diagnostic in result.errors)
