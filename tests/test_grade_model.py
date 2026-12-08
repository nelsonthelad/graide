import numpy as np

from graide.features import measure_side
from graide.features.corners import CORNER, normalise_corner, patches
from graide.features.model import score_to_probabilities


def _card():
    image = np.full((880, 630, 3), (40, 200, 240), np.uint8)
    image[28:-28, 28:-28] = (120, 80, 60)
    image[:6, 600:] = (0, 0, 255)  # mark the top-right corner
    return image


def test_corners_are_rotated_to_the_top_left():
    image = _card()
    corners, edges = patches(image, measure_side(image).starts)
    assert len(corners) == 4 and len(edges) == 12
    assert all(c.shape[:2] == (CORNER, CORNER) for c in corners)
    # The red mark on the top edge near the top-right corner ends up on the left edge after rotation.
    assert (corners[1][:, :6, 2] == 255).any()


def test_outside_the_rounded_corner_is_blacked_out():
    crop = np.tile(
        np.linspace(100, 250, CORNER, dtype=np.uint8)[None, :, None], (CORNER, 1, 3)
    )
    out = normalise_corner(crop)
    assert out[0, 0].max() == 0 and out[CORNER // 2, CORNER // 2].max() > 0


def test_score_becomes_ordered_probabilities():
    p = score_to_probabilities(3.0, 1.0)
    assert np.isclose(p.sum(), 1.0)
    assert p.argmax() == 3 and p[2] > p[0] and p[4] > p[0]
