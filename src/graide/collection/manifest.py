"""The shared card manifest: one row per card image pair, from every source.

`data/manifests/cards.csv` connects each card's identity, image pair, source,
known PSA grade (if any) and split. Collection scripts add rows with
`upsert`; nothing else writes to it. Paths are relative to the data folder.

Sources
    psa_scan    official PSA scans (scripts/collect_psa10_pokemon.py, imported)
    ebay        photos of PSA slabs from eBay listings (graide.collection.ebay)
    box_raw     raw cards photographed in the GrAIde capture box
    phone_slab  phone photos of slabs the team owns

`grade` is only ever a grade PSA assigned. Human estimates for raw cards go
in `human_grade` so they are never mistaken for ground truth.

    python -m graide.collection.manifest --import-psa10   # merge the PSA 10 manifest
    python -m graide.collection.manifest --summary
"""

import argparse
import csv
import os
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from ..config import DATA_DIR, MANIFEST_PATH, grade_to_class

FIELDS = (
    "image_id",      # unique: psa_<cert>, ebay_<item id>, box_<card id>, ...
    "source",        # psa_scan | ebay | box_raw | phone_slab
    "cert_number",
    "grade",         # PSA grade; blank when unknown
    "human_grade",   # team consensus estimate for raw cards (not ground truth)
    "card_name",
    "set_name",
    "card_number",
    "year",
    "language",
    "front_path",
    "back_path",
    "extra_paths",   # other listing photos, separated by ';'
    "source_url",
    "demo",          # 1 = kept for the live demo
    "dup_of",        # set by dedupe: image_id of the row this duplicates
    "group",         # set by split: rows in one group share a split
    "split",         # set by split: train | val | test | box | demo
)


def read_manifest(path: Path = MANIFEST_PATH) -> list[dict]:
    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return [{field: row.get(field, "") or "" for field in FIELDS} for row in rows]


def write_manifest(rows: Iterable[dict], path: Path = MANIFEST_PATH) -> None:
    rows = sorted(rows, key=lambda r: r["image_id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(tmp, path)  # never leaves a half-written manifest


def upsert(new_rows: Iterable[dict], path: Path = MANIFEST_PATH) -> int:
    """Add rows or update rows with the same image_id; returns how many were new.

    Only non-empty values overwrite, so one script never erases what another
    filled in.
    """
    rows = {r["image_id"]: r for r in read_manifest(path)}
    added = 0
    for row in new_rows:
        row = {k: "" if v is None else str(v) for k, v in row.items() if k in FIELDS}
        existing = rows.get(row["image_id"])
        if existing is None:
            rows[row["image_id"]] = {field: row.get(field, "") for field in FIELDS}
            added += 1
        else:
            existing.update({k: v for k, v in row.items() if v != ""})
    write_manifest(rows.values(), path)
    return added


def import_psa10(psa10_csv: Path, path: Path = MANIFEST_PATH) -> int:
    """Copy rows from the PSA 10 collector's manifest into the shared one."""
    with psa10_csv.open(newline="", encoding="utf-8") as f:
        source = list(csv.DictReader(f))
    return upsert(
        (
            {
                "image_id": f"psa_{r['cert_number']}",
                "source": "psa_scan",
                "cert_number": r["cert_number"],
                "grade": r.get("grade", ""),
                "card_name": " ".join(filter(None, (r.get("subject"), r.get("variety")))),
                "set_name": r.get("brand", ""),
                "card_number": r.get("card_number", ""),
                "year": r.get("year", ""),
                "language": r.get("language", ""),
                "front_path": r.get("front_path", ""),
                "back_path": r.get("back_path", ""),
                "source_url": r.get("source_url", ""),
            }
            for r in source
        ),
        path,
    )


def summary(rows: list[dict]) -> str:
    counts = Counter((r["source"], grade_to_class(r["grade"]) or "-") for r in rows)
    sources = sorted({s for s, _ in counts})
    classes = ["6_or_below", "7", "8", "9", "10", "-"]
    lines = [f"{'source':<12}" + "".join(f"{c:>12}" for c in classes)]
    for s in sources:
        lines.append(f"{s:<12}" + "".join(f"{counts[(s, c)]:>12}" for c in classes))
    return "\n".join(lines)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--import-psa10", nargs="?", const=DATA_DIR / "manifests" / "psa10_pokemon.csv",
                        type=Path, metavar="CSV", help="merge the PSA 10 collector's manifest")
    parser.add_argument("--summary", action="store_true", help="count cards by source and grade class")
    args = parser.parse_args(argv)
    if args.import_psa10:
        print(f"{import_psa10(args.import_psa10)} new rows from {args.import_psa10}")
    print(summary(read_manifest()))


if __name__ == "__main__":
    main()
