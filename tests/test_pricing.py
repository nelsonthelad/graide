import json

import pytest

import graide.models
import graide.preprocessing
from graide.pricing import (
    PriceClient,
    PriceError,
    grade_window,
    manual_prices,
    parse_prices,
    parse_search,
    price_summary,
)

PRICES = {
    "pokeinvest_id": "pi_16322",
    "name": "Charizard #4",
    "set_name": "Base Set",
    "currency": "USD",
    "ungraded": {"median_usd": 420.0, "sales": 55, "window_days": 30},
    "graded": [
        {
            "grader": "PSA",
            "grade": "10",
            "median_usd": 8700.0,
            "sales": 16,
            "window_days": 90,
        },
        {
            "grader": "PSA",
            "grade": "9",
            "median_usd": 2600.0,
            "sales": 40,
            "window_days": 90,
        },
        {
            "grader": "PSA",
            "grade": "8",
            "median_usd": 1300.0,
            "sales": 60,
            "window_days": 90,
        },
        {
            "grader": "PSA",
            "grade": "7",
            "median_usd": 900.0,
            "sales": 70,
            "window_days": 90,
        },
        {
            "grader": "PSA",
            "grade": "6",
            "median_usd": 700.0,
            "sales": 30,
            "window_days": 90,
        },
        {
            "grader": "CGC",
            "grade": "Pristine 10",
            "median_usd": 9999.0,
            "sales": 2,
            "window_days": 90,
        },
    ],
}


def test_grade_window_keeps_one_either_side():
    assert grade_window("9") == [8, 9, 10]
    assert grade_window("10") == [9, 10]
    assert grade_window("6_or_below") == [5, 6, 7]
    assert grade_window("6 or below") == [5, 6, 7]


def test_parse_prices_keeps_psa_only():
    prices = parse_prices(PRICES, "pi_16322")
    assert prices.raw.median_usd == 420.0
    assert sorted(prices.psa) == [6, 7, 8, 9, 10]
    assert prices.psa[10].median_usd == 8700.0  # not the CGC Pristine 10


def test_parse_prices_accepts_grade_keyed_shapes():
    data = {
        "ungraded": {"median_usd": 5},
        "graded": {"PSA": {"9": {"median_usd": 30}, "10": {"median_usd": 80}}},
    }
    assert {g: p.median_usd for g, p in parse_prices(data, "x").psa.items()} == {
        9: 30,
        10: 80,
    }
    data = {"graded": {"PSA 9": {"median_usd": 30}}}
    assert parse_prices(data, "x").psa[9].median_usd == 30


def test_parse_search_finds_the_result_list():
    data = {
        "results": [
            {"pokeinvest_id": "pi_1", "name": "Castform", "set_name": "Surging Sparks"},
            {"name": "no id"},
        ]
    }
    assert parse_search(data) == [
        {"id": "pi_1", "name": "Castform", "set_name": "Surging Sparks"}
    ]
    assert parse_search([{"id": "base1-4", "name": "Charizard"}])[0]["id"] == "base1-4"


def test_summary_shows_raw_and_grades_around_the_prediction():
    prices = parse_prices(PRICES, "pi_16322")
    probabilities = {"6 or below": 0.05, "7": 0.05, "8": 0.2, "9": 0.5, "10": 0.2}
    summary = price_summary(prices, "9", probabilities)
    assert summary["raw"]["median_usd"] == 420.0
    assert [
        (r["grade"], r["median_usd"], r["predicted"]) for r in summary["grades"]
    ] == [
        (8, 1300.0, False),
        (9, 2600.0, True),
        (10, 8700.0, False),
    ]
    expected = 0.05 * 700 + 0.05 * 900 + 0.2 * 1300 + 0.5 * 2600 + 0.2 * 8700
    assert summary["expected_graded_value"] == pytest.approx(expected)
    assert summary["attribution"]["text"] == "Prices by PokeInvest"


def test_manual_prices_win_over_the_service(tmp_path):
    path = tmp_path / "manual.csv"
    path.write_text(
        "query,name,set_name,raw,psa6,psa7,psa8,psa9,psa10,source\n"
        "castform 020/191,Castform Sunny Form,Surging Sparks,0.25,,,12,18,40,eBay sold Dec 2026\n",
        encoding="utf-8",
    )
    prices = manual_prices("Castform 020/191 sunny", path)
    assert prices.raw.median_usd == 0.25 and prices.psa[9].median_usd == 18
    assert prices.source == "eBay sold Dec 2026"
    assert manual_prices("pikachu", path) is None


def test_prices_need_a_key_but_search_does_not(tmp_path, monkeypatch):
    calls = []

    class Response:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(self.body).encode()

    def fake_urlopen(request, timeout):
        calls.append((request.full_url, request.headers.get("X-api-key")))
        if "/api/search" in request.full_url:
            return Response(
                {"results": [{"pokeinvest_id": "pi_16322", "name": "Charizard #4"}]}
            )
        return Response(PRICES)

    monkeypatch.setattr("graide.pricing.urlopen", fake_urlopen)
    monkeypatch.setattr("graide.pricing.MANUAL_PRICES", tmp_path / "none.csv")
    with pytest.raises(PriceError, match="POKEINVEST_API_KEY"):
        PriceClient(api_key="", cache_dir=tmp_path / "a").lookup("charizard base set 4")
    prices, others = PriceClient(api_key="k", cache_dir=tmp_path / "b").lookup(
        "charizard base set 4"
    )
    assert prices.psa[9].median_usd == 2600.0 and others == []
    assert calls[-1] == ("https://www.pokeinvest.io/api/prices/pi_16322", "k")
    # Cached: a second lookup makes no calls.
    count = len(calls)
    PriceClient(api_key="k", cache_dir=tmp_path / "b").lookup("charizard base set 4")
    assert len(calls) == count


def test_app_price_route_uses_the_predicted_grade(tmp_path, monkeypatch):
    from test_demo_app import finished, image_bytes, start_scan, upload

    from graide.app import create_app

    checkpoint = tmp_path / "paired.pt"
    checkpoint.write_bytes(b"x")
    app = create_app(
        capture_root=tmp_path / "o", output_root=tmp_path / "i", checkpoint=checkpoint
    )
    app.testing = True

    def preprocess(*, capture_id, image_paths, output_dir, source):
        (output_dir / "f.png").write_bytes(image_bytes("PNG"))
        return {"rectified_paths": {"front": "f.png", "back": "f.png"}}

    def load_model(path, *, device):
        return lambda f, b: {
            "probabilities": {
                "10": 0.2,
                "9": 0.5,
                "8": 0.2,
                "7": 0.05,
                "6_or_below": 0.05,
            }
        }

    class FakeClient:
        def lookup(self, query):
            assert query == "charizard base set 4"
            return parse_prices(PRICES, "pi_16322"), []

    monkeypatch.setattr(
        graide.preprocessing, "preprocess_capture", preprocess, raising=False
    )
    monkeypatch.setattr(graide.models, "load_paired_model", load_model, raising=False)
    app.extensions["price_client"] = FakeClient()
    try:
        client = app.test_client()
        scan = start_scan(client)
        assert client.post(scan + "/prices", json={"card": "x"}).status_code == 409
        back = image_bytes(color=(230, 130, 40))
        assert upload(client, scan, image_bytes(), back).status_code == 202
        assert finished(client, scan)["stage"] == "complete"
        body = client.post(scan + "/prices", json={"card": "charizard base set 4"}).json
        assert [row["grade"] for row in body["grades"]] == [8, 9, 10]
        assert body["raw"]["median_usd"] == 420.0
    finally:
        app.extensions["grading_executor"].shutdown()


def test_query_variants_loosen_the_number():
    from graide.pricing import query_variants

    assert query_variants("Castform Sunny Form 20/191") == [
        "Castform Sunny Form 20/191",
        "Castform Sunny Form 20",
        "Castform Sunny Form",
    ]
    assert query_variants("pikachu") == ["pikachu"]


def test_manual_prices_ignore_leading_zeros(tmp_path):
    path = tmp_path / "manual.csv"
    path.write_text(
        "query,name,set_name,raw,psa6,psa7,psa8,psa9,psa10,source\n"
        "riolu 076/132,Riolu,Mega Evolution,0.30,,,,9,25,hand\n",
        encoding="utf-8",
    )
    # OCR reads the number without its leading zero.
    assert manual_prices("Riolu 76/132", path).psa[10].median_usd == 25


def test_save_writes_a_row_the_app_can_use(tmp_path):
    from graide.pricing import save_manual_prices

    path = tmp_path / "manual.csv"
    prices = parse_prices(PRICES, "pi_16322")
    save_manual_prices("Charizard 004/102", prices, path)
    save_manual_prices("charizard 4/102", prices, path)  # same card: replaced, not added
    assert path.read_text(encoding="utf-8").count("charizard") == 1
    saved = manual_prices("Charizard 4/102", path)
    assert saved.raw.median_usd == 420.0 and saved.psa[9].median_usd == 2600.0
    assert saved.source.startswith("PokeInvest, saved ")
    assert price_summary(saved, 9)["attribution"] is not None


def test_offline_uses_an_older_saved_answer(tmp_path, monkeypatch):
    import hashlib
    import os
    from urllib.error import URLError

    from graide.pricing import CACHE_SECONDS

    calls = []

    def offline(request, timeout):
        calls.append(request.full_url)
        raise URLError("no network")

    client = PriceClient(api_key="k", cache_dir=tmp_path)
    monkeypatch.setattr("graide.pricing.urlopen", offline)
    with pytest.raises(PriceError, match="internet"):
        client.search("charizard")
    # A day-old answer is refreshed when online, but used when offline.
    url = "https://www.pokeinvest.io/api/search?q=charizard"
    cache = tmp_path / (hashlib.sha256(url.encode()).hexdigest()[:24] + ".json")
    cache.write_text(json.dumps({"results": [{"pokeinvest_id": "pi_1", "name": "Charizard"}]}))
    old = cache.stat().st_mtime - CACHE_SECONDS - 60
    os.utime(cache, (old, old))
    assert client.search("charizard")[0]["id"] == "pi_1"
    assert len(calls) == 2


def test_manual_prices_require_identity_in_addition_to_collector_number(tmp_path):
    path = tmp_path / "manual.csv"
    path.write_text(
        "query,name,set_name,raw,psa6,psa7,psa8,psa9,psa10,source\n"
        "raticate 061/088,Raticate,Set,0.10,,,,4,9,hand\n"
        "bloodmoon ursaluna ex,Bloodmoon Ursaluna ex,Set,3,,,,20,60,hand\n",
        encoding="utf-8",
    )
    assert manual_prices("Raticate 061 / 088", path).name == "Raticate"
    assert manual_prices("61/088", path) is None
    assert manual_prices("Ratcate 61/88", path) is None
    assert manual_prices("Pikachu 61/88", path) is None
    assert manual_prices("Pikachu 62/088", path) is None
    assert manual_prices("Bloodmoon Ursaluna", path).name == "Bloodmoon Ursaluna ex"
    assert manual_prices("ex", path) is None

def test_manual_prices_disambiguate_variants(tmp_path):
    path = tmp_path / "manual.csv"
    path.write_text(
        "query,name,set_name,raw\n"
        "Riolu 76/132 normal,Riolu,Set,1\n"
        "Riolu 76/132 reverse,Riolu,Set,3\n",
        encoding="utf-8",
    )
    assert manual_prices("Riolu 76/132", path) is None
    assert manual_prices("Riolu 076/132 reverse", path).raw.median_usd == 3
