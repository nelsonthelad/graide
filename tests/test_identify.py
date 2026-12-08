import numpy as np

import graide.identify as identify_module
from graide.identify import card_name, card_number, identify


def word(text, height=30, x=0, score=0.95):
    return {"text": text, "score": score, "x": x, "height": height}


def test_card_number_modern_vintage_and_misread_slash():
    assert card_number(["SSPEN", "020/191"]) == ("20", "191")
    assert card_number(
        ["Illus. Mitsuhiro Arita ©1995,96,98 Nintendo 1999 Wizards 4/102"]
    ) == ("4", "102")
    assert card_number(["DCR0221086★"]) == ("022", "086") or card_number(
        ["DCR0221086★"]
    ) == ("22", "086")
    assert card_number(["©2024 Pokemon / Nintendo"]) is None


def test_card_name_skips_labels_and_joins_words():
    items = [
        word("BASIC", 18),
        word("Radiant", 30, 40),
        word("Charizard", 31, 120),
        word("160", 30, 500),
        word("HP", 15),
    ]
    assert card_name(items) == "Radiant Charizard"
    assert card_name([word("Moltres", 30), word("Basic Pokémon", 30, 200)]) == "Moltres"
    assert card_name([word("STAGE2", 20), word("HP", 15)]) is None


def test_identify_builds_a_query(monkeypatch):
    def fake_read(image, band):
        if band == identify_module.TOP:
            return [word("BASIC", 18), word("Castform Sunny Form", 30, 50)]
        return [word("020/191")]

    monkeypatch.setattr(identify_module, "_read", fake_read)
    guess = identify(np.zeros((880, 630, 3), np.uint8))
    assert guess == {
        "name": "Castform Sunny Form",
        "number": "20",
        "set_total": "191",
        "query": "Castform Sunny Form 20/191",
    }


def test_identify_without_ocr_installed(monkeypatch):
    def missing(image, band):
        raise ImportError("rapidocr")

    monkeypatch.setattr(identify_module, "_read", missing)
    assert identify(np.zeros((880, 630, 3), np.uint8)) is None
