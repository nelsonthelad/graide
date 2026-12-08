import cv2
import numpy as np

from graide.explainability import centering_cap, explain
from graide.features import FEATURE_NAMES, feature_vector, measure_card, measure_side


def _card(left=28, right=28, top=28, bottom=28, border=(40, 200, 240), pale_edge=False):
    """A 630 x 880 card: uniform border around a darker picture area."""
    image = np.full((880, 630, 3), border, np.uint8)
    cv2.rectangle(image, (left, top), (629 - right, 879 - bottom), (120, 80, 60), -1)
    if pale_edge:
        image[300:600, 2:10] = 250
    return image


def test_centred_card_measures_near_fifty_fifty():
    m = measure_side(_card())
    assert abs(m.centering["left_right"] - 0.5) < 0.03
    assert abs(m.centering["top_bottom"] - 0.5) < 0.03
    assert max(m.edge_whitening.values()) < 0.02


def test_off_centre_card_and_pale_edge_are_measured():
    m = measure_side(_card(left=18, right=38, pale_edge=True))
    assert m.centering["left_right"] < 0.4
    assert m.edge_whitening["left"] > 0.3
    assert m.edge_whitening["right"] < 0.02


def test_centering_cap_and_explanations():
    good = measure_card(_card(), _card(border=(120, 60, 20)))
    bad = measure_card(_card(left=16, right=44), _card(border=(120, 60, 20)))
    assert centering_cap(good) == 10
    assert centering_cap(bad) < 10
    lines = explain(
        bad,
        {
            "cards": 82,
            "cross_validation": {"exact_accuracy": 0.3, "within_one_bin_accuracy": 0.6},
        },
    )
    assert any("could not grade above" in line for line in lines)
    assert len(feature_vector(good)) == len(FEATURE_NAMES)
