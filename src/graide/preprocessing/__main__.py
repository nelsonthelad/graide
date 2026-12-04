"""Preprocess v1 manifest captures and make a contact sheet for review."""

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict, deque
from pathlib import Path
from tempfile import mkdtemp

from PIL import Image, ImageDraw

from ..collection.validate import read_capture_manifest
from . import SIDES, preprocess_capture

TILE_WIDTH, TILE_HEIGHT = 190, 230


def _read_overrides(path, captures):
    if path is None:
        return {}
    overrides = json.loads(path.read_text(encoding="utf-8"))
    known = {capture.capture_id for capture in captures if not capture.quarantine_reason}
    if not isinstance(overrides, dict) or not overrides.keys() <= known:
        raise ValueError("Overrides must be keyed by complete capture IDs in the manifest.")
    for sides in overrides.values():
        if not isinstance(sides, dict) or not sides.keys() <= set(SIDES):
            raise ValueError("Each capture override must be keyed by front and/or back.")
    return overrides


def _draw_tile(sheet, origin, path, polygon=None):
    if path is None:
        return
    try:
        with Image.open(path) as original:
            image = original.convert("RGB")
    except (OSError, ValueError, Image.DecompressionBombError):
        return
    width, height = image.size
    image.thumbnail((TILE_WIDTH - 12, TILE_HEIGHT - 48))
    if polygon:
        points = [(x * image.width / width, y * image.height / height) for x, y in polygon]
        ImageDraw.Draw(image).line([*points, points[0]], fill="#00ff77", width=2)
    x, y = origin
    sheet.paste(image, (x + (TILE_WIDTH - image.width) // 2, y + 40))


def _write_contact_sheet(output, groups, limit):
    selected = []
    queues = list(groups.values())
    while queues and len(selected) < limit:
        selected.extend(queue.popleft() for queue in queues[: limit - len(selected)])
        queues = [queue for queue in queues if queue]
    if not selected:
        return None

    sheet = Image.new("RGB", (4 * TILE_WIDTH, len(selected) * TILE_HEIGHT), "#20242b")
    draw = ImageDraw.Draw(sheet)
    for row, (capture, folder, info) in enumerate(selected):
        y = row * TILE_HEIGHT
        draw.text((6, y + 4), f"{capture.capture_id} | {capture.source}", fill="white")
        for index, side in enumerate(SIDES):
            record = info["sides"][side]
            x = index * 2 * TILE_WIDTH
            draw.text((x + 6, y + 20), f"{side}: source ({record['status']})", fill="white")
            draw.text((x + TILE_WIDTH + 6, y + 20), f"{side}: rectified", fill="white")
            _draw_tile(sheet, (x, y), capture.image_paths.get(side), record.get("source_polygon"))
            if rectified := record.get("rectified_path"):
                _draw_tile(sheet, (x + TILE_WIDTH, y), folder / rectified)
    path = output / "contact-sheet.jpg"
    sheet.save(path, quality=90)
    return path.name


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--data-root", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path, help="parent for a new run directory")
    parser.add_argument("--overrides", type=Path, help="optional JSON of manually checked card outlines")
    parser.add_argument("--review-limit", type=int, default=10, help="maximum pairs on the contact sheet")
    args = parser.parse_args(argv)
    if args.review_limit < 0:
        parser.error("--review-limit must be nonnegative")

    try:
        with args.manifest.open("rb") as manifest:
            manifest_sha256 = hashlib.file_digest(manifest, "sha256").hexdigest()
        captures = read_capture_manifest(args.manifest, args.data_root)
        overrides = _read_overrides(args.overrides, captures)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        output = Path(mkdtemp(dir=args.output_dir, prefix="preprocess-"))
        groups = defaultdict(deque)
        counts = Counter({"ready": 0, "review": 0, "quarantined": 0})
        rows = []
        for capture in captures:
            row = {"capture_id": capture.capture_id, "source": capture.source}
            if capture.quarantine_reason:
                row.update(status="quarantined", reason=capture.quarantine_reason)
            else:
                folder = output / capture.capture_id
                result = preprocess_capture(
                    capture_id=capture.capture_id,
                    image_paths=capture.image_paths,
                    output_dir=folder,
                    source=capture.source,
                    physical_card_id=capture.physical_card_id,
                    printed_identity_id=capture.printed_identity_id,
                    overrides=overrides.get(capture.capture_id),
                )
                relative = Path(capture.capture_id) / "preprocessing.json"
                side_errors = result.get("side_errors")
                status = "review" if side_errors else "ready"
                row.update(status=status, metadata=relative.as_posix())
                if side_errors:
                    row["side_errors"] = side_errors
                group = groups[capture.source, status]
                if len(group) < args.review_limit:
                    info = json.loads((output / relative).read_text(encoding="utf-8"))
                    group.append((capture, folder, info))
            counts[row["status"]] += 1
            rows.append(row)

        contact_sheet = _write_contact_sheet(output, groups, args.review_limit)
        summary = {
            "manifest_sha256": manifest_sha256,
            "counts": dict(counts),
            "captures": rows,
            "contact_sheet": contact_sheet,
        }
        (output / "summary.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8"
        )
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Preprocessing stopped. {exc}", file=sys.stderr)
        return 1

    print(f"{counts['ready']} ready, {counts['review']} need review, {counts['quarantined']} quarantined")
    print(output / "summary.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
