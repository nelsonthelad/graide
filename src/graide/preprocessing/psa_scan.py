"""Find the card in an official PSA scan, an image cropped tightly to the slab.

The general detector often locks onto the label, the slab's outer edge or the
walls of the recess that holds the card. In a slab-cropped scan the recess sits
in nearly the same place every time (its left edge at 10.2% of the width, with
a spread of about 0.6%), so each side of the card is searched for only in a
narrow window around that spot.

Within the window, the card's edge is a step from whatever is outside (the
recess wall's bright stripes, or the dark band above and below the card) into
the card's own border. Each candidate position is scored by:

* the colour step across it (CIELAB, averaged over a few pixels each side);
* whether the next stretch inside looks like more of the same card;
* how smooth that inside is, since the wall is a set of bright stripes; and
* on the top and bottom, whether the outside reaches the dark band.

The left, right and bottom edges are found first, the top is searched near
where the card's 63:88 shape puts it, and each side is then refit as a line
through 16 short segments to absorb a slight tilt in the slab.

The scans are not always scaled exactly evenly, so the card's measured shape
varies by a few percent and is not used as a check. Results still need a
visual review; ``scripts/psa_scan_overrides.py`` writes a review sheet and
applies recorded hand corrections.
"""

import cv2
import numpy as np

ASPECT = 630 / 880
# Recess edges as fractions of the scan's width (left, right) and height (bottom),
# measured on 52 clean card backs.
PRIOR = {"left": 0.1015, "right": 0.8985, "bottom": 0.9246}
SEARCH_OUT, SEARCH_IN = 0.02, 0.03  # window around the prior, fraction of width
TOP_WINDOW = 0.012  # top search either side of the shape prediction, fraction of width


def _lab(image):
    return cv2.cvtColor(image, cv2.COLOR_BGR2LAB).astype(np.float32)


def _strip_profile(lab, side, lo, hi, span):
    """Median colour along the inward normal of ``side``, ordered outside to inside.

    ``lo`` and ``hi`` bound the normal axis in pixels; ``span`` is the stretch
    along the edge to take the median over.
    """
    a, b = span
    if side == "left":
        return np.median(lab[a:b, lo:hi], axis=0)
    if side == "right":
        return np.median(lab[a:b, lo:hi], axis=0)[::-1]
    if side == "top":
        return np.median(lab[lo:hi, a:b], axis=1)
    return np.median(lab[lo:hi, a:b], axis=1)[::-1]


def _step_scores(profile, w, dark_outside=False):
    """Score every index of an outside-to-inside profile as the card's edge."""
    n = len(profile)
    sums = np.cumsum(np.vstack([np.zeros((1, 3)), profile]), axis=0)

    def mean(i, j):
        return (sums[j] - sums[i]) / max(1, j - i)

    scores = np.zeros(n)
    for d in range(w, n - 2 * w):
        outside = mean(d - w, d - 1)
        near = mean(d + 1, d + w)
        far = mean(d + w, d + 2 * w)
        score = np.linalg.norm(near - outside)
        score *= np.exp(-np.linalg.norm(near - far) / 12.0)
        inside_lightness = profile[d + 1 : d + 2 * w, 0]
        if len(inside_lightness) > 2:
            score /= 1.0 + np.abs(np.diff(inside_lightness)).mean() / 4.0
        if dark_outside:
            darkest = profile[max(0, d - w) : d, 0].min()
            score *= np.clip((near[0] - darkest + 5) / 25.0, 0.1, 2.0)
        scores[d] = score
    return scores


def _best_edge(lab, side, lo, hi, span, w):
    """Image coordinate of the best-scoring edge between ``lo`` and ``hi``."""
    profile = _strip_profile(lab, side, lo, hi, span)
    d = int(np.argmax(_step_scores(profile, w, side in ("top", "bottom"))))
    return lo + d if side in ("left", "top") else hi - 1 - d


def _window(side, center, width, w, size, inward, outward):
    if side in ("left", "top"):
        lo, hi = int(center - outward * width) - w, int(center + inward * width) + 2 * w
    else:
        lo, hi = int(center - inward * width) - 2 * w, int(center + outward * width) + w
    return max(0, lo), min(size, hi)


def find_card_in_psa_scan(image):
    """Return the card's corners (TL, TR, BR, BL) in a slab-cropped PSA scan."""
    height, width = image.shape[:2]
    lab = _lab(cv2.GaussianBlur(image, (3, 3), 0))
    w = max(4, int(0.006 * width))
    rows = (int(0.45 * height), int(0.85 * height))

    def search(side, center, span, size, inward=SEARCH_IN, outward=SEARCH_OUT):
        lo, hi = _window(side, center, width, w, size, inward, outward)
        return _best_edge(lab, side, lo, hi, span, w)

    left = search("left", PRIOR["left"] * width, rows, width)
    right = search("right", PRIOR["right"] * width, rows, width)
    cols = (int(left + 0.25 * (right - left)), int(right - 0.25 * (right - left)))
    bottom = search("bottom", PRIOR["bottom"] * height, cols, height)
    predicted_top = bottom - (right - left) / ASPECT
    top = search("top", predicted_top, cols, height, TOP_WINDOW, TOP_WINDOW)
    rough = np.float32([[left, top], [right, top], [right, bottom], [left, bottom]])

    lines = {}
    band = int(0.006 * width) + w
    for side, position, (a0, a1) in (
        ("left", left, (top, bottom)),
        ("right", right, (top, bottom)),
        ("top", top, (left, right)),
        ("bottom", bottom, (left, right)),
    ):
        a0, a1 = a0 + 0.1 * (a1 - a0), a1 - 0.1 * (a1 - a0)
        step = (a1 - a0) / 16
        points = []
        for k in range(16):
            sa, sb = int(a0 + k * step), int(a0 + (k + 1) * step)
            if side in ("left", "top"):
                lo, hi = int(position - band) - w, int(position + band) + 2 * w
            else:
                lo, hi = int(position - band) - 2 * w, int(position + band) + w
            points.append(((sa + sb) / 2, _best_edge(lab, side, lo, hi, (sa, sb), w)))
        points = np.float32(points)
        median = np.median(points[:, 1])
        points = points[np.abs(points[:, 1] - median) <= max(2.0, 0.002 * width)]
        if len(points) < 6:
            return rough
        lines[side] = np.polyfit(points[:, 0], points[:, 1], 1)

    def corner(vertical, horizontal):
        x = left if vertical == "left" else right
        y = top if horizontal == "top" else bottom
        for _ in range(5):
            x = np.polyval(lines[vertical], y)
            y = np.polyval(lines[horizontal], x)
        return [x, y]

    quad = np.float32(
        [
            corner("left", "top"),
            corner("right", "top"),
            corner("right", "bottom"),
            corner("left", "bottom"),
        ]
    )
    if np.abs(quad - rough).max() > 0.01 * width:
        return rough
    return quad
