"""Write preprocessing overrides for official PSA scans, plus a review sheet.

    uv run --no-sync python scripts/psa_scan_overrides.py \
        --manifest data/manifests/psa_pilot.v1.jsonl --data-root data \
        --fixes data/annotations/psa-scan-edge-fixes.v1.json \
        --output data/annotations/psa-scan-overrides.v1.json

Finds the card in every complete psa_scan capture with
``graide.preprocessing.psa_scan``, then applies the hand corrections in
``--fixes``: a JSON object mapping capture ID to side to edge ("top",
"bottom", "left", "right") to a shift in pixels along the image axis. The
result is written in the overrides format that
``python -m graide.preprocessing --overrides`` accepts.

The review sheet (by default ``<data-root>/interim/<output name>.jpg``, outside
Git) shows each side's four edge midpoints zoomed in with the outline in red.
The red line should sit exactly where the card meets the slab: just inside the
wall's bright stripes on the left and right, and just inside the dark band on
the top and bottom. Add a fix for any edge that misses and rerun.
"""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from graide.preprocessing.psa_scan import find_card_in_psa_scan

EDGE_CORNERS = {
    "top": ([0, 1], 1),
    "bottom": ([2, 3], 1),
    "left": ([0, 3], 0),
    "right": ([1, 2], 0),
}
TILE = 80


def apply_fixes(quad, fixes):
    quad = np.float32(quad).copy()
    for edge, shift in fixes.items():
        corners, axis = EDGE_CORNERS[edge]
        quad[corners, axis] += float(shift)
    return quad


def edge_tiles(image, quad):
    """Zoomed midpoints of the top, right, bottom and left edges, outline in red."""
    radius = max(8, int(30 * image.shape[1] / 1430))
    midpoints = [(quad[i] + quad[(i + 1) % 4]) / 2 for i in range(4)]
    tiles = []
    for x, y in midpoints:
        x0, y0 = int(x) - radius, int(y) - radius
        padded = cv2.copyMakeBorder(
            image, radius, radius, radius, radius, cv2.BORDER_CONSTANT
        )
        crop = padded[y0 + radius : y0 + 3 * radius, x0 + radius : x0 + 3 * radius]
        crop = cv2.resize(crop, (TILE, TILE), interpolation=cv2.INTER_AREA)
        local = (quad - [x0, y0]) * (TILE / (2 * radius))
        cv2.polylines(crop, [np.int32(np.round(local))], True, (0, 0, 255), 1)
        tiles.append(crop)
    return np.hstack(tiles)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fixes", type=Path, help="JSON of reviewed edge corrections")
    parser.add_argument("--sheet", type=Path, help="review sheet path (JPEG)")
    args = parser.parse_args(argv)
    sheet_path = args.sheet or args.data_root / "interim" / f"{args.output.stem}.jpg"
    fixes = json.loads(args.fixes.read_text(encoding="utf-8")) if args.fixes else {}

    records = [
        json.loads(line)
        for line in args.manifest.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    captures = [
        r
        for r in records
        if r.get("record_type") == "capture"
        and r.get("source") == "psa_scan"
        and r.get("status") == "complete"
    ]
    unknown = sorted(set(fixes) - {c["capture_id"] for c in captures})
    if unknown:
        parser.error(f"fixes name captures not in the manifest: {', '.join(unknown)}")

    overrides, rows, failures = {}, [], []
    for capture in sorted(captures, key=lambda r: r["capture_id"]):
        sides = {}
        for side in ("front", "back"):
            path = args.data_root / capture["images"][side]["path"]
            image = cv2.imread(
                str(path), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION
            )
            if image is None:
                failures.append(f"{capture['capture_id']} {side}")
                continue
            quad = apply_fixes(
                find_card_in_psa_scan(image),
                fixes.get(capture["capture_id"], {}).get(side, {}),
            )
            sides[side] = [[round(float(x), 1), round(float(y), 1)] for x, y in quad]
            label = np.full((TILE, 150, 3), 255, np.uint8)
            name = capture["capture_id"].removeprefix("psa-").removesuffix("-scan")
            cv2.putText(
                label,
                f"{name} {side}",
                (3, TILE // 2 + 4),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.4,
                (0, 0, 0),
                1,
            )
            rows.append(
                np.hstack(
                    [
                        label,
                        edge_tiles(image, quad),
                        np.full((TILE, 10, 3), 255, np.uint8),
                    ]
                )
            )
        if sides:
            overrides[capture["capture_id"]] = sides

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(overrides, indent=1) + "\n", encoding="utf-8")
    if rows:
        columns = 4
        per_column = -(-len(rows) // columns)
        rows += [np.full_like(rows[0], 255)] * (per_column * columns - len(rows))
        sheet = np.hstack(
            [
                np.vstack(rows[i * per_column : (i + 1) * per_column])
                for i in range(columns)
            ]
        )
        sheet_path.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(sheet_path), sheet, [cv2.IMWRITE_JPEG_QUALITY, 90])
    print(f"{len(overrides)} captures written to {args.output}; review {sheet_path}")
    for failure in failures:
        print(f"  unreadable: {failure}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
