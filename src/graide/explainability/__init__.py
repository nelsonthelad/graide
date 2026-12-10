"""Turn card measurements into plain-language criteria and an evidence image."""

from pathlib import Path

import cv2
import numpy as np

from ..config import CENTERING_LIMITS
from ..features import CORNER_RADIUS, SKIP, STRIP, SideMeasurement

MIN_BORDER_FIT = 6.0  # below this the border's inner edge was not clear


def _shares(measurement: SideMeasurement) -> tuple[float, float]:
    """Larger border's share of each opposite pair, in percent (50 = perfect)."""
    c = measurement.centering
    return 100 * max(c["left_right"], 1 - c["left_right"]), 100 * max(
        c["top_bottom"], 1 - c["top_bottom"]
    )


def centering_cap(sides: dict[str, SideMeasurement]) -> int:
    """Highest PSA grade the measured centering allows (6 means 6 or below)."""
    front, back = max(_shares(sides["front"])), max(_shares(sides["back"]))
    for grade, front_limit, back_limit in CENTERING_LIMITS:
        if front <= front_limit and back <= back_limit:
            return grade
    return 6


def _ratio(share: float) -> str:
    return f"{round(share)}/{100 - round(share)}"


def _clear(measurement: SideMeasurement) -> bool:
    return min(measurement.border_fit.values()) >= MIN_BORDER_FIT


def centering_lines(sides: dict[str, SideMeasurement]) -> list[str]:
    lines = []
    for side in ("front", "back"):
        m = sides[side]
        lr, tb = _shares(m)
        limit = {"front": CENTERING_LIMITS[0][1], "back": CENTERING_LIMITS[0][2]}[side]
        verdict = (
            f"within PSA's {_ratio(limit)} limit for a 10"
            if max(lr, tb) <= limit
            else f"outside PSA's {_ratio(limit)} limit for a 10"
        )
        note = (
            ""
            if _clear(m)
            else " The border edge was hard to find (full-art or glare), so treat this as rough."
        )
        lines.append(
            f"Centering, {side}: {_ratio(lr)} left-right and {_ratio(tb)} top-bottom, {verdict}.{note}"
        )
    cap = centering_cap(sides)
    if cap < 10:
        lines.append(
            f"By PSA's centering limits alone, this card could not grade above {cap}, so grades above "
            f"{cap} were given a quarter of the model's weight."
        )
    return lines


def mean_whitening(sides: dict[str, SideMeasurement], kind: str) -> float:
    return float(
        np.mean(
            [value for side in sides.values() for value in getattr(side, kind).values()]
        )
    )


def whitening_lines(sides: dict[str, SideMeasurement]) -> list[str]:
    lines = []
    for kind, label in (("edge_whitening", "Edges"), ("corner_whitening", "Corners")):
        worst_side, worst_name, worst = max(
            (
                (side, name, value)
                for side in sides
                for name, value in getattr(sides[side], kind).items()
            ),
            key=lambda item: item[2],
        )
        mean = mean_whitening(sides, kind)
        if worst < 0.02:
            lines.append(
                f"{label}: no pale spots found where the border colour should be."
            )
        else:
            lines.append(
                f"{label}: pale spots on {mean:.0%} of the checked strip on average, most on the "
                f"{worst_side} {worst_name.replace('_', ' ')} ({worst:.0%}). Glare can look like whitening, "
                "so check these spots on the card."
            )
    return lines


def explain(sides: dict[str, SideMeasurement], bundle: dict) -> list[str]:
    """Explanation for the centering forest (kept for comparison runs)."""
    lines = centering_lines(sides) + whitening_lines(sides)
    cv = bundle.get("cross_validation", {})
    lines.append(
        f"How the grade was estimated: a random forest on the four centering measurements, trained on "
        f"{bundle.get('cards', '?')} PSA-graded cards, then limited by PSA's published centering rules. "
        f"In cross-validation the forest named the exact grade {cv.get('exact_accuracy', 0):.0%} of the time "
        f"and was within one grade {cv.get('within_one_bin_accuracy', 0):.0%} of the time, so treat it as a "
        "rough guide. Edges and corners are shown as evidence but are not used in the estimate yet."
    )
    return lines


def _corner_colour(score):
    if score is None:
        return None
    return (0, 0, 255) if score < 7 else (0, 140, 255) if score < 8.5 else (0, 200, 0)


def _draw_side(image, m: SideMeasurement, corner_scores=None):
    vis = image.copy()
    h, w = vis.shape[:2]
    s, b = m.starts, m.borders
    vis[m.masks["whitening"]] = (0, 0, 255)
    cv2.rectangle(
        vis,
        (s["left"], s["top"]),
        (w - 1 - s["right"], h - 1 - s["bottom"]),
        (0, 200, 0),
        2,
    )
    inner = (
        int(s["left"] + b["left"]),
        int(s["top"] + b["top"]),
        int(w - 1 - s["right"] - b["right"]),
        int(h - 1 - s["bottom"] - b["bottom"]),
    )
    cv2.rectangle(vis, inner[:2], inner[2:], (255, 160, 0), 2)
    lr, tb = _shares(m)
    c = m.centering
    label = f"L/R {round(100 * c['left_right'])}/{100 - round(100 * c['left_right'])}  T/B {round(100 * c['top_bottom'])}/{100 - round(100 * c['top_bottom'])}"
    cv2.rectangle(vis, (0, h - 34), (w, h), (255, 255, 255), -1)
    cv2.putText(vis, label, (10, h - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)
    r = int(CORNER_RADIUS * w)
    for corner, value in m.corner_whitening.items():
        x = s["left"] + r if "left" in corner else w - 1 - s["right"] - r
        y = s["top"] + r if "top" in corner else h - 1 - s["bottom"] - r
        score = (corner_scores or {}).get(corner)
        colour = _corner_colour(score) or (
            (0, 0, 255) if value >= 0.05 else (0, 200, 0)
        )
        cv2.circle(vis, (x, y), r + SKIP + STRIP, colour, 3)
        if score is not None:
            tx = x + (r + 14 if "left" in corner else -r - 70)
            ty = y + (r + 34 if "top" in corner else -r - 20)
            cv2.rectangle(
                vis, (tx - 4, ty - 24), (tx + 62, ty + 8), (255, 255, 255), -1
            )
            cv2.putText(
                vis, f"{score:.1f}", (tx, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.8, colour, 2
            )
    return vis


def annotate(
    front: Path,
    back: Path,
    sides: dict[str, SideMeasurement],
    output: Path,
    corner_scores=None,
) -> Path:
    """Front and back side by side: card edge, borders, pale spots, corner circles.

    ``corner_scores`` maps side to corner name to a PSA-like grade for that corner.
    """
    images = []
    for side, path in (("front", front), ("back", back)):
        image = cv2.imread(str(path), cv2.IMREAD_COLOR)
        image = cv2.resize(image, (630, 880), interpolation=cv2.INTER_AREA)
        images.append(_draw_side(image, sides[side], (corner_scores or {}).get(side)))
    gap = np.full((880, 16, 3), 255, np.uint8)
    cv2.imwrite(str(output), np.hstack([images[0], gap, images[1]]))
    return Path(output)
