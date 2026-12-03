import io

import numpy as np
import pytest
from PIL import Image

from graide.collection import ebay


@pytest.mark.parametrize(
    ("title", "grade"),
    [
        ("Charizard ex 223/197 Obsidian Flames PSA 10 GEM MINT", 10),
        ("PSA 9 MINT Pikachu VMAX 044/185 Vivid Voltage", 9),
        ("2023 Pokemon 151 Mew ex #205 PSA GEM MT 10", 10),
        ("Umbreon VMAX Alt Art PSA8 Evolving Skies", 8),
        ("Pikachu & Zekrom GX TAG TEAM PSA 9", 9),
        ("Prime Catcher ACE SPEC PSA 10", 10),
        ("Greninja BREAK PSA 7", 7),
        ("Lot of 3 PSA 10 Pokemon cards", None),
        ("PSA 9 and PSA 10 Umbreon pair", None),
        ("Charizard BGS 9.5", None),
        ("Mewtwo CGC 10", None),
        ("Charizard PSA 10 Proxy custom card", None),
        ("TAG 10 Pikachu", None),
        ("Pikachu Japanese promo PSA 10", None),
        ("Blastoise 2/102 Base Set", None),
    ],
)
def test_grade_from_title(title, grade):
    assert ebay.parse_grade(title) == grade


def test_card_name_and_hi_res():
    assert ebay.card_name_from_title("Charizard ex 223/197 PSA 10 GEM MINT Pokemon") == "Charizard ex 223/197"
    assert ebay.hi_res("https://i.ebayimg.com/images/g/abc/s-l225.jpg").endswith("s-l1600.jpg")


def _jpeg(rgb):
    buffer = io.BytesIO()
    Image.fromarray(np.full((88, 63, 3), rgb, np.uint8)).save(buffer, "JPEG")
    return buffer.getvalue()


def test_blue_card_back_is_detected():
    assert ebay.blue_fraction(_jpeg((36, 95, 175))) > 0.9
    assert ebay.blue_fraction(_jpeg((245, 205, 40))) < 0.05


def test_save_listing_picks_the_blue_photo_as_back(tmp_path, monkeypatch):
    monkeypatch.setattr(ebay, "DATA_DIR", tmp_path)
    monkeypatch.setattr(ebay, "PHOTO_DIR", tmp_path / "raw" / "ebay_slabs")
    photos = {"f": _jpeg((245, 205, 40)), "x": _jpeg((200, 200, 200)), "b": _jpeg((36, 95, 175))}
    monkeypatch.setattr(ebay, "_http", lambda request, timeout=30: photos[request.full_url[-1]])
    monkeypatch.setattr(ebay.time, "sleep", lambda s: None)
    item = {
        "itemId": "v1|123|0",
        "title": "Charizard ex 223/197 PSA 10",
        "image": {"imageUrl": "https://i.ebayimg.com/s-l225.f"},
        "additionalImages": [{"imageUrl": "https://i.ebayimg.com/s-l225.x"},
                             {"imageUrl": "https://i.ebayimg.com/s-l225.b"}],
    }
    row = ebay.save_listing(item, 10)
    assert row["front_path"].endswith("_0.jpg")
    assert row["back_path"].endswith("_2.jpg")
    assert row["extra_paths"].endswith("_1.jpg")
    assert row["grade"] == 10
