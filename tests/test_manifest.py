import csv

from graide.collection import manifest
from graide.config import grade_to_class


def test_grade_classes_match_the_demo_app():
    from graide.app.grading import GRADE_CLASSES
    from graide.config import GRADE_CLASSES as SHARED

    assert SHARED == GRADE_CLASSES
    assert [grade_to_class(g) for g in ("10", 9, "8.5", 7, 3, "", None)] == [
        "10", "9", "8", "7", "6_or_below", None, None,
    ]


def test_upsert_adds_and_merges(tmp_path):
    path = tmp_path / "cards.csv"
    assert manifest.upsert([{"image_id": "ebay_1", "source": "ebay", "grade": 9}], path) == 1
    assert manifest.upsert([{"image_id": "ebay_1", "set_name": "Base", "grade": ""}], path) == 0
    (row,) = manifest.read_manifest(path)
    assert row["grade"] == "9" and row["set_name"] == "Base" and row["source"] == "ebay"


def test_import_psa10_manifest(tmp_path):
    psa10 = tmp_path / "psa10_pokemon.csv"
    with psa10.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["cert_number", "grade", "language", "year", "brand",
                                               "card_number", "subject", "variety", "spec_id",
                                               "source_url", "front_path", "back_path"])
        writer.writeheader()
        writer.writerow({"cert_number": "105355702", "grade": "10", "language": "English",
                         "year": "2023", "brand": "POKEMON OBF EN", "card_number": "223",
                         "subject": "CHARIZARD EX", "variety": "SPECIAL ILLUSTRATION RARE",
                         "spec_id": "1", "source_url": "", "front_path": "raw/psa_scans/psa10/a.jpg",
                         "back_path": "raw/psa_scans/psa10/b.jpg"})
    path = tmp_path / "cards.csv"
    assert manifest.import_psa10(psa10, path) == 1
    (row,) = manifest.read_manifest(path)
    assert row["image_id"] == "psa_105355702" and row["source"] == "psa_scan"
    assert row["card_name"] == "CHARIZARD EX SPECIAL ILLUSTRATION RARE"
