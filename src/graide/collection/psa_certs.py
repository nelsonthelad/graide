"""Download official PSA scans for a list of cert numbers with known grades.

Input is a CSV with at least `cert_number` and `grade` (optionally card_name,
set_name, card_number, source_url), such as data/manifests/psa_cert_list.csv.
Because the grade is already known, each cert costs exactly one PSA call
(GetImagesByCertNumber). The free tier allows 100 calls a day per account,
so a teammate's token can take over when one runs out.

    uv run --no-sync python -m graide.collection.psa_certs
    uv run --no-sync python -m graide.collection.psa_certs --csv my_list.csv --limit 40

* Every response is cached, so a cert is never paid for twice, including
  certs PSA has no scans for.
* Every call is logged in data/raw/psa_scans/.calls.jsonl and the run stops
  at the daily limit for the token in use.
* Non-English cards (Japanese backs look different) are skipped unless
  --include-non-english is given.
* Rows are added to data/manifests/cards.csv as source `psa_scan`.
"""

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PIL import Image

from ..config import DATA_DIR, load_env_file, use_system_certificates
from .manifest import read_manifest, upsert

API = "https://api.psacard.com/publicapi/cert/GetImagesByCertNumber"
SCAN_DIR = DATA_DIR / "raw" / "psa_scans" / "by_cert"
CACHE_DIR = DATA_DIR / "raw" / "psa_scans" / "api_cache"
CALL_LOG = DATA_DIR / "raw" / "psa_scans" / ".calls.jsonl"
DEFAULT_CSV = DATA_DIR / "manifests" / "psa_cert_list.csv"
DAILY_LIMIT = 100
MAX_BYTES = 25 * 1024 * 1024
NON_ENGLISH = re.compile(
    r"\b(JAPANESE|CHINESE|KOREAN|FRENCH|GERMAN|ITALIAN|SPANISH|PORTUGUESE|INDONESIAN|THAI)\b", re.I
)


class StopRun(Exception):
    """The run cannot continue today (quota, auth)."""


def _token_id(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()[:10]  # never log the token itself


def calls_today(token: str) -> int:
    if not CALL_LOG.is_file():
        return 0
    today, tid = dt.date.today().isoformat(), _token_id(token)
    with CALL_LOG.open(encoding="utf-8") as f:
        return sum(1 for line in f if (rec := json.loads(line))["date"] == today and rec["token"] == tid)


def _log_call(token: str, cert: str, status: int) -> None:
    CALL_LOG.parent.mkdir(parents=True, exist_ok=True)
    with CALL_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"date": dt.date.today().isoformat(), "token": _token_id(token),
                            "cert": cert, "status": status}) + "\n")


def _get(url: str, headers: dict | None = None) -> tuple[int, bytes]:
    request = Request(url, headers={"User-Agent": "GrAIde/0.1", **(headers or {})})
    try:
        with urlopen(request, timeout=30) as response:
            body = response.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise ValueError("response too large")
            return response.status, body
    except HTTPError as error:
        return error.code, b""


def fetch_images(cert: str, token: str, limit: int = DAILY_LIMIT):
    """GetImagesByCertNumber for one cert, from cache when possible."""
    cache = CACHE_DIR / f"{cert}.json"
    if cache.is_file():
        return json.loads(cache.read_text())
    if calls_today(token) >= limit:
        raise StopRun(f"Reached {limit} PSA calls today with this token. Continue tomorrow or "
                      "with a teammate's token.")
    try:
        status, body = _get(f"{API}/{cert}", {"Authorization": f"Bearer {token}", "Accept": "application/json"})
    except (URLError, TimeoutError) as error:
        hint = ""
        if "CERTIFICATE_VERIFY_FAILED" in str(error):
            hint = " Fix: pip install truststore, then run again."
        raise StopRun(f"Could not reach PSA: {error}.{hint}") from None
    _log_call(token, cert, status)
    time.sleep(1)  # one request per second, like the PSA 10 collector
    if status in (401, 403):
        raise StopRun(f"PSA returned HTTP {status}: check PSA_API_TOKEN and your Public API access.")
    if status == 429:
        raise StopRun("PSA returned HTTP 429: the daily quota is used up. Continue tomorrow.")
    data = json.loads(body) if status == 200 and body else []
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(data))
    return data


def scan_urls(payload) -> dict[str, str]:
    """{'front': url, 'back': url}, or {} when PSA has no usable pair."""
    if not isinstance(payload, list):
        return {}
    urls = {}
    for image in payload:
        if isinstance(image, dict) and type(image.get("IsFrontImage")) is bool and image.get("ImageURL"):
            urls["front" if image["IsFrontImage"] else "back"] = image["ImageURL"]
    return urls if len(urls) == 2 and urls["front"] != urls["back"] else {}


def save_scan(url: str, dest: Path) -> bool:
    if dest.is_file():
        return True
    if not url.startswith("https://"):
        return False
    try:
        status, body = _get(url)
        if status != 200:
            return False
        with Image.open(io.BytesIO(body)) as image:
            image.verify()
    except (OSError, ValueError, URLError, TimeoutError, SyntaxError):
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(body)
    return True


def collect(rows: list[dict], token: str, limit: int, include_non_english: bool) -> dict:
    done = {r["cert_number"] for r in read_manifest() if r["source"] == "psa_scan" and r["front_path"]}
    counts = {"saved": 0, "already": 0, "no_scans": 0, "non_english": 0, "failed": 0}
    for row in rows:
        cert = str(row.get("cert_number", "")).strip()
        if not cert.isdigit():
            continue
        if cert in done:
            counts["already"] += 1
            continue
        set_name = row.get("set_name", "")
        if NON_ENGLISH.search(set_name) and not include_non_english:
            counts["non_english"] += 1
            continue
        try:
            urls = scan_urls(fetch_images(cert, token, limit))
        except StopRun as stop:
            print(stop)
            break
        if not urls:
            counts["no_scans"] += 1
            print(f"  {cert}: PSA has no front/back scans")
            continue
        paths = {side: SCAN_DIR / f"{cert}_{side}.jpg" for side in urls}
        if not all(save_scan(urls[side], paths[side]) for side in urls):
            counts["failed"] += 1
            print(f"  {cert}: download failed (rerun to retry, costs no PSA call)")
            continue
        upsert([{
            "image_id": f"psa_{cert}",
            "source": "psa_scan",
            "cert_number": cert,
            "grade": row.get("grade", ""),
            "card_name": row.get("card_name", ""),
            "set_name": set_name,
            "card_number": row.get("card_number", ""),
            "language": "Non-English" if NON_ENGLISH.search(set_name) else "English",
            "front_path": paths["front"].relative_to(DATA_DIR).as_posix(),
            "back_path": paths["back"].relative_to(DATA_DIR).as_posix(),
            "source_url": row.get("source_url", ""),
        }])
        counts["saved"] += 1
        print(f"  {cert}: PSA {row.get('grade')} {row.get('card_name', '')} saved")
    return counts


def main(argv=None) -> None:
    load_env_file()
    use_system_certificates()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--limit", type=int, default=DAILY_LIMIT, help="max PSA calls today for this token")
    parser.add_argument("--include-non-english", action="store_true")
    args = parser.parse_args(argv)

    token = os.environ.get("PSA_API_TOKEN", "").strip()
    if not token:
        sys.exit("Set PSA_API_TOKEN in .env.")
    with args.csv.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    missing = {"cert_number", "grade"} - set(rows[0] if rows else {})
    if missing:
        sys.exit(f"{args.csv} needs columns: {', '.join(sorted(missing))}")
    print(f"{len(rows)} certs in {args.csv}; {calls_today(token)} PSA calls already used today")
    counts = collect(rows, token, args.limit, args.include_non_english)
    print("\n" + ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in counts.items())
          + f". PSA calls used today: {calls_today(token)}/{args.limit}")


if __name__ == "__main__":
    main()
