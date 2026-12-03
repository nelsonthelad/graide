import io
import json

import numpy as np
from PIL import Image

from graide.collection import manifest, psa_certs


def _jpeg():
    buffer = io.BytesIO()
    Image.fromarray(np.zeros((88, 63, 3), np.uint8)).save(buffer, "JPEG")
    return buffer.getvalue()


def _setup(tmp_path, monkeypatch):
    base = tmp_path / "raw" / "psa_scans"
    monkeypatch.setattr(psa_certs, "DATA_DIR", tmp_path)
    monkeypatch.setattr(psa_certs, "SCAN_DIR", base / "by_cert")
    monkeypatch.setattr(psa_certs, "CACHE_DIR", base / "api_cache")
    monkeypatch.setattr(psa_certs, "CALL_LOG", base / ".calls.jsonl")
    monkeypatch.setattr(psa_certs.time, "sleep", lambda s: None)
    path = tmp_path / "cards.csv"
    monkeypatch.setattr(psa_certs, "read_manifest", lambda: manifest.read_manifest(path))
    monkeypatch.setattr(psa_certs, "upsert", lambda rows: manifest.upsert(rows, path))
    return path


def test_scan_urls_needs_a_distinct_front_and_back():
    pair = [{"IsFrontImage": True, "ImageURL": "https://x/f.jpg"},
            {"IsFrontImage": False, "ImageURL": "https://x/b.jpg"}]
    assert psa_certs.scan_urls(pair) == {"front": "https://x/f.jpg", "back": "https://x/b.jpg"}
    assert psa_certs.scan_urls(pair[:1]) == {}
    assert psa_certs.scan_urls([]) == {}


def test_collect_saves_caches_and_skips(tmp_path, monkeypatch):
    path = _setup(tmp_path, monkeypatch)
    api_calls = []

    def fake_get(url, headers=None):
        if "GetImagesByCertNumber" in url:
            api_calls.append(url)
            cert = url.rsplit("/", 1)[1]
            if cert == "222":
                return 200, b"[]"
            return 200, json.dumps([{"IsFrontImage": True, "ImageURL": f"https://img/{cert}f.jpg"},
                                    {"IsFrontImage": False, "ImageURL": f"https://img/{cert}b.jpg"}]).encode()
        return 200, _jpeg()

    monkeypatch.setattr(psa_certs, "_get", fake_get)
    rows = [
        {"cert_number": "111", "grade": "9", "card_name": "LUGIA", "set_name": "POKEMON NEO GENESIS"},
        {"cert_number": "222", "grade": "7", "card_name": "GENGAR", "set_name": "POKEMON FOSSIL"},
        {"cert_number": "333", "grade": "8", "card_name": "PIKACHU", "set_name": "POKEMON JAPANESE NEO"},
    ]
    counts = psa_certs.collect(rows, "token", 100, include_non_english=False)
    assert counts == {"saved": 1, "already": 0, "no_scans": 1, "non_english": 1, "failed": 0}
    (row,) = manifest.read_manifest(path)
    assert row["image_id"] == "psa_111" and row["grade"] == "9"
    assert (tmp_path / row["front_path"]).is_file() and (tmp_path / row["back_path"]).is_file()

    # A second run makes no PSA calls: 111 is done, 222's empty answer is cached
    again = psa_certs.collect(rows, "token", 100, include_non_english=False)
    assert len(api_calls) == 2
    assert again["already"] == 1 and again["no_scans"] == 1


def test_collect_stops_at_the_daily_limit(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(psa_certs, "_get", lambda url, headers=None: (200, b"[]"))
    rows = [{"cert_number": str(n), "grade": "9", "set_name": ""} for n in range(10)]
    counts = psa_certs.collect(rows, "token", 3, include_non_english=False)
    assert counts["no_scans"] == 3
    assert psa_certs.calls_today("token") == 3
