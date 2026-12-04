import csv
import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from PIL import Image

from graide.collection import psa_support

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "collect_psa10_pokemon.py"
SPEC = importlib.util.spec_from_file_location("collect_psa10_pokemon", SCRIPT)
collector = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(collector)

MANIFEST = Path("manifests/psa10_pokemon.csv")


class Response(io.BytesIO):
    status = 200


def listing(cert, language="English"):
    return {
        "card": {"category": "Pokémon", "language": language},
        "grading": {"cert_number": cert, "grader": "PSA", "grade_value": 10},
        "url": f"https://courtyard.io/asset/{cert}",
    }


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.data_dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(
            patch.dict(
                os.environ, {"PSA_API_TOKEN": "psa-test", "REEF_API_KEY": "reef-test"}
            )
        )
        self.enterContext(patch.object(psa_support.time, "sleep"))
        self.log = io.StringIO()
        self.enterContext(redirect_stdout(self.log))
        self.enterContext(redirect_stderr(self.log))
        self.calls = []
        self.pages = {}
        self.details = {}
        self.unavailable = {}
        self.bad_scans = set()
        self.opener = Mock(open=self.respond)
        self.enterContext(
            patch.object(psa_support, "build_opener", return_value=self.opener)
        )

        front = io.BytesIO()
        back = io.BytesIO()
        Image.new("RGB", (4, 6), "blue").save(front, format="JPEG")
        Image.new("RGB", (4, 6), "red").save(back, format="PNG")
        self.scans = {"front": front.getvalue(), "back": back.getvalue()}

    def respond(self, request, *, timeout):
        url = request.full_url
        auth = request.get_header("Authorization")
        reef = request.get_header("X-api-key")
        if url == collector.REEF_SEARCH:
            self.assertIsNone(auth)
            self.assertEqual(reef, "reef-test")
            query = json.loads(request.data)
            self.assertEqual(
                (query["category"], query["language"], query["grader"], query["grade"]),
                ("pokemon", "English", "PSA", "10"),
            )
            page = query["page"]
            self.calls.append(("discovery", page))
            payload = {
                "ok": True,
                "data": {
                    "results": self.pages[page],
                    "has_more": page + 1 in self.pages,
                },
            }
        elif url.startswith(psa_support.PSA_CERT + "/"):
            self.assertEqual(auth, "Bearer psa-test")
            self.assertIsNone(reef)
            method, cert = url.split("/")[-2:]
            self.calls.append((method, cert))
            error = self.unavailable.pop((method, cert), None)
            if error:
                raise HTTPError(url, error, "mocked API error", {}, io.BytesIO(b""))
            if method == "GetByCertNumber":
                payload = {
                    "PSACert": {
                        "CertNumber": cert,
                        "Category": "TCG Cards",
                        "Brand": "POKEMON MEW EN-151",
                        "GradeDescription": "GEM MT 10",
                        "CardNumber": "150",
                        "Year": "2023",
                        "Subject": "Mewtwo",
                        "SpecID": 123,
                        **self.details.get(cert, {}),
                    }
                }
            else:
                payload = [
                    {
                        "ImageURL": f"https://scans.example/{cert}/{side}",
                        "IsFrontImage": side == "front",
                    }
                    for side in ("back", "front")
                    if (cert, side) not in self.bad_scans
                ]
        else:
            self.assertTrue(url.startswith("https://scans.example/"))
            self.assertIsNone(auth)
            self.assertIsNone(reef)
            cert, side = url.split("/")[-2:]
            self.calls.append((side, cert))
            if (cert, "corrupt") in self.bad_scans and side == "back":
                return Response(self.scans[side][:25])
            return Response(self.scans[side])
        return Response(json.dumps(payload).encode())

    def collect(self, limit):
        return collector.main(["--data-dir", str(self.data_dir), "--limit", str(limit)])

    def rows(self):
        with (self.data_dir / MANIFEST).open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))

    def test_filters_candidates_and_preserves_original_scans(self):
        self.pages = {
            1: [
                listing("121000000", language="Japanese"),
                listing("121000001"),
                listing("121000001"),
                listing("121000002"),
                listing("121000003"),
                listing("121000004"),
                listing("121000005"),
            ],
            2: [listing("121000006")],
        }
        self.details = {
            "121000001": {"GradeDescription": "MINT 9"},
            "121000002": {"Brand": "POKEMON SV2A JP-151"},
        }
        self.bad_scans = {("121000003", "back"), ("121000004", "corrupt")}
        self.assertEqual(self.collect(2), 0)
        log = self.log.getvalue()
        self.assertIn("Searching Courtyard for candidates on page 1", log)
        self.assertIn("queued 5 new certificates", log)
        self.assertIn("GetImagesByCertNumber for cert 121000005", log)
        self.assertIn("Downloading the front scan for cert 121000005", log)
        self.assertIn("Downloading the back scan for cert 121000005", log)
        self.assertIn("2/2 certificates complete. Saved both scans", log)
        self.assertNotIn("psa-test", log)
        self.assertNotIn("reef-test", log)
        self.assertNotIn("scans.example", log)
        self.assertEqual(
            [row["cert_number"] for row in self.rows()], ["121000005", "121000006"]
        )
        self.assertNotIn(("GetByCertNumber", "121000000"), self.calls)
        self.assertEqual(self.calls.count(("GetByCertNumber", "121000001")), 1)
        self.assertNotIn(("GetImagesByCertNumber", "121000001"), self.calls)
        self.assertNotIn(("GetImagesByCertNumber", "121000002"), self.calls)
        scan_root = self.data_dir / "raw" / "psa_scans" / "psa10"
        self.assertFalse((scan_root / "121000003").exists())
        self.assertFalse((scan_root / "121000004").exists())
        for row in self.rows():
            self.assertEqual(
                (row["grade"], row["language"], row["spec_id"]),
                ("10", "English", "123"),
            )
            for side, extension in (("front", ".jpg"), ("back", ".png")):
                path = self.data_dir / row[f"{side}_path"]
                self.assertEqual(path.suffix, extension)
                self.assertEqual(path.read_bytes(), self.scans[side])

    def test_resumes_mid_certificate_after_429_and_reuses_completed_pairs(self):
        first, second = "121000001", "121000002"
        self.pages = {1: [listing(first), listing(second)]}
        self.unavailable = {("GetImagesByCertNumber", second): 429}

        self.assertEqual(self.collect(2), 2)
        self.assertIn("HTTP 429", self.log.getvalue())
        self.assertEqual([row["cert_number"] for row in self.rows()], [first])
        self.calls.clear()

        self.assertEqual(self.collect(2), 0)
        self.assertEqual(
            self.calls,
            [("GetImagesByCertNumber", second), ("front", second), ("back", second)],
        )
        self.calls.clear()

        with patch.dict(os.environ, {"PSA_API_TOKEN": "", "REEF_API_KEY": ""}):
            self.assertEqual(self.collect(2), 0)
        self.assertEqual(self.calls, [])

        (self.data_dir / self.rows()[1]["back_path"]).unlink()
        self.assertEqual(self.collect(2), 0)
        self.assertEqual(
            self.calls, [("GetImagesByCertNumber", second), ("back", second)]
        )

    def test_psa_access_error_preserves_candidates_for_retry(self):
        cert = "121000001"
        self.pages = {1: [listing(cert)]}
        self.unavailable = {("GetByCertNumber", cert): 403}

        self.assertEqual(self.collect(1), 1)
        log = self.log.getvalue()
        self.assertIn("confirm Public API access", log)
        self.assertIn(str(self.data_dir / MANIFEST), log)
        self.assertIn("created after the first complete pair", log)
        self.assertIn("Checkpoint has 0 queued candidates and 0/1 complete pairs", log)
        self.assertIn("PSA request 1/100  GetByCertNumber", log)
        self.assertEqual(self.calls, [("discovery", 1), ("GetByCertNumber", cert)])
        self.assertFalse((self.data_dir / MANIFEST).exists())
        self.calls.clear()

        self.assertEqual(self.collect(1), 0)
        self.assertEqual(self.calls[0], ("GetByCertNumber", cert))
        self.assertEqual(self.rows()[0]["cert_number"], cert)

    def test_default_goal_spans_two_quota_windows(self):
        self.pages = {1: [listing(str(121000001 + index)) for index in range(100)]}

        self.assertEqual(collector.main(["--data-dir", str(self.data_dir)]), 2)
        self.assertEqual(len(self.rows()), 50)
        self.assertEqual(sum(method.startswith("Get") for method, _ in self.calls), 100)
        self.calls.clear()

        self.assertEqual(collector.main(["--data-dir", str(self.data_dir)]), 0)
        rows = self.rows()
        self.assertEqual(len({row["cert_number"] for row in rows}), 100)
        paths = {row[key] for row in rows for key in ("front_path", "back_path")}
        self.assertEqual(len(paths), 200)
        self.assertTrue(all((self.data_dir / path).is_file() for path in paths))
        self.assertEqual(sum(method.startswith("Get") for method, _ in self.calls), 100)
        self.assertNotIn(("discovery", 1), self.calls)
