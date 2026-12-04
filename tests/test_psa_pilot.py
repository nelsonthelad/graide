import csv
import io
import json
import sqlite3
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.parse import urlsplit

import pytest
from PIL import Image

from graide.collection import psa_pilot, psa_support
from graide.collection.validate import validate_dataset


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def identity(cert, **changes):
    return {
        "cert_number": cert,
        "printed_identity_id": "test-print",
        "set_code": "test-set",
        "card_number": "001",
        "language": "en",
        "variant_code": "standard",
        "artwork_group_id": "test-art",
        **changes,
    }


def scan_bytes(color):
    with io.BytesIO() as stream:
        Image.new("RGB", (6, 8), color).save(stream, "PNG")
        return stream.getvalue()


class Response(io.BytesIO):
    status = 200


@pytest.fixture
def psa(monkeypatch):
    calls = []
    modes = {}
    monkeypatch.setenv("PSA_API_TOKEN", "test-token")
    monkeypatch.setattr(psa_support.time, "sleep", lambda _: None)
    monkeypatch.setattr(psa_pilot, "use_system_certificates", lambda: None)

    def open_request(request, *, timeout):
        url = request.full_url
        method, cert = urlsplit(url).path.split("/")[-2:]
        calls.append((method, cert))
        action = modes.get((method, cert))
        if isinstance(action, int):
            raise HTTPError(url, action, "mocked API error", {}, None)
        if url.startswith(psa_support.PSA_CERT + "/"):
            assert request.get_header("Authorization") == "Bearer test-token"
        else:
            assert request.get_header("Authorization") is None
            return Response(
                b"invalid PNG"
                if action == "corrupt"
                else scan_bytes("red" if method == "front" else "blue")
            )
        if method == "GetByCertNumber":
            payload = {
                "PSACert": {
                    "CertNumber": cert,
                    "Category": "TCG Cards",
                    "Brand": "POKEMON EN-EXAMPLE",
                    "GradeDescription": "NM-MT 8",
                    "CardNumber": "001",
                    **(action or {}),
                }
            }
        else:
            payload = [
                {
                    "ImageURL": f"https://images.example/{side}/{cert}?signed=value",
                    "IsFrontImage": side == "front",
                }
                for side in ("back", "front")
                if side != action
            ]
        return Response(json.dumps(payload).encode())

    monkeypatch.setattr(psa_support, "build_opener", lambda _: Mock(open=open_request))
    return calls, modes


def collect_args(root, certs, *, target=None, identities=True):
    seed = write_csv(
        root / "candidates.csv", [{"cert_number": cert, "grade": 8} for cert in certs]
    )
    args = [
        "collect",
        "--data-dir",
        str(root),
        "--csv",
        str(seed),
        "--target",
        str(target or len(certs)),
    ]
    if identities:
        reviews = write_csv(root / "identities.csv", [identity(cert) for cert in certs])
        args.extend(["--identities", str(reviews)])
    return args


def report(root):
    return json.loads((root / psa_pilot.PILOT_DIR / "report.json").read_text())


def test_live_pilot_is_resumable_and_reuses_a_verified_side(tmp_path, psa):
    calls, modes = psa
    args = collect_args(tmp_path, ["100", "100"], target=1)
    modes["back", "100"] = 429
    assert psa_pilot.main(args) == 2
    assert report(tmp_path)["usable_pairs"] == 0
    assert report(tmp_path)["scans_written"] == 1

    calls.clear()
    modes.clear()
    assert psa_pilot.main(args) == 0
    assert calls == [("GetImagesByCertNumber", "100"), ("back", "100")]
    output = tmp_path / psa_pilot.MANIFEST
    original = output.read_bytes()
    annotations = tmp_path / "annotations.jsonl"
    annotations.touch()
    assert validate_dataset(output, annotations, tmp_path).usable_capture_ids == (
        "psa-100-scan",
    )
    with sqlite3.connect(tmp_path / psa_pilot.PILOT_DIR / "checkpoint.sqlite3") as db:
        state = json.loads(
            db.execute("select state from cards where cert = '100'").fetchone()[0]
        )
    assert state["scans"]["front"]["retrieved_at"].endswith("+00:00")
    assert state["scans"]["front"]["source_url"] == "https://images.example/front/100"
    assert report(tmp_path)["grades"] == {"8": 1}
    assert report(tmp_path)["unique_printed_identities"] == 1

    calls.clear()
    assert psa_pilot.main(args) == 0
    assert calls == []
    assert output.read_bytes() == original
    assert report(tmp_path)["new_pairs_per_minute"] is None

    front = tmp_path / state["scans"]["front"]["path"]
    front.write_bytes(b"changed")
    assert psa_pilot.main(args) == 0
    assert calls == [("GetImagesByCertNumber", "100"), ("front", "100")]
    assert front.read_bytes() == scan_bytes("red")


def test_rejections_do_not_enter_manifest(tmp_path, psa):
    calls, modes = psa
    modes.update(
        {
            ("GetImagesByCertNumber", "100"): "back",
            ("back", "101"): "corrupt",
            ("GetByCertNumber", "102"): {"Language": "Japanese"},
            ("GetByCertNumber", "103"): {"GradeDescription": "MINT 9"},
        }
    )
    args = collect_args(tmp_path, ["100", "101", "102", "103", "104"], target=2)
    assert psa_pilot.main(args) == 2
    assert report(tmp_path)["usable_pairs"] == 1
    assert report(tmp_path)["failures"] == {
        "100": "PSA did not return two distinct scan URLs",
        "101": "back: an official scan did not decode",
        "102": "non-English card",
        "103": "grade conflicts with PSA metadata",
    }
    assert ("GetImagesByCertNumber", "102") not in calls
    assert ("GetImagesByCertNumber", "103") not in calls
    rows = [
        json.loads(line)
        for line in (tmp_path / psa_pilot.MANIFEST).read_text().splitlines()
    ]
    assert [
        row["psa_certificate"] for row in rows if row["record_type"] == "physical_card"
    ] == ["104"]
    calls.clear()
    assert psa_pilot.main(args) == 2
    assert calls == []


@pytest.mark.parametrize(("status", "tries"), [(401, 1), (403, 1), (503, 3)])
def test_stops_on_denial_and_bounds_retries(tmp_path, psa, status, tries):
    calls, modes = psa
    modes["GetByCertNumber", "100"] = status
    args = collect_args(tmp_path, ["100", "101"])
    assert psa_pilot.main(args) == 1
    assert calls == [("GetByCertNumber", "100")] * tries
    summary = report(tmp_path)
    assert summary["psa_requests"] == tries
    assert f"HTTP {status}" in summary["stop_reason"]


def test_local_budget_counts_retries_across_invocations(tmp_path, psa):
    calls, modes = psa
    modes["GetByCertNumber", "100"] = 503
    args = collect_args(tmp_path, ["100"]) + ["--request-budget", "2"]
    assert psa_pilot.main(args) == 2
    assert calls == [("GetByCertNumber", "100")] * 2
    calls.clear()
    assert psa_pilot.main(args) == 2
    assert calls == []
    assert "past 24 hours" in report(tmp_path)["stop_reason"]


def test_identity_review_resumes_without_repeating_metadata_lookup(tmp_path, psa):
    calls, _ = psa
    args = collect_args(tmp_path, ["100"], identities=False)
    assert psa_pilot.main(args) == 2
    with (tmp_path / psa_pilot.PILOT_DIR / "identity-review.csv").open() as stream:
        (review,) = csv.DictReader(stream)
    assert review["psa_card_number"] == "001"

    calls.clear()
    reviewed = write_csv(tmp_path / "review.csv", [identity("100")])
    assert psa_pilot.main(args + ["--identities", str(reviewed)]) == 0
    assert calls == [
        ("GetImagesByCertNumber", "100"),
        ("front", "100"),
        ("back", "100"),
    ]


def test_local_import_handles_a_missing_side_and_resumes_offline(tmp_path, monkeypatch):
    def no_network(*args, **kwargs):
        pytest.fail("bundle import attempted network access")

    monkeypatch.setattr(psa_support, "build_opener", no_network)
    source = tmp_path / "bundle"
    source.mkdir()
    (source / "front.png").write_bytes(scan_bytes("red"))
    row = {
        **identity("100"),
        "grade": 8.5,
        "source_url": "https://www.psacard.com/cert/100/psa",
        "retrieved_at": "2026-12-04T10:00:00-05:00",
        "front_path": "front.png",
        "back_path": "back.png",
    }
    bundle = write_csv(source / "bundle.csv", [row, row])
    args = [
        "import",
        "--data-dir",
        str(tmp_path),
        "--bundle",
        str(bundle),
        "--target",
        "1",
    ]

    assert psa_pilot.main(args) == 2
    assert report(tmp_path)["failures"] == {
        "100": "missing or invalid bundle image path"
    }
    assert report(tmp_path)["scans_written"] == 1
    (source / "back.png").write_bytes(scan_bytes("blue"))
    assert psa_pilot.main(args) == 0
    assert report(tmp_path)["scans_written"] == 1
    assert report(tmp_path)["grades"] == {"8.5": 1}
    assert report(tmp_path)["classes"] == {"8": 1}
    assert psa_pilot.main(args) == 0
    assert report(tmp_path)["scans_written"] == 0

    write_csv(bundle, [row, {**row, "grade": 9}])
    assert psa_pilot.main(args) == 2
    assert report(tmp_path)["usable_pairs"] == 0
    assert report(tmp_path)["failures"] == {
        "100": "conflicting input rows for certificate"
    }


def test_grade_round_robin_and_checkpoint_identity_conflict(tmp_path, psa):
    calls, modes = psa
    modes["GetByCertNumber", "102"] = {"GradeDescription": "MINT 9"}
    args = collect_args(tmp_path, ["100", "101", "102"])
    write_csv(
        tmp_path / "candidates.csv",
        [
            {"cert_number": cert, "grade": grade}
            for cert, grade in (("100", 8), ("101", 8), ("102", 9))
        ],
    )
    write_csv(
        tmp_path / "identities.csv",
        [
            identity("100"),
            identity("101", printed_identity_id="conflicting-print"),
            identity("102"),
        ],
    )
    assert psa_pilot.main(args) == 2
    assert [cert for method, cert in calls if method == "GetByCertNumber"] == [
        "100",
        "102",
        "101",
    ]
    assert report(tmp_path)["usable_pairs"] == 2
    assert report(tmp_path)["failures"] == {
        "101": "printed identity conflicts with a completed certificate"
    }


def test_invalid_review_rows_do_not_block_other_certificates(tmp_path, psa):
    calls, _ = psa
    args = collect_args(tmp_path, ["100", "101", "102"], target=2)
    write_csv(
        tmp_path / "identities.csv",
        [
            identity("100", printed_identity_id="Invalid ID"),
            identity("101", card_number="002/100"),
            identity("102", card_number="0001/100"),
        ],
    )
    assert psa_pilot.main(args) == 2
    assert report(tmp_path)["usable_pairs"] == 1
    failures = report(tmp_path)["failures"]
    assert failures["100"].startswith("invalid printed identity")
    assert failures["101"] == "card_number conflicts with PSA metadata"
    assert [cert for method, cert in calls if method == "GetImagesByCertNumber"] == [
        "102"
    ]


def test_existing_manifest_needs_its_checkpoint(tmp_path, psa):
    calls, _ = psa
    manifest = tmp_path / psa_pilot.MANIFEST
    manifest.parent.mkdir()
    manifest.write_text("Existing export", encoding="utf-8")
    assert psa_pilot.main(collect_args(tmp_path, ["100"])) == 1
    assert manifest.read_text(encoding="utf-8") == "Existing export"
    assert calls == []
