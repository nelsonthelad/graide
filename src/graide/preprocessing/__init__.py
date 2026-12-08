"""Card isolation and perspective correction for paired captures."""

import hashlib
import json
from functools import partial
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from .tray import find_tray_card

SIDES = ("front", "back")
SLAB_SOURCES = {"psa_scan", "ebay", "phone_slab"}
VERSION = 3
WIDTH, HEIGHT = 630, 880
CROP_FRACTION = 0.15
REVIEW_MARGIN = 24
DETECTION_SIZE = 1200
ASPECT_TOLERANCE = 0.12
MIN_AREA_FRACTION = 0.035
MIN_SHORT_SIDE = 80
MIN_OUTLINE_SUPPORT = 0.55
NESTED_SCORE_MARGIN = 0.10
MIN_SLAB_LENGTH_RATIO = 1.34
MIN_SLAB_WIDTH_FRACTION = 0.68
MIN_SLAB_END_OFFSET = 0.09
MAX_SLAB_END_GAP = 0.22


class ReviewRequired(ValueError):
    """The image needs a retake or a verified manual boundary."""


def _order_quad(points):
    """Order an upright portrait quad TL, TR, BR, BL."""
    center = points.mean(axis=0)
    angles = np.arctan2(points[:, 1] - center[1], points[:, 0] - center[0])
    points = points[np.argsort(angles)]
    lengths = np.linalg.norm(np.roll(points, -1, axis=0) - points, axis=1)
    short_edges = (0, 2) if lengths[0] + lengths[2] < lengths[1] + lengths[3] else (1, 3)
    top = min(short_edges, key=lambda index: (points[index, 1] + points[(index + 1) % 4, 1]))
    return np.roll(points, -top, axis=0).astype(np.float32)


def _dimensions(quad):
    edges = np.linalg.norm(np.roll(quad, -1, axis=0) - quad, axis=1)
    return (edges[0] + edges[2]) / 2, (edges[1] + edges[3]) / 2


def _contains(outer, inner):
    return all(cv2.pointPolygonTest(outer, tuple(point), False) >= 0 for point in inner)


def _same_boundary(a, b):
    intersection, _ = cv2.intersectConvexConvex(a, b)
    union = cv2.contourArea(a) + cv2.contourArea(b) - intersection
    return union > 0 and intersection / union > 0.87


def _edge_support(quad, edge_distance):
    fractions = []
    steps = np.linspace(0.08, 0.92, num=50)[:, None]
    for start, end in zip(quad, np.roll(quad, -1, axis=0), strict=True):
        x, y = np.rint(start + steps * (end - start)).astype(int).T
        fractions.append(np.mean(edge_distance[y, x] <= 4))
    return min(fractions)


def _choose_outline(candidates):
    if not candidates:
        return None
    outer, outer_score = candidates[0]
    for inner, score in candidates[1:]:
        if not _contains(outer, inner) or score > outer_score + NESTED_SCORE_MARGIN:
            return None
    return outer


def _save_debug_image(path, image):
    try:
        Image.fromarray(image).save(path)
    except (OSError, ValueError):
        pass  # Keep the original retake message if the optional preview fails.


def _detect(image, *, slab, debug_prefix=None):
    height, width = image.shape[:2]
    scale = min(1.0, DETECTION_SIZE / max(height, width))
    if scale < 1:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    h, w = image.shape[:2]
    scale_to_source = np.array([w / width, h / height], dtype=np.float32)

    def reject(message, edges):
        if debug_prefix is not None:
            _save_debug_image(debug_prefix.with_suffix(".edges.png"), edges)
        raise ReviewRequired(message)

    if not slab:
        show_tray = None
        if debug_prefix is not None:
            show_tray = partial(_save_debug_image, debug_prefix.with_suffix(".tray.png"))

        tray_found, tray_outlines = find_tray_card(image, _order_quad, on_failure=show_tray)
        if tray_found:
            if tray_outlines is None:
                raise ReviewRequired(
                    "The tray is visible, but the card edges are unclear. "
                    "Seat the card flat, reduce glare, and retake."
                )
            measured, protected = tray_outlines
            return measured / scale_to_source, protected / scale_to_source

    edges = cv2.Canny(cv2.GaussianBlur(image, (5, 5), 0), 35, 105)
    closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    contours, _ = cv2.findContours(closed, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    edge_distance = cv2.distanceTransform(cv2.bitwise_not(edges), cv2.DIST_L2, 3)
    outlines = []
    for contour in sorted(contours, key=cv2.contourArea, reverse=True):
        if cv2.contourArea(contour) < MIN_AREA_FRACTION * h * w:
            break
        hull = cv2.convexHull(contour)
        quad = cv2.approxPolyDP(hull, 0.025 * cv2.arcLength(hull, True), True)
        if len(quad) != 4 or cv2.contourArea(contour) < 0.80 * cv2.contourArea(quad):
            continue
        quad = _order_quad(quad.reshape(4, 2))
        if any(_same_boundary(quad, existing) for existing in outlines):
            continue
        outlines.append(quad)

    candidates = []
    for quad in outlines:
        short, long = _dimensions(quad)
        aspect_error = abs(short / long - WIDTH / HEIGHT)
        if short < MIN_SHORT_SIDE * scale or aspect_error > ASPECT_TOLERANCE:
            continue
        if (quad.min(axis=0) <= 2).any() or (quad.max(axis=0) >= (w - 3, h - 3)).any():
            continue
        has_slab_context = any(_slab_context(outer, quad) for outer in outlines)
        if slab and not has_slab_context:
            continue
        if not slab and has_slab_context:
            reject("This looks like a slab. Select PSA slab and submit the pair again.", edges)
        support = _edge_support(quad, edge_distance)
        if support >= MIN_OUTLINE_SUPPORT:
            candidates.append((quad, support - 2 * aspect_error))

    selected = _choose_outline(candidates)
    if selected is None:
        if slab:
            reject("Keep the full slab and all four card corners visible. Reduce glare and retake.", edges)
        reject("Show one full card against a plain, contrasting background. Reduce glare and retake.", edges)
    quad = selected / scale_to_source
    return quad, quad


def _slab_context(outer, card):
    outer_width, outer_height = _dimensions(outer)
    card_width, card_height = _dimensions(card)
    if not MIN_SLAB_WIDTH_FRACTION <= card_width / outer_width < 1:
        return False
    if outer_height < MIN_SLAB_LENGTH_RATIO * card_height:
        return False
    if not _contains(outer, card):
        return False
    top = outer[:2].mean(axis=0)
    bottom = outer[2:].mean(axis=0)
    axis = bottom - top
    card_axis = card[2:].mean(axis=0) - card[:2].mean(axis=0)
    if np.dot(axis, card_axis) < 0.94 * np.linalg.norm(axis) * np.linalg.norm(card_axis):
        return False
    center = card.mean(axis=0)
    position = np.dot(center - top, axis) / np.dot(axis, axis)
    end_gap = min(position, 1 - position) - card_height / (2 * outer_height)
    return abs(position - 0.5) >= MIN_SLAB_END_OFFSET and end_gap <= MAX_SLAB_END_GAP


def _manual_quad(points, width, height):
    try:
        quad = np.asarray(points, dtype=np.float32)
    except (TypeError, ValueError, OverflowError) as error:
        raise ReviewRequired("Manual corners must be four numeric x/y pairs.") from error
    if (
        quad.shape != (4, 2)
        or not np.isfinite(quad).all()
        or (quad < 0).any()
        or (quad >= (width, height)).any()
        or not cv2.isContourConvex(quad)
        or cv2.contourArea(quad, oriented=True) <= 0
    ):
        raise ReviewRequired("Manual corners must form a convex TL, TR, BR, BL outline inside the source image.")
    short, long = _dimensions(quad)
    if short < MIN_SHORT_SIDE or abs(short / long - WIDTH / HEIGHT) > ASPECT_TOLERANCE:
        raise ReviewRequired("Manual corners must outline a full portrait card at a readable size.")
    return quad


def _crop_boxes():
    dx, dy = round(WIDTH * CROP_FRACTION), round(HEIGHT * CROP_FRACTION)
    right, bottom = WIDTH - dx, HEIGHT - dy
    return {
        "top_left": (0, 0, dx, dy),
        "top_right": (right, 0, WIDTH, dy),
        "bottom_right": (right, bottom, WIDTH, HEIGHT),
        "bottom_left": (0, bottom, dx, HEIGHT),
        "top": (dx, 0, right, dy),
        "right": (right, dy, WIDTH, bottom),
        "bottom": (dx, bottom, right, HEIGHT),
        "left": (0, dy, dx, bottom),
    }


def _read_image(path):
    try:
        with Path(path).open("rb") as source:
            source_sha256 = hashlib.file_digest(source, "sha256").hexdigest()
            source.seek(0)
            with Image.open(source) as image:
                orientation = image.getexif().get(274, 1)
                raw = np.asarray(image.convert("RGB"))
                upright = raw if orientation == 1 else np.asarray(ImageOps.exif_transpose(image).convert("RGB"))
                return raw, upright, orientation, source_sha256
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise ReviewRequired("The image could not be read. Choose another image.") from error


def _raster_corners(width, height):
    return np.float32([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]])


def _stored_coordinates(quad, width, height, upright, orientation):
    # For each EXIF orientation, list the stored corners in display order.
    orders = {
        2: [1, 0, 3, 2],
        3: [2, 3, 0, 1],
        4: [3, 2, 1, 0],
        5: [0, 3, 2, 1],
        6: [3, 0, 1, 2],
        7: [2, 1, 0, 3],
        8: [1, 2, 3, 0],
    }
    if orientation not in orders:
        return quad
    h, w = upright.shape[:2]
    to_stored = cv2.getPerspectiveTransform(
        _raster_corners(w, h), _raster_corners(width, height)[orders[orientation]]
    )
    return cv2.perspectiveTransform(quad[None], to_stored)[0]


def _save_review(image, output_dir, side, transform, measured, crop):
    shift = np.eye(3)
    shift[:2, 2] = REVIEW_MARGIN
    source_to_review = shift @ transform
    review_size = (WIDTH + 2 * REVIEW_MARGIN, HEIGHT + 2 * REVIEW_MARGIN)
    preview = cv2.warpPerspective(image, source_to_review, review_size)
    image_name = f"review-{side}.png"
    overlay_name = f"review-{side}-outline.png"
    Image.fromarray(preview).save(output_dir / image_name)
    for polygon, color in ((crop, (240, 152, 42)), (measured, (60, 225, 255))):
        points = cv2.perspectiveTransform(polygon[None], source_to_review)
        cv2.polylines(preview, [np.rint(points[0]).astype(np.int32)], True, color, 1)
    Image.fromarray(preview).save(output_dir / overlay_name)
    return {
        "image_path": image_name,
        "overlay_path": overlay_name,
        "source_to_review": source_to_review.tolist(),
    }


def _process_side(path, output_dir, side, source, override, *, debug=False):
    image, upright, orientation, source_sha256 = _read_image(path)
    height, width = image.shape[:2]
    if override is None:
        polygon, crop = _detect(
            upright,
            slab=source in SLAB_SOURCES,
            debug_prefix=output_dir / f"debug-{side}" if debug else None,
        )
        measured = _stored_coordinates(polygon, width, height, upright, orientation)
        quad = _stored_coordinates(crop, width, height, upright, orientation)
    else:
        measured = quad = _manual_quad(override, width, height)
    destination = _raster_corners(WIDTH, HEIGHT)
    transform = cv2.getPerspectiveTransform(quad, destination)
    inverse = np.linalg.inv(transform)
    card = cv2.warpPerspective(image, transform, (WIDTH, HEIGHT), flags=cv2.INTER_LINEAR)
    path = f"rectified-{side}.png"
    Image.fromarray(card).save(output_dir / path)
    with (output_dir / path).open("rb") as rectified:
        rectified_sha256 = hashlib.file_digest(rectified, "sha256").hexdigest()
    crops = {}
    for name, (x1, y1, x2, y2) in _crop_boxes().items():
        crop_path = f"{side}-{name}.png"
        Image.fromarray(card[y1:y2, x1:x2]).save(output_dir / crop_path)
        crops[name] = {"path": crop_path, "box": [x1, y1, x2 - x1, y2 - y1]}
    return {
        "status": "ready",
        "boundary_method": "detected" if override is None else "manual",
        "source_size": [width, height],
        "source_polygon": quad.tolist(),
        "estimated_card_polygon": measured.tolist(),
        "card_polygon_rectified": cv2.perspectiveTransform(measured[None], transform)[0].tolist(),
        "source_to_rectified": transform.tolist(),
        "rectified_to_source": inverse.tolist(),
        "rectified_path": path,
        "review": _save_review(image, output_dir, side, transform, measured, quad),
        "source_sha256": source_sha256,
        "rectified_sha256": rectified_sha256,
        "crops": crops,
    }


def preprocess_capture(
    *,
    capture_id: str,
    image_paths: dict[str, Path],
    output_dir: Path,
    source: str = "phone_raw",
    physical_card_id: str | None = None,
    printed_identity_id: str | None = None,
    overrides: dict | None = None,
    debug: bool = False,
) -> dict:
    """Process each side and publish the paths only once both sides pass."""
    output_dir.mkdir(parents=True, exist_ok=True)
    records = {}
    errors = {}
    for side in SIDES:
        if side not in image_paths:
            errors[side] = "Supply this side of the card."
        else:
            try:
                records[side] = _process_side(
                    image_paths[side], output_dir, side, source,
                    (overrides or {}).get(side), debug=debug,
                )
            except ReviewRequired as error:
                errors[side] = str(error)
        if side in errors:
            records[side] = {"status": "review", "message": errors[side]}
        records[side]["side"] = side
    metadata = {
        "capture_id": capture_id,
        "physical_card_id": physical_card_id,
        "printed_identity_id": printed_identity_id,
        "source": source,
        "preprocessing_version": VERSION,
        "configuration": {
            "rectified_size": [WIDTH, HEIGHT],
            "crop_fraction": CROP_FRACTION,
            "review_margin": REVIEW_MARGIN,
            "detection_size": DETECTION_SIZE,
            "aspect_tolerance": ASPECT_TOLERANCE,
            "min_area_fraction": MIN_AREA_FRACTION,
            "min_short_side": MIN_SHORT_SIDE,
            "min_outline_support": MIN_OUTLINE_SUPPORT,
            "nested_score_margin": NESTED_SCORE_MARGIN,
            "min_slab_length_ratio": MIN_SLAB_LENGTH_RATIO,
            "min_slab_width_fraction": MIN_SLAB_WIDTH_FRACTION,
            "min_slab_end_offset": MIN_SLAB_END_OFFSET,
            "max_slab_end_gap": MAX_SLAB_END_GAP,
        },
        "sides": records,
    }
    (output_dir / "preprocessing.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    if errors:
        return {"side_errors": errors}
    return {"rectified_paths": {side: row["rectified_path"] for side, row in records.items()}}
