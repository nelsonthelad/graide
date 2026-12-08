"""Measurements a grader looks at, taken from a rectified 630 x 880 card image.

* Centering: the width of the printed border on each side. The inner edge of
  the border is the strongest colour step within the outer 12% of the card,
  scored so that the border itself (outside the step) must be uniform.
* Edge whitening: pale, washed-out pixels in a thin strip along each edge
  where the border colour should be. Each edge is compared with that card's
  own border colour, so lighting and border colour matter less.
* Corner whitening: the same test in a band just inside each rounded corner.

Values are fractions (0 to 1) or ratios, so they do not depend on image size.
The first few pixels are skipped because a crop can include a sliver of the
background.
"""

from dataclasses import dataclass, field

import cv2
import numpy as np

SKIP = 2  # pixels skipped inside the card's outer edge
MAX_BORDER = 0.075  # widest border searched for, as a fraction of card width
MIN_BORDER = 14  # pixels; printed borders are at least about 2.3% of the card's width
STRIP = 8  # width of the whitening strip inside SKIP
CORNER_RADIUS = 0.048  # of card width: 3 mm on a 63 mm card
EDGES = ("top", "right", "bottom", "left")
CORNERS = ("top_left", "top_right", "bottom_right", "bottom_left")


@dataclass
class SideMeasurement:
    borders: dict[str, float]  # border width in pixels per edge
    border_fit: dict[str, float]  # how clear each border step was (higher = clearer)
    edge_whitening: dict[str, float]  # fraction of pale pixels per edge strip
    corner_whitening: dict[str, float]  # fraction of pale pixels per corner band
    surface: (
        float  # fine texture inside the border (creases, scuffs), median abs Laplacian
    )
    masks: dict[str, np.ndarray] = field(repr=False, default_factory=dict)

    @property
    def centering(self) -> dict[str, float]:
        b = self.borders
        return {
            "left_right": b["left"] / max(1e-6, b["left"] + b["right"]),
            "top_bottom": b["top"] / max(1e-6, b["top"] + b["bottom"]),
        }


def _lab(image):
    return cv2.cvtColor(image, cv2.COLOR_BGR2LAB).astype(np.float32)


def _profile(lab, edge, depth, span=0.2):
    """Median colour along the inward normal of ``edge``, outermost first."""
    h, w = lab.shape[:2]
    if edge in ("top", "bottom"):
        a, b = int(span * w), int((1 - span) * w)
        rows = lab[:depth, a:b] if edge == "top" else lab[h - depth :, a:b][::-1]
        return np.median(rows, axis=1)
    a, b = int(span * h), int((1 - span) * h)
    cols = lab[a:b, :depth] if edge == "left" else lab[a:b, w - depth :][:, ::-1]
    return np.median(cols, axis=0)


def _outer_edge(profile, limit=20):
    """Where the card starts: the sharpest step whose outside looks like background.

    Phone crops can include up to about 16 pixels of the tray, which is grey and
    colourless (pale in the box, dark in a slab). A coloured border is never
    mistaken for background, so thin borders are not cut off.
    """
    best, best_step = 0, 18.0
    for d in range(2, limit + 2):
        outside = profile[:d]
        chroma = np.hypot(outside[:, 1] - 128, outside[:, 2] - 128).mean()
        lightness = outside[:, 0].mean()
        if chroma > 12 or 70 < lightness < 140:
            continue
        step = np.linalg.norm(profile[d] - profile[d - 2])
        if step > best_step:
            best, best_step = d, step
    return best


def _border_width(profile, start, max_border, w=5):
    """Index where the uniform border ends, and how clear that step is."""
    n = min(len(profile) - w, start + max_border)
    best, best_score = None, 0.0
    for d in range(start + MIN_BORDER, n):
        border = profile[start + SKIP : d]
        inside = profile[d + 1 : d + 1 + w].mean(axis=0)
        edge_side = profile[max(start + SKIP, d - w) : d].mean(axis=0)
        spread = np.linalg.norm(border.std(axis=0))
        score = np.linalg.norm(inside - edge_side) / (1.0 + spread / 3.0)
        if score > best_score:
            best, best_score = d, score
    if best is None:
        return float(max_border), 0.0
    return float(best - start), float(best_score)


def _pale(lab, reference):
    """Pixels clearly lighter and less coloured than the border reference."""
    lightness = lab[..., 0]
    chroma = np.hypot(lab[..., 1] - 128, lab[..., 2] - 128)
    ref_l = reference[0]
    ref_c = np.hypot(reference[1] - 128, reference[2] - 128)
    return (lightness > ref_l + max(15.0, 0.18 * (255 - ref_l))) & (
        chroma < 0.75 * ref_c + 6
    )


def measure_side(image) -> SideMeasurement:
    if image.shape[:2] != (880, 630):
        image = cv2.resize(image, (630, 880), interpolation=cv2.INTER_AREA)
    lab = _lab(cv2.GaussianBlur(image, (3, 3), 0))
    h, w = lab.shape[:2]
    borders, fit, starts = {}, {}, {}
    max_border = int(MAX_BORDER * w)
    for edge in EDGES:
        profile = _profile(lab, edge, max_border + 40)
        starts[edge] = _outer_edge(profile)
        borders[edge], fit[edge] = _border_width(profile, starts[edge], max_border)

    # Border colour reference: the middle of each border, along the middle of each edge.
    references = {}
    for edge in EDGES:
        a = starts[edge] + SKIP + STRIP
        inner = int(max(a + 2, starts[edge] + min(borders[edge] - 3, 40)))
        p = _profile(lab, edge, inner, span=0.1)
        references[edge] = np.median(p[a:inner], axis=0)

    edge_whitening, masks = {}, {}
    full = np.zeros((h, w), bool)
    r = int(CORNER_RADIUS * w)
    for edge in EDGES:
        pale = _pale(lab, references[edge])
        strip = np.zeros((h, w), bool)
        a = starts[edge] + SKIP
        if edge == "top":
            strip[a : a + STRIP, r : w - r] = True
        elif edge == "bottom":
            strip[h - a - STRIP : h - a, r : w - r] = True
        elif edge == "left":
            strip[r : h - r, a : a + STRIP] = True
        else:
            strip[r : h - r, w - a - STRIP : w - a] = True
        hit = pale & strip
        edge_whitening[edge] = float(hit.sum() / strip.sum())
        full |= hit

    corner_whitening = {}
    yy, xx = np.mgrid[0:h, 0:w]
    st = starts
    centres = {
        "top_left": (st["left"] + r, st["top"] + r, ("top", "left")),
        "top_right": (w - 1 - st["right"] - r, st["top"] + r, ("top", "right")),
        "bottom_right": (
            w - 1 - st["right"] - r,
            h - 1 - st["bottom"] - r,
            ("bottom", "right"),
        ),
        "bottom_left": (st["left"] + r, h - 1 - st["bottom"] - r, ("bottom", "left")),
    }
    for corner, (cx, cy, (e1, e2)) in centres.items():
        reference = (references[e1] + references[e2]) / 2
        dist = np.hypot(xx - cx, yy - cy)
        quadrant = ((xx <= cx) if "left" in corner else (xx >= cx)) & (
            (yy <= cy) if "top" in corner else (yy >= cy)
        )
        band = quadrant & (dist <= r - SKIP) & (dist > r - SKIP - STRIP)
        hit = _pale(lab, reference) & band
        corner_whitening[corner] = float(hit.sum() / max(1, band.sum()))
        full |= hit
    masks["whitening"] = full
    # Surface: fine texture in the plain border band, away from the edge strip.
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
    texture = np.abs(cv2.Laplacian(cv2.GaussianBlur(gray, (3, 3), 0), cv2.CV_32F))
    band = np.zeros((h, w), bool)
    for edge in EDGES:
        a = starts[edge] + SKIP + STRIP + 2
        b = starts[edge] + int(max(a - starts[edge] + 2, borders[edge] - 3))
        if edge == "top":
            band[a:b, 2 * r : w - 2 * r] = True
        elif edge == "bottom":
            band[h - b : h - a, 2 * r : w - 2 * r] = True
        elif edge == "left":
            band[2 * r : h - 2 * r, a:b] = True
        else:
            band[2 * r : h - 2 * r, w - b : w - a] = True
    surface = float(np.median(texture[band])) if band.any() else 0.0
    measurement = SideMeasurement(
        borders, fit, edge_whitening, corner_whitening, surface, masks
    )
    measurement.starts = starts
    return measurement


def measure_card(front, back) -> dict[str, SideMeasurement]:
    """Measure both sides; ``front`` and ``back`` are BGR images or paths."""
    out = {}
    for side, image in (("front", front), ("back", back)):
        if not isinstance(image, np.ndarray):
            image = cv2.imread(str(image), cv2.IMREAD_COLOR)
            if image is None:
                raise ValueError(f"Could not read the {side} image")
        out[side] = measure_side(image)
    return out


FEATURE_NAMES = (
    "front_lr_off",
    "front_tb_off",
    "back_lr_off",
    "back_tb_off",
    "front_edge_white_mean",
    "front_edge_white_max",
    "back_edge_white_mean",
    "back_edge_white_max",
    "front_corner_white_mean",
    "front_corner_white_max",
    "back_corner_white_mean",
    "back_corner_white_max",
    "front_surface",
    "back_surface",
)


def feature_vector(sides: dict[str, SideMeasurement]) -> np.ndarray:
    """Fixed-order numbers for the model. Centering is distance from 50/50."""
    values = []
    for side in ("front", "back"):
        c = sides[side].centering
        values += [abs(c["left_right"] - 0.5), abs(c["top_bottom"] - 0.5)]
    for kind in ("edge_whitening", "corner_whitening"):
        for side in ("front", "back"):
            v = list(getattr(sides[side], kind).values())
            values += [float(np.mean(v)), float(np.max(v))]
    values += [sides["front"].surface, sides["back"].surface]
    return np.float32(values)
