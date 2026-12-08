import cv2
import numpy as np

from graide.preprocessing.psa_scan import ASPECT, find_card_in_psa_scan

W, H = 1430, 2400


def _slab_scan(seed=0):
    """A slab-cropped scan: textured grey plastic, a label, and a card in its recess.

    Bright wall stripes run beside the card's left and right edges, and a dark
    band sits above and below it, as in real PSA scans.
    """
    rng = np.random.default_rng(seed)
    image = np.clip(rng.normal(120, 12, (H, W, 3)), 0, 255).astype(np.uint8)
    cv2.rectangle(image, (40, 40), (W - 40, 420), (245, 245, 245), -1)  # label
    left, right, bottom = int(0.105 * W), int(0.895 * W), int(0.92 * H)
    top = int(round(bottom - (right - left) / ASPECT))
    for offset, value in ((6, 230), (10, 60), (14, 240), (18, 90)):  # wall stripes
        image[top:bottom, left - offset - 2 : left - offset] = value
        image[top:bottom, right + offset : right + offset + 2] = value
    image[top - 14 : top, left:right] = 15  # dark bands
    image[bottom : bottom + 14, left:right] = 15
    card = np.full(
        (bottom - top, right - left, 3), (40, 200, 240), np.uint8
    )  # yellow border
    cv2.rectangle(
        card, (50, 50), (right - left - 50, bottom - top - 50), (120, 80, 60), -1
    )
    image[top:bottom, left:right] = card
    return image, np.float32(
        [[left, top], [right, top], [right, bottom], [left, bottom]]
    )


def test_finds_the_card_inside_the_recess():
    image, expected = _slab_scan()
    quad = find_card_in_psa_scan(image)
    assert np.abs(quad - expected).max() <= 4


def test_returns_four_ordered_corners():
    image, _ = _slab_scan(seed=1)
    quad = find_card_in_psa_scan(image)
    assert quad.shape == (4, 2)
    assert quad[0, 0] < quad[1, 0] and quad[0, 1] < quad[3, 1]
