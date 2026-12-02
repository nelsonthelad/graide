# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow>=12.1,<14"]
# ///
"""Collect original PSA scans of English PSA 10 Pokémon cards.

Set REEF_API_KEY and PSA_API_TOKEN in the environment, then run:
    uv run --script scripts/collect_psa10_pokemon.py

Images and the checkpoint live under data/raw/psa_scans/psa10. The CSV lives
under data/manifests and uses paths relative to the data directory. Run the
same command after the PSA quota resets to continue an incomplete collection.
"""

import argparse
import csv
import http.client
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from PIL import Image

REEF_SEARCH = "https://api.reefapi.com/courtyard/v1/search"
PSA_CERT = "https://api.psacard.com/publicapi/cert"
REPO_DATA = Path(__file__).resolve().parents[1] / "data"
MANIFEST_PATH = Path("manifests") / "psa10_pokemon.csv"
PAGE_SIZE = 100
MAX_DISCOVERY_PAGES = 10
PSA_CALL_LIMIT = 100
MAX_BODY_BYTES = 25 * 1024 * 1024
IMAGE_EXTENSIONS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "AVIF": ".avif"}
GRADE_TEN = {"10", "GEM MT 10", "GEM MINT 10", "10 GEM MT", "10 GEM MINT"}
NON_ENGLISH = re.compile(
    r"\b(?:JAPANESE|CHINESE|KOREAN|FRENCH|GERMAN|ITALIAN|SPANISH|PORTUGUESE|"
    r"INDONESIAN|THAI|DUTCH|RUSSIAN)\b|\b(?:JP|JPN|CN|CHN|KR|KO|FR|DE|IT|ES|PT|ID|TH|NL|RU)-"
)
IDENTITY_FIELDS = {
    "year": "Year",
    "brand": "Brand",
    "card_number": "CardNumber",
    "subject": "Subject",
    "variety": "Variety",
    "spec_id": "SpecID",
}
MANIFEST_FIELDS = (
    "cert_number",
    "grade",
    "language",
    *IDENTITY_FIELDS,
    "source_url",
    "front_path",
    "back_path",
)


class CollectionError(Exception):
    """The run cannot continue without a retry or configuration change."""


class QuotaReached(CollectionError):
    """PSA requests must stop for this run."""


class ScanUnavailable(Exception):
    """One or both official scans are missing or unusable."""


class Redirects(HTTPRedirectHandler):
    def __init__(self, allow):
        self.allow = allow

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not self.allow or not is_https(newurl):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def is_https(url):
    if not isinstance(url, str):
        return False
    try:
        parsed = urlsplit(url)
        return (
            parsed.scheme == "https"
            and bool(parsed.hostname)
            and parsed.username is None
        )
    except ValueError:
        return False


def normalized(value):
    return " ".join(str(value or "").upper().replace("É", "E").split())


def require_key(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise CollectionError(f"Set {name} in the environment before collecting cards.")
    return value


def fetch(url, *, headers=None, body=None, before_attempt=None, missing=(), timeout=30):
    if not is_https(url):
        raise CollectionError("The provider returned an invalid HTTPS URL.")
    request = Request(
        url,
        data=body,
        headers={"User-Agent": "GrAIde/0.1", **(headers or {})},
    )
    opener = build_opener(Redirects(allow=headers is None))
    for attempt in range(3):
        if before_attempt is not None:
            before_attempt()
        try:
            with opener.open(request, timeout=timeout) as response:
                if response.status == 204 and 204 in missing:
                    return None
                content = response.read(MAX_BODY_BYTES + 1)
                if len(content) > MAX_BODY_BYTES:
                    raise CollectionError(
                        "The response exceeded the download size limit."
                    )
                return content
        except HTTPError as error:
            status = error.code
            error.close()
            if status in missing:
                return None
            if status == 403 and before_attempt is not None:
                raise CollectionError(
                    "PSA returned HTTP 403. Ask PSA to confirm Public API access "
                    "for your account, then rerun to resume."
                ) from None
            if status == 429 and before_attempt is not None:
                raise QuotaReached(
                    "PSA returned HTTP 429. Resume after its quota resets."
                ) from None
            message = f"HTTP {status} from {urlsplit(url).hostname}"
            if status not in {500, 502, 503, 504}:
                raise CollectionError(message) from None
        except (URLError, TimeoutError, http.client.HTTPException):
            message = f"Network error from {urlsplit(url).hostname}"
        if attempt < 2:
            delay = 2**attempt
            print(f"{message}. Retrying in {delay}s.", file=sys.stderr, flush=True)
            time.sleep(delay)
    raise CollectionError(message)


def decode_json(content, provider):
    if content is None:
        return None
    try:
        return json.loads(content)
    except ValueError:
        raise CollectionError(f"{provider} returned invalid JSON.") from None


class PsaClient:
    def __init__(self, token):
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
        self.calls = 0
        self.next_call = 0.0

    def before_attempt(self, method, cert_number):
        if self.calls >= PSA_CALL_LIMIT:
            raise QuotaReached(f"Reached the {PSA_CALL_LIMIT}-call limit for this run.")
        time.sleep(max(0, self.next_call - time.monotonic()))
        self.calls += 1
        self.next_call = time.monotonic() + 1
        print(
            f"PSA request {self.calls}/{PSA_CALL_LIMIT}  {method} for cert {cert_number}",
            flush=True,
        )

    def lookup(self, method, cert_number):
        content = fetch(
            f"{PSA_CERT}/{method}/{cert_number}",
            headers=self.headers,
            before_attempt=lambda: self.before_attempt(method, cert_number),
            missing=(204, 404),
        )
        return decode_json(content, "PSA")


def discover(page):
    headers = {
        "x-api-key": require_key("REEF_API_KEY"),
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    body = json.dumps(
        {
            "category": "pokemon",
            "collection": "graded_cards",
            "grader": "PSA",
            "grade": "10",
            "language": "English",
            "sort": "newest_pulled",
            "page": page,
            "limit": PAGE_SIZE,
        }
    ).encode()
    payload = decode_json(
        fetch(REEF_SEARCH, headers=headers, body=body, timeout=90), "ReefAPI"
    )
    if not isinstance(payload, dict) or payload.get("ok") is not True:
        raise CollectionError(
            "ReefAPI rejected the discovery request. Check the key and credits."
        )
    data = payload.get("data")
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("results"), list)
        or not isinstance(data.get("has_more"), bool)
    ):
        raise CollectionError("ReefAPI returned an unexpected search response.")
    candidates = []
    for result in data["results"]:
        if not isinstance(result, dict):
            raise CollectionError("ReefAPI returned an unexpected result record.")
        card = result.get("card")
        grading = result.get("grading")
        if not isinstance(card, dict) or not isinstance(grading, dict):
            continue
        cert = str(grading.get("cert_number") or "").strip()
        source_url = result.get("url")
        if (
            normalized(card.get("category")) == "POKEMON"
            and normalized(card.get("language")) == "ENGLISH"
            and normalized(grading.get("grader")) == "PSA"
            and grading.get("grade_value") == 10
            and re.fullmatch(r"[0-9]{7,10}", cert)
            and is_https(source_url)
        ):
            candidates.append((cert, source_url))
    return candidates, data["has_more"]


def psa_reports_missing(payload):
    if payload is None:
        return True
    if isinstance(payload, dict):
        message = normalized(payload.get("ServerMessage")).rstrip(".")
        return message in {
            "NO DATA FOUND",
            "INVALID CERTNO",
            "NO IMAGES FOUND",
            "NO IMAGE FOUND",
        }
    return False


def verify_card(payload, cert):
    if psa_reports_missing(payload):
        return None
    if not isinstance(payload, dict) or "PSACert" not in payload:
        raise CollectionError("PSA returned an unexpected certificate response.")
    card = payload["PSACert"]
    if card is None:
        return None
    if not isinstance(card, dict) or not card.get("CertNumber"):
        raise CollectionError("PSA returned an incomplete certificate record.")
    brand = normalized(card.get("Brand"))
    variety = normalized(card.get("Variety"))
    grade = card.get("GradeDescription")
    if card.get("IsDualCert") and card.get("CardGrade"):
        grade = card["CardGrade"]
    if (
        str(card["CertNumber"]).strip() != cert
        or normalized(card.get("Category")) != "TCG CARDS"
        or not re.search(r"\bPOKEMON\b", brand)
        or NON_ENGLISH.search(f"{brand} {variety}")
        or normalized(grade) not in GRADE_TEN
        or normalized(card.get("ItemStatus")) in {"INACTIVE", "DEACTIVATED", "REVOKED"}
    ):
        return None
    return {field: card.get(key) for field, key in IDENTITY_FIELDS.items()}


def scan_urls(payload):
    if psa_reports_missing(payload):
        raise ScanUnavailable("PSA has no scans")
    if not isinstance(payload, list):
        raise CollectionError("PSA returned an unexpected image response.")
    urls = {}
    for image in payload:
        if (
            not isinstance(image, dict)
            or type(image.get("IsFrontImage")) is not bool
            or "ImageURL" not in image
        ):
            raise CollectionError("PSA returned an unexpected image record.")
        url = image["ImageURL"]
        if is_https(url):
            side = "front" if image["IsFrontImage"] else "back"
            urls.setdefault(side, url)
    if len(urls) != 2 or urls["front"] == urls["back"]:
        raise ScanUnavailable("PSA did not return two distinct scan URLs")
    return urls


def scan_extension(content):
    if not content:
        raise ScanUnavailable("a PSA scan was unavailable")
    try:
        with Image.open(io.BytesIO(content)) as image:
            extension = IMAGE_EXTENSIONS.get(image.format)
            if extension is None:
                raise ScanUnavailable(
                    "an official scan has an unsupported image format"
                )
            image.verify()
        with Image.open(io.BytesIO(content)) as image:
            image.load()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ScanUnavailable("an official scan did not decode") from None
    return extension


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(dir=path.parent)
    temp_path = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as temporary:
            temporary.write(content)
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)


def collect_pair(client, cert, data_dir, folder):
    paths = {}
    for side in ("front", "back"):
        for extension in IMAGE_EXTENSIONS.values():
            path = folder / f"{side}{extension}"
            if path.is_file():
                try:
                    if scan_extension(path.read_bytes()) == extension:
                        paths[side] = path.relative_to(data_dir).as_posix()
                        break
                except ScanUnavailable:
                    continue
    if len(paths) == 2:
        print(f"Reusing both local scans for cert {cert}", flush=True)
        return paths

    urls = scan_urls(client.lookup("GetImagesByCertNumber", cert))
    pending = {}
    for side in ("front", "back"):
        if side in paths:
            print(f"Reusing the local {side} scan for cert {cert}", flush=True)
            continue
        print(f"Downloading the {side} scan for cert {cert}", flush=True)
        content = fetch(urls[side], missing=(204, 404, 410))
        pending[side] = (folder / f"{side}{scan_extension(content)}", content)
    if folder.exists():
        for path, content in pending.values():
            atomic_write(path, content)
    else:
        with tempfile.TemporaryDirectory(
            dir=folder.parent, prefix=".pair-"
        ) as directory:
            staging = Path(directory)
            for path, content in pending.values():
                (staging / path.name).write_bytes(content)
            staging.replace(folder)
    for side, (path, _) in pending.items():
        paths[side] = path.relative_to(data_dir).as_posix()
    return paths


@contextmanager
def collection_lock(path):
    # The OS releases this lock even if the process is interrupted.
    with path.open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise CollectionError(
                    "Another collector is using this data directory."
                ) from None
        else:
            import fcntl

            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise CollectionError(
                    "Another collector is using this data directory."
                ) from None
        yield


def initialize_checkpoint(db):
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS cards (
            cert_number TEXT PRIMARY KEY,
            source_url TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            metadata TEXT,
            front_path TEXT,
            back_path TEXT
        );
        CREATE TABLE IF NOT EXISTS discovery (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            next_page INTEGER NOT NULL
        );
        INSERT OR IGNORE INTO discovery VALUES (1, 1);
    """)


def reopen_incomplete_pairs(db, data_dir):
    complete = db.execute(
        "SELECT cert_number, front_path, back_path FROM cards WHERE status = 'complete'"
    ).fetchall()
    missing = []
    for card in complete:
        paths = (data_dir / card["front_path"], data_dir / card["back_path"])
        if any(not path.is_file() or path.stat().st_size == 0 for path in paths):
            missing.append((card["cert_number"],))
    with db:
        db.executemany(
            "UPDATE cards SET status = 'pending' WHERE cert_number = ?", missing
        )


def publish_manifest(db, data_dir):
    complete = db.execute(
        "SELECT * FROM cards WHERE status = 'complete' ORDER BY rowid"
    ).fetchall()
    rows = [
        {
            **json.loads(card["metadata"]),
            "cert_number": card["cert_number"],
            "source_url": card["source_url"],
            "grade": 10,
            "language": "English",
            "front_path": card["front_path"],
            "back_path": card["back_path"],
        }
        for card in complete
    ]
    path = data_dir / MANIFEST_PATH
    if rows or path.exists():
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
        content = buffer.getvalue().encode("utf-8")
        if not path.is_file() or path.read_bytes() != content:
            atomic_write(path, content)
    return len(rows)


def next_candidate(db):
    while True:
        card = db.execute(
            "SELECT * FROM cards WHERE status = 'pending' ORDER BY rowid LIMIT 1"
        ).fetchone()
        if card:
            return card
        page = db.execute("SELECT next_page FROM discovery WHERE id = 1").fetchone()[0]
        if page > MAX_DISCOVERY_PAGES:
            return None
        print(f"Searching Courtyard for candidates on page {page}", flush=True)
        candidates, has_more = discover(page)
        next_page = page + 1 if has_more else MAX_DISCOVERY_PAGES + 1
        with db:
            added = db.executemany(
                "INSERT OR IGNORE INTO cards(cert_number, source_url) VALUES (?, ?)",
                candidates,
            ).rowcount
            db.execute("UPDATE discovery SET next_page = ? WHERE id = 1", (next_page,))
        print(
            f"Found {len(candidates)} matching listings and queued {added} new certificates.",
            flush=True,
        )


def mark_skipped(db, cert, reason):
    with db:
        db.execute("UPDATE cards SET status = 'skipped' WHERE cert_number = ?", (cert,))
    print(f"Skipped cert {cert} ({reason})", file=sys.stderr, flush=True)


def run_collection(db, data_dir, scan_dir, limit):
    reopen_incomplete_pairs(db, data_dir)
    completed = publish_manifest(db, data_dir)
    pending = db.execute(
        "SELECT COUNT(*) FROM cards WHERE status = 'pending'"
    ).fetchone()[0]
    print(
        f"Checkpoint has {pending} queued candidates and {completed}/{limit} complete pairs.",
        flush=True,
    )
    if completed >= limit:
        print(f"{completed}/{limit} certificates complete. No requests needed.")
        return 0

    client = PsaClient(require_key("PSA_API_TOKEN"))
    try:
        while completed < limit:
            candidate = next_candidate(db)
            if candidate is None:
                print(
                    f"Discovery exhausted at {completed}/{limit} complete.",
                    file=sys.stderr,
                )
                return 2
            cert = candidate["cert_number"]
            if candidate["metadata"] is None:
                metadata = verify_card(client.lookup("GetByCertNumber", cert), cert)
                if metadata is None:
                    mark_skipped(db, cert, "PSA did not confirm an eligible card")
                    continue
                with db:
                    db.execute(
                        "UPDATE cards SET metadata = ? WHERE cert_number = ?",
                        (json.dumps(metadata), cert),
                    )
            else:
                print(f"Reusing PSA verification for cert {cert}", flush=True)
            try:
                paths = collect_pair(client, cert, data_dir, scan_dir / cert)
            except ScanUnavailable as error:
                mark_skipped(db, cert, str(error))
                continue
            with db:
                db.execute(
                    "UPDATE cards SET status = 'complete', front_path = ?, back_path = ? WHERE cert_number = ?",
                    (paths["front"], paths["back"], cert),
                )
            completed = publish_manifest(db, data_dir)
            print(
                f"{completed}/{limit} certificates complete. Saved both scans for {cert}.",
                flush=True,
            )
    except QuotaReached as error:
        print(
            f"{error} Saved {completed}/{limit} complete certificates. Rerun to resume.",
            file=sys.stderr,
        )
        return 2
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=100,
        help="target number of complete certificates (default: 100)",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=REPO_DATA,
        help="output data directory (default: repo data/)",
    )
    args = parser.parse_args(argv)
    if args.limit < 1:
        parser.error("--limit must be positive")
    data_dir = args.data_dir.resolve()
    scan_dir = data_dir / "raw" / "psa_scans" / "psa10"
    checkpoint = scan_dir / ".checkpoint.sqlite3"
    manifest = data_dir / MANIFEST_PATH
    manifest_note = (
        "" if manifest.is_file() else " (created after the first complete pair)"
    )
    print(f"Collecting {args.limit} English PSA 10 Pokemon cards", flush=True)
    print(f"Scan folder  {scan_dir}", flush=True)
    print(f"Manifest     {manifest}{manifest_note}", flush=True)
    print(f"Checkpoint   {checkpoint}", flush=True)
    try:
        if not checkpoint.exists():
            require_key("PSA_API_TOKEN")
            require_key("REEF_API_KEY")
        scan_dir.mkdir(parents=True, exist_ok=True)
        with (
            collection_lock(scan_dir / ".collector.lock"),
            closing(sqlite3.connect(checkpoint)) as db,
        ):
            initialize_checkpoint(db)
            return run_collection(db, data_dir, scan_dir, args.limit)
    except (CollectionError, OSError, sqlite3.Error) as error:
        print(f"Collection stopped. {error}", file=sys.stderr, flush=True)
        return 1
    except KeyboardInterrupt:
        print(
            "Collection interrupted. Rerun to resume from the checkpoint.",
            file=sys.stderr,
        )
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
