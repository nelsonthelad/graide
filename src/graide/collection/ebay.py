"""Collect photos of PSA-graded English Pokémon cards from eBay listings.

Uses the official eBay Browse API (free, 5,000 calls a day; each search call
returns up to 200 listings). The PSA grade is read from the listing title;
listings that mention another grader, a lot, a proxy or a non-English card
are skipped. The first photo is taken as the front, and the bluest of the
other photos as the back (a Pokémon card back is mostly blue).

Run it from your own machine with your keys in .env:

    EBAY_CLIENT_ID=...       (App ID of a Production keyset)
    EBAY_CLIENT_SECRET=...   (Cert ID)

    uv run --no-sync python -m graide.collection.ebay --dry-run --grades 9 --per-grade 20
    uv run --no-sync python -m graide.collection.ebay                      # grades 10 to 1
    uv run --no-sync python -m graide.collection.ebay --grades 7 6 5 4 3 --per-grade 600

Re-running skips listings already in the manifest, so it can be run daily.
"""

import argparse
import base64
import io
import json
import os
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image

from ..config import DATA_DIR, load_env_file, use_system_certificates
from .manifest import read_manifest, upsert

TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
SEARCH_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"
CATEGORY_CCG_SINGLES = "183454"  # Collectible Card Games > CCG Individual Cards
PHOTO_DIR = DATA_DIR / "raw" / "ebay_slabs"
TOKEN_CACHE = DATA_DIR / "raw" / "ebay_slabs" / ".token.json"
MAX_PHOTOS = 4
MAX_BYTES = 15 * 1024 * 1024

# "TAG TEAM", "ACE SPEC" and "BREAK" are Pokémon card types, so the TAG and
# ACE graders are only matched when a grade follows them.
REJECT = re.compile(
    r"\b(bgs|beckett|cgc|sgc|ags|gma|hga|mnt|tag\s*\d|ace\s*\d|lot|lots|bundle|proxy|custom|"
    r"orica|reprint|fake|replica|choose|pick|mystery|repack|empty|case\s*only|sticker|"
    r"jumbo|oversized|binder|x\s*\d+|\d+\s*x|japanese|japan|jpn|jp|chinese|korean|"
    r"french|german|italian|spanish|portuguese|indonesian|thai)\b",
    re.I,
)
GRADE = re.compile(
    r"\bPSA\s*[-:#]?\s*(?:gem\s*(?:mint|mt)\s*|mint\s*|nm[-\s]*mt\s*|near\s*mint\s*|"
    r"ex[-\s]*mt\s*|vg[-\s]*ex\s*|ex\s*|vg\s*|good\s*)?(10|[1-9])(?!\.\d|\d)",
    re.I,
)
_GRADE_WORDS = re.compile(
    r"\b(psa\s*\d+|gem\s*(mint|mt)|mint|nm[-\s]*mt|near\s*mint|pokemon|pokémon|tcg|card|graded|slab|holo)\b",
    re.I,
)


def parse_grade(title: str) -> int | None:
    """PSA grade from a listing title, or None when missing or ambiguous."""
    if not title or REJECT.search(title):
        return None
    grades = {int(g) for g in GRADE.findall(title)}
    return grades.pop() if len(grades) == 1 else None


def card_name_from_title(title: str) -> str:
    name = _GRADE_WORDS.sub(" ", title)
    name = re.sub(r"[^\w/#\-' ]+", " ", name)
    return " ".join(name.split())


def hi_res(url: str) -> str:
    """eBay image URLs end in s-l<size>.jpg; ask for the 1600 px version."""
    return re.sub(r"s-l\d+\.", "s-l1600.", url)


def blue_fraction(content: bytes) -> float:
    """Share of strongly blue pixels in an image."""
    with Image.open(io.BytesIO(content)) as image:
        small = np.asarray(image.convert("HSV").resize((160, 220)))
    hue = small[..., 0].astype(int) * 360 // 255
    return float(((hue >= 200) & (hue <= 250) & (small[..., 1] > 120) & (small[..., 2] > 60)).mean())


def _http(request: Request, timeout: int = 30) -> bytes:
    for attempt in range(3):
        try:
            with urlopen(request, timeout=timeout) as response:
                content = response.read(MAX_BYTES + 1)
                if len(content) > MAX_BYTES:
                    raise ValueError("response too large")
                return content
        except HTTPError as error:
            if error.code in (400, 401, 403, 404):
                raise
        except (URLError, TimeoutError):
            pass
        time.sleep(2**attempt)
    raise ConnectionError(f"Could not reach {request.full_url}")


class EbayClient:
    def __init__(self, client_id: str, client_secret: str):
        if not client_id or not client_secret:
            sys.exit("Set EBAY_CLIENT_ID and EBAY_CLIENT_SECRET in .env (see .env.example).")
        self.auth = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
        self.calls = 0

    def token(self) -> str:
        if TOKEN_CACHE.is_file():
            cached = json.loads(TOKEN_CACHE.read_text())
            if cached["expires_at"] > time.time() + 60:
                return cached["access_token"]
        body = urlencode({"grant_type": "client_credentials",
                          "scope": "https://api.ebay.com/oauth/api_scope"}).encode()
        request = Request(TOKEN_URL, data=body, headers={
            "Authorization": f"Basic {self.auth}",
            "Content-Type": "application/x-www-form-urlencoded",
        })
        try:
            data = json.loads(_http(request))
        except HTTPError as error:
            sys.exit(f"eBay rejected the keys (HTTP {error.code}). Check the Production App ID and Cert ID.")
        TOKEN_CACHE.parent.mkdir(parents=True, exist_ok=True)
        TOKEN_CACHE.write_text(json.dumps({
            "access_token": data["access_token"],
            "expires_at": time.time() + int(data.get("expires_in", 7200)),
        }))
        return data["access_token"]

    def search(self, query: str, offset: int) -> list[dict]:
        params = urlencode({"q": query, "category_ids": CATEGORY_CCG_SINGLES, "limit": 200, "offset": offset})
        request = Request(f"{SEARCH_URL}?{params}", headers={
            "Authorization": f"Bearer {self.token()}",
            "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
        })
        self.calls += 1
        try:
            return json.loads(_http(request)).get("itemSummaries", [])
        except HTTPError as error:
            print(f"  search failed: HTTP {error.code}", file=sys.stderr)
            return []


def photo_urls(item: dict) -> list[str]:
    urls = [item.get("image", {}).get("imageUrl")]
    urls += [extra.get("imageUrl") for extra in item.get("additionalImages", [])]
    return [hi_res(u) for u in urls if u][:MAX_PHOTOS]


def save_listing(item: dict, grade: int) -> dict | None:
    """Download a listing's photos and return its manifest row."""
    image_id = "ebay_" + re.sub(r"\W", "_", item["itemId"])
    saved = []
    for k, url in enumerate(photo_urls(item)):
        dest = PHOTO_DIR / f"{image_id}_{k}.jpg"
        try:
            content = dest.read_bytes() if dest.is_file() else _http(Request(url, headers={"User-Agent": "GrAIde/0.1"}))
            with Image.open(io.BytesIO(content)) as image:
                image.verify()
        except (OSError, ValueError, HTTPError, ConnectionError):
            continue
        if not dest.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
            time.sleep(0.3)
        saved.append((dest, content))
    if not saved:
        return None
    front = saved[0][0]
    back = None
    if len(saved) > 1:
        scores = [(blue_fraction(content), dest) for dest, content in saved[1:]]
        best_score, best = max(scores)
        if best_score >= 0.25:
            back = best
    extras = [dest for dest, _ in saved[1:] if dest != back]

    def rel(path):
        return path.relative_to(DATA_DIR).as_posix()

    return {
        "image_id": image_id,
        "source": "ebay",
        "grade": grade,
        "language": "English",
        "card_name": card_name_from_title(item.get("title", "")),
        "front_path": rel(front),
        "back_path": rel(back) if back else "",
        "extra_paths": ";".join(rel(p) for p in extras),
        "source_url": item.get("itemWebUrl", ""),
    }


def collect(client: EbayClient, grades: list[int], per_grade: int, dry_run: bool) -> None:
    seen = {r["image_id"] for r in read_manifest()}
    for grade in grades:
        query = f"PSA {grade} pokemon"
        kept = offset = 0
        print(f"\n== {query}")
        while kept < per_grade and offset < 10_000:
            items = client.search(query, offset)
            if not items:
                break
            offset += len(items)
            for item in items:
                if parse_grade(item.get("title", "")) != grade:
                    continue
                image_id = "ebay_" + re.sub(r"\W", "_", item["itemId"])
                if image_id in seen:
                    continue
                seen.add(image_id)
                if dry_run:
                    print(f"  [{grade}] {item.get('title', '')[:90]}")
                    kept += 1
                elif (row := save_listing(item, grade)) is not None:
                    upsert([row])
                    kept += 1
                if kept >= per_grade:
                    break
            print(f"  {kept} kept from {offset} listings ({client.calls} search calls)")
    print(f"\nDone: {client.calls} search calls used today's 5,000 limit.")


def main(argv=None) -> None:
    load_env_file()
    use_system_certificates()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--grades", type=int, nargs="+", default=list(range(10, 0, -1)))
    parser.add_argument("--per-grade", type=int, default=400)
    parser.add_argument("--dry-run", action="store_true", help="print matching titles, download nothing")
    args = parser.parse_args(argv)
    client = EbayClient(os.environ.get("EBAY_CLIENT_ID", ""), os.environ.get("EBAY_CLIENT_SECRET", ""))
    collect(client, args.grades, args.per_grade, args.dry_run)


if __name__ == "__main__":
    main()
