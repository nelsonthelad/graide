"""Market prices for a card: raw, and PSA grades around the predicted grade.

Prices come from PokeInvest (https://www.pokeinvest.io), which files completed
sales from eBay, TCGplayer and auction houses to one card and one grade and
reports the median. The free key (1,000 calls a month) is requested with an
email at https://www.pokeinvest.io/data-api/free and goes in ``.env``:

    POKEINVEST_API_KEY=...

PokeInvest asks that "Prices by PokeInvest" links to its site wherever the
prices appear; the demo does that.

Looking up a card costs two calls (search, then prices); answers are cached in
``data/interim/price-cache`` for a day so repeat demos cost nothing.

``data/prices/manual_prices.csv`` can hold prices typed in by hand for cards
the service does not cover, or for a demo without internet access. A row whose
``query`` matches the typed card is used instead of the service.

Try it from the command line:

    python -m graide.pricing "charizard base set 4" --grade 9
"""

import csv
import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from ..config import DATA_DIR, load_env_file, use_system_certificates

BASE_URL = "https://www.pokeinvest.io"
ATTRIBUTION = {"text": "Prices by PokeInvest", "url": BASE_URL}
CACHE_SECONDS = 24 * 3600
MANUAL_PRICES = DATA_DIR / "prices" / "manual_prices.csv"
GRADE_NUMBERS = {"6_or_below": 6, "6 or below": 6, "7": 7, "8": 8, "9": 9, "10": 10}


class PriceError(Exception):
    """A lookup failed; the message is safe to show in the app."""


@dataclass
class GradePrice:
    median_usd: float
    sales: int | None = None
    window_days: int | None = None

    def as_dict(self):
        return {
            "median_usd": self.median_usd,
            "sales": self.sales,
            "window_days": self.window_days,
        }


@dataclass
class CardPrices:
    card_id: str
    name: str
    set_name: str
    raw: GradePrice | None
    psa: dict[int, GradePrice] = field(default_factory=dict)
    source: str = "PokeInvest"


def grade_window(grade) -> list[int]:
    """The predicted grade with one below and one above, within PSA 1 to 10."""
    g = grade if isinstance(grade, int) else GRADE_NUMBERS.get(str(grade))
    if g is None:
        raise ValueError(f"Unknown grade: {grade}")
    return [n for n in (g - 1, g, g + 1) if 1 <= n <= 10]


# ---- parsing (tolerant: the service documents fields but not every shape) ----


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _grade_price(entry) -> GradePrice | None:
    if not isinstance(entry, dict):
        value = _number(entry)
        return GradePrice(value) if value is not None else None
    for key in ("median_usd", "median", "price_usd", "price", "avg"):
        value = _number(entry.get(key))
        if value is not None:
            sales = entry.get("sales", entry.get("sale_count"))
            return GradePrice(
                value,
                int(sales) if _number(sales) is not None else None,
                entry.get("window_days"),
            )
    return None


def _psa_grade(grader, grade):
    if str(grader).strip().upper() != "PSA":
        return None
    match = re.fullmatch(r"\s*(\d+)\s*", str(grade))
    return int(match.group(1)) if match and 1 <= int(match.group(1)) <= 10 else None


def parse_prices(data: dict, card_id: str) -> CardPrices:
    """Normalise a /api/prices response."""
    psa: dict[int, GradePrice] = {}
    graded = data.get("graded", [])
    if isinstance(graded, list):
        for entry in graded:
            if isinstance(entry, dict):
                g = _psa_grade(entry.get("grader", ""), entry.get("grade", ""))
                price = _grade_price(entry)
                if g and price:
                    psa[g] = price
    elif isinstance(graded, dict):  # {"PSA": {"10": {...}}} or {"PSA 10": {...}}
        for key, value in graded.items():
            if isinstance(value, dict) and str(key).upper() == "PSA":
                for grade, entry in value.items():
                    g, price = _psa_grade("PSA", grade), _grade_price(entry)
                    if g and price:
                        psa[g] = price
            else:
                match = re.fullmatch(r"\s*PSA\s*(\d+)\s*", str(key), re.I)
                price = _grade_price(value)
                if match and price:
                    psa[int(match.group(1))] = price
    raw = _grade_price(data.get("ungraded", data.get("raw")))
    return CardPrices(
        card_id=str(data.get("pokeinvest_id", card_id)),
        name=str(data.get("name", "")),
        set_name=str(data.get("set_name", data.get("set", ""))),
        raw=raw,
        psa=psa,
    )


def parse_search(data) -> list[dict]:
    """Normalise a /api/search response to [{id, name, set_name}]."""
    items = data
    if isinstance(data, dict):
        items = next((v for k, v in data.items() if isinstance(v, list)), [])
    out = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        card_id = (
            item.get("pokeinvest_id")
            or item.get("id")
            or item.get("card_id")
            or item.get("db_id")
        )
        if not card_id:
            continue
        out.append(
            {
                "id": str(card_id),
                "name": str(item.get("name", "")),
                "set_name": str(item.get("set_name", item.get("set", ""))),
            }
        )
    return out


def query_variants(query: str) -> list[str]:
    """The typed query, then looser forms: "castform 20/191" -> "castform 20" -> "castform"."""
    variants = [query]
    number = re.search(r"(\d+)\s*/\s*\d+", query)
    if number:
        name = (query[: number.start()] + query[number.end() :]).strip()
        variants += [f"{name} {int(number.group(1))}".strip(), name]
    return [v for i, v in enumerate(variants) if v and v not in variants[:i]]


# ---- manual prices ----


_COLLECTOR_NUMBER = re.compile(r"\b(\d+)\s*/\s*(\d+)\b")


def _normalise(query: str) -> str:
    """Lower case, single spaces and no leading zeros in collector numbers."""
    text = " ".join(query.lower().split())
    text = _COLLECTOR_NUMBER.sub(lambda m: f"{int(m[1])}/{int(m[2])}", text)
    return re.sub(r"\b0+(\d)", r"\1", text)


def _card_identity(query: str) -> tuple[str, str | None]:
    number = _COLLECTOR_NUMBER.search(query)
    name = " ".join(_COLLECTOR_NUMBER.sub(" ", query).split())
    return name, number[0] if number else None


def manual_prices(query: str, path: Path = MANUAL_PRICES) -> CardPrices | None:
    """Return a unique saved identity match, preferring the full saved query."""
    if not path.is_file():
        return None
    typed = _normalise(query)
    name, number = _card_identity(typed)
    if not name:
        return None
    exact, partial = [], []
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = _normalise(row.get("query", ""))
            saved_name, saved_number = _card_identity(key)
            if not saved_name:
                continue
            if typed == key:
                exact.append((key, row))
                continue
            if number != saved_number:
                continue
            display_name, _ = _card_identity(_normalise(row.get("name", "")))
            if any(
                name == candidate
                or (
                    len(name.split()) >= 2
                    and candidate.startswith(name + " ")
                )
                for candidate in (saved_name, display_name)
            ):
                partial.append((key, row))
    matches = exact or partial
    if len(matches) != 1:
        return None
    key, row = matches[0]
    psa = {}
    for grade in range(1, 11):
        value = _number(row.get(f"psa{grade}"))
        if value is not None:
            psa[grade] = GradePrice(value)
    raw = _number(row.get("raw"))
    return CardPrices(
        card_id=f"manual:{key}",
        name=row.get("name", ""),
        set_name=row.get("set_name", ""),
        raw=GradePrice(raw) if raw is not None else None,
        psa=psa,
        source=row.get("source") or "entered by hand",
    )


MANUAL_COLUMNS = ["query", "name", "set_name", "raw", *(f"psa{g}" for g in range(6, 11)), "source"]


def save_manual_prices(query: str, prices: CardPrices, path: Path = MANUAL_PRICES) -> None:
    """Write (or replace) the row for ``query`` so the demo has prices without internet."""
    key = _normalise(query)
    rows = []
    if path.is_file():
        with path.open(newline="", encoding="utf-8") as f:
            rows = [r for r in csv.DictReader(f) if _normalise(r.get("query", "")) != key]

    def cell(entry):
        return f"{entry.median_usd:.2f}" if entry is not None else ""

    rows.append(
        {
            "query": key,
            "name": prices.name,
            "set_name": prices.set_name,
            "raw": cell(prices.raw),
            **{f"psa{g}": cell(prices.psa.get(g)) for g in range(6, 11)},
            "source": f"{prices.source}, saved {time.strftime('%Y-%m-%d')}",
        }
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=MANUAL_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


# ---- service client ----


class PriceClient:
    def __init__(
        self,
        api_key: str | None = None,
        cache_dir: Path | None = None,
        timeout: float = 15,
    ):
        load_env_file()
        use_system_certificates()
        self.api_key = (
            api_key if api_key is not None else os.environ.get("POKEINVEST_API_KEY", "")
        ).strip()
        self.cache_dir = (
            cache_dir if cache_dir is not None else DATA_DIR / "interim" / "price-cache"
        )
        self.timeout = timeout

    def _get(self, path: str, needs_key: bool):
        url = BASE_URL + path
        cache = self.cache_dir / (
            hashlib.sha256(url.encode()).hexdigest()[:24] + ".json"
        )
        if cache.is_file() and time.time() - cache.stat().st_mtime < CACHE_SECONDS:
            return json.loads(cache.read_text(encoding="utf-8"))
        if needs_key and not self.api_key:
            if cache.is_file():  # an older saved answer beats asking for a key
                return json.loads(cache.read_text(encoding="utf-8"))
            raise PriceError(
                "Add POKEINVEST_API_KEY to .env to look up prices (free key at pokeinvest.io)."
            )
        headers = {
            "Accept": "application/json",
            "User-Agent": "GrAIde student project (COMP 3106)",
        }
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        try:
            with urlopen(
                Request(url, headers=headers), timeout=self.timeout
            ) as response:
                data = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code in (401, 403):
                raise PriceError(
                    "The price service rejected the API key. Check POKEINVEST_API_KEY in .env."
                ) from exc
            if exc.code == 404:
                raise PriceError(
                    "The price service has no record of that card."
                ) from exc
            if exc.code == 429:
                raise PriceError(
                    "The price service's call limit was reached. Try again later."
                ) from exc
            raise PriceError(
                f"The price service answered with HTTP {exc.code}."
            ) from exc
        except (URLError, TimeoutError, OSError) as exc:
            # Offline (e.g. at the demo): an older saved answer beats no prices.
            if cache.is_file():
                return json.loads(cache.read_text(encoding="utf-8"))
            raise PriceError(
                "Could not reach the price service. Check the internet connection."
            ) from exc
        except json.JSONDecodeError as exc:
            raise PriceError("The price service sent an unexpected answer.") from exc
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(data), encoding="utf-8")
        return data

    def search(self, query: str) -> list[dict]:
        return parse_search(
            self._get("/api/search?" + urlencode({"q": query}), needs_key=False)
        )

    def prices(self, card_id: str) -> CardPrices:
        return parse_prices(
            self._get("/api/prices/" + quote(card_id, safe="/"), needs_key=True),
            card_id,
        )

    def lookup(
        self, query: str, *, use_manual: bool = True
    ) -> tuple[CardPrices, list[dict]]:
        """Prices for the best match, plus the other matches so the user can check."""
        query = query.strip()
        if not query:
            raise PriceError(
                "Type the card's name and number, for example: castform 020/191."
            )
        manual = manual_prices(query) if use_manual else None
        if manual is not None:
            return manual, []
        matches = []
        for variant in query_variants(query):
            matches = self.search(variant)
            if matches:
                break
        if not matches:
            raise PriceError(
                "No card matched. Try the name with the set name or card number."
            )
        return self.prices(matches[0]["id"]), matches[1:5]


def price_summary(
    prices: CardPrices, grade, probabilities: dict | None = None, alternatives=()
) -> dict:
    """What the app shows: raw, PSA grades around the predicted grade, and an expected value."""
    predicted = grade if isinstance(grade, int) else GRADE_NUMBERS[str(grade)]
    rows = [
        {
            "grade": g,
            "predicted": g == predicted,
            **(prices.psa[g].as_dict() if g in prices.psa else {"median_usd": None}),
        }
        for g in grade_window(predicted)
    ]
    expected = None
    if probabilities:
        total, weight = 0.0, 0.0
        for label, p in probabilities.items():
            g = GRADE_NUMBERS.get(str(label))
            if g in prices.psa and p:
                total += float(p) * prices.psa[g].median_usd
                weight += float(p)
        if weight >= 0.8:  # only when most of the probability has a price
            expected = round(total / weight, 2)
    return {
        "card": {
            "id": prices.card_id,
            "name": prices.name,
            "set_name": prices.set_name,
        },
        "currency": "USD",
        "raw": prices.raw.as_dict() if prices.raw else None,
        "grades": rows,
        "expected_graded_value": expected,
        "source": prices.source,
        "attribution": ATTRIBUTION if prices.source.startswith("PokeInvest") else None,
        "other_matches": list(alternatives),
    }


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Look up raw and PSA prices for a card."
    )
    parser.add_argument(
        "query",
        nargs="+",
        help='card name and number, e.g. "castform 020/191" (quote each card)',
    )
    parser.add_argument(
        "--grade", default="9", help="predicted grade (6 or below = 6, then 7 to 10)"
    )
    parser.add_argument(
        "--show-raw-json", action="store_true", help="print the service's raw answers"
    )
    parser.add_argument(
        "--save",
        action="store_true",
        help=f"look each card up online and save its prices to {MANUAL_PRICES.name} "
        "so the demo shows them without internet or an API key",
    )
    args = parser.parse_args(argv)
    client = PriceClient()
    if args.save:
        failed = 0
        for query in args.query:
            try:
                prices, _ = client.lookup(query, use_manual=False)
            except PriceError as exc:
                print(f"{query}: {exc}")
                failed += 1
                continue
            save_manual_prices(query, prices)
            raw = f"${prices.raw.median_usd:,.2f}" if prices.raw else "no raw sales"
            print(f"{query}: saved {prices.name} ({prices.set_name}), raw {raw}, "
                  f"PSA {', '.join(str(g) for g in sorted(prices.psa) if g >= 6) or 'none'}")
        return 1 if failed else 0
    if len(args.query) > 1:
        parser.error("look up one card at a time, or add --save to save several")
    args.query = args.query[0]
    try:
        if args.show_raw_json:
            search = client._get(
                "/api/search?" + urlencode({"q": args.query}), needs_key=False
            )
            print("search:", json.dumps(search, indent=1)[:3000])
            matches = parse_search(search)
            if matches:
                print(
                    "prices:",
                    json.dumps(
                        client._get(
                            "/api/prices/" + quote(matches[0]["id"], safe="/"), True
                        ),
                        indent=1,
                    )[:4000],
                )
        prices, others = client.lookup(args.query)
    except PriceError as exc:
        print(exc)
        return 1
    summary = price_summary(prices, args.grade, alternatives=others)
    card = summary["card"]
    print(f"{card['name']} ({card['set_name']})  [{summary['source']}]")

    def fmt(entry):
        if not entry or entry.get("median_usd") is None:
            return "no recent sales"
        sales = f", {entry['sales']} sales" if entry.get("sales") else ""
        return f"${entry['median_usd']:,.2f}{sales}"

    print(f"  Raw:    {fmt(summary['raw'])}")
    for row in summary["grades"]:
        mark = "  <- predicted" if row["predicted"] else ""
        print(f"  PSA {row['grade']:<3}{fmt(row)}{mark}")
    for other in summary["other_matches"]:
        print(f"  also matched: {other['name']} ({other['set_name']})")
    return 0
