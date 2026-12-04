"""Transport, scan validation, and file operations shared by PSA collectors."""

import http.client
import io
import json
import os
import re
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from PIL import Image

PSA_CERT = "https://api.psacard.com/publicapi/cert"
PSA_CALL_LIMIT = 100
MAX_BODY_BYTES = 25 * 1024 * 1024
IMAGE_EXTENSIONS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "AVIF": ".avif"}
NON_ENGLISH = re.compile(
    r"\b(?:JAPANESE|CHINESE|KOREAN|FRENCH|GERMAN|ITALIAN|SPANISH|PORTUGUESE|"
    r"INDONESIAN|THAI|DUTCH|RUSSIAN)\b|\b(?:JP|JPN|CN|CHN|KR|KO|FR|DE|IT|ES|PT|ID|TH|NL|RU)-"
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


def fetch(
    url,
    *,
    headers=None,
    body=None,
    before_attempt=None,
    missing=(),
    timeout=30,
    psa=False,
):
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
            if status in {401, 403} and psa:
                raise CollectionError(
                    f"PSA returned HTTP {status}. Ask PSA to confirm Public API access "
                    "for your account, then rerun to resume."
                ) from None
            if status == 429 and psa:
                raise QuotaReached(
                    "PSA returned HTTP 429. Resume after its quota resets."
                ) from None
            message = f"HTTP {status} from {urlsplit(url).hostname}"
            if status not in {408, 500, 502, 503, 504}:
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
    def __init__(self, token, *, interval=1, limit=PSA_CALL_LIMIT, debit=None):
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
        self.calls = 0
        self.next_call = 0.0
        self.interval = interval
        self.limit = limit
        self.debit = debit

    def pace(self):
        time.sleep(max(0, self.next_call - time.monotonic()))
        self.next_call = time.monotonic() + self.interval

    def before_attempt(self, method, cert_number):
        if self.calls >= self.limit:
            raise QuotaReached(f"Reached the {self.limit}-call limit for this run.")
        self.pace()
        if self.debit is not None:
            self.debit()
        self.calls += 1
        print(
            f"PSA request {self.calls}/{self.limit}  {method} for cert {cert_number}",
            flush=True,
        )

    def lookup(self, method, cert_number):
        content = fetch(
            f"{PSA_CERT}/{method}/{cert_number}",
            headers=self.headers,
            before_attempt=lambda: self.before_attempt(method, cert_number),
            missing=(204, 404),
            psa=True,
        )
        return decode_json(content, "PSA")

    def download(self, url):
        return fetch(url, before_attempt=self.pace, missing=(204, 404, 410), psa=True)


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
