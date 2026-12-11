"""Corner and edge crops, described by a pretrained ImageNet ResNet-18.

Grading defects (soft or whitened corners, nicks along an edge) are a few
pixels wide, so a whole-card model at 160 x 224 cannot see them. Here each
corner and three spots along each edge are cropped from the rectified card
and rotated so the card's outer edge always sits at the top (and the corner
at the top left). A pretrained network, used as a fixed feature extractor,
turns each crop into 512 numbers. Nothing in the network is retrained, which
suits our small number of graded cards.

Crops are converted to grayscale and contrast-stretched, and the area outside
the card's rounded corner is blacked out. PSA scans show a dark slab there
while tray photos show white plastic, and colour mostly reveals a card's era
rather than its condition; both would otherwise mislead the model.

PyTorch is imported only when crops are embedded.
"""

import cv2
import numpy as np

from . import CORNER_RADIUS, measure_side

CORNER = 100  # pixels of the 630 x 880 rectified card (about 16% of its width)
EDGE = 80
CORNER_NAMES = ("top_left", "top_right", "bottom_right", "bottom_left")
_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_STD = np.array([0.229, 0.224, 0.225], np.float32)
_network = None
_R = int(CORNER_RADIUS * 630)
_yy, _xx = np.mgrid[0:CORNER, 0:CORNER]
_OUTSIDE = (_xx < _R) & (_yy < _R) & (np.hypot(_xx - _R, _yy - _R) > _R - 1)


def normalise_corner(crop):
    """Grayscale, stretch contrast using the card's own pixels, black out beyond the corner."""
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).astype(np.float32)
    inside = gray[~_OUTSIDE]
    lo, hi = np.percentile(inside, 1), np.percentile(inside, 99)
    gray = np.clip((gray - lo) / (hi - lo + 1e-6) * 255, 0, 255)
    gray[_OUTSIDE] = 0
    return cv2.cvtColor(gray.astype(np.uint8), cv2.COLOR_GRAY2BGR)


def patches(image, starts):
    """Four corner crops and twelve edge crops, rotated to a common orientation."""
    h, w = image.shape[:2]
    x0, y0 = starts["left"], starts["top"]
    x1, y1 = w - starts["right"], h - starts["bottom"]
    corners = [
        image[y0 : y0 + CORNER, x0 : x0 + CORNER],
        np.rot90(image[y0 : y0 + CORNER, x1 - CORNER : x1], 1),
        np.rot90(image[y1 - CORNER : y1, x1 - CORNER : x1], 2),
        np.rot90(image[y1 - CORNER : y1, x0 : x0 + CORNER], 3),
    ]
    edges = []
    half = EDGE // 2
    for f in (0.3, 0.5, 0.7):
        cx, cy = int(x0 + f * (x1 - x0)), int(y0 + f * (y1 - y0))
        edges += [
            image[y0 : y0 + EDGE, cx - half : cx + half],
            np.rot90(image[cy - half : cy + half, x1 - EDGE : x1], 1),
            np.rot90(image[y1 - EDGE : y1, cx - half : cx + half], 2),
            np.rot90(image[cy - half : cy + half, x0 : x0 + EDGE], 3),
        ]
    return [np.ascontiguousarray(p) for p in corners], [
        np.ascontiguousarray(p) for p in edges
    ]


class CornerModelError(RuntimeError):
    """The feature extractor could not be initialized."""


def _net():
    global _network
    if _network is None:
        try:
            import torch
            from torchvision.models import ResNet18_Weights, resnet18

            model = resnet18(weights=ResNet18_Weights.IMAGENET1K_V1)
        except ImportError as exc:
            raise CornerModelError("Run ./graide build to install Torch and TorchVision.") from exc
        except (OSError, RuntimeError, ValueError) as exc:
            raise CornerModelError(
                "Could not initialize ResNet-18. Check your internet connection and "
                "Torch cache permissions, then retry grading."
            ) from exc
        model.fc = torch.nn.Identity()
        model.eval()
        _network = model
    return _network


def embed(crops):
    model = _net()
    import torch

    batch = np.stack(
        [
            cv2.resize(
                cv2.cvtColor(c, cv2.COLOR_BGR2RGB),
                (224, 224),
                interpolation=cv2.INTER_CUBIC,
            ).astype(np.float32)
            / 255
            for c in crops
        ]
    )
    tensor = torch.from_numpy((batch - _MEAN) / _STD).permute(0, 3, 1, 2)
    with torch.no_grad():
        return model(tensor).numpy()


def side_crops(image):
    """Corner and edge crops of one rectified side, and its measurements."""
    if image.shape[:2] != (880, 630):
        image = cv2.resize(image, (630, 880), interpolation=cv2.INTER_AREA)
    measurement = measure_side(image)
    corners, edges = patches(image, measurement.starts)
    return measurement, corners, edges


def card_embedding(front, back):
    """Per side: measurements and the 4 x 512 corner features."""
    out = {}
    for side, path in (("front", front), ("back", back)):
        image = (
            path
            if isinstance(path, np.ndarray)
            else cv2.imread(str(path), cv2.IMREAD_COLOR)
        )
        if image is None:
            raise ValueError(f"Could not read the {side} image")
        measurement, corners, _ = side_crops(image)
        out[side] = {
            "measurement": measurement,
            "corners": embed([normalise_corner(c) for c in corners]),
        }
    return out


def corner_vector(embedding) -> np.ndarray:
    """Mean and worst-case (max) corner features for each side, in a fixed order."""
    parts = []
    for side in ("front", "back"):
        c = embedding[side]["corners"]
        parts += [c.mean(0), c.max(0)]
    return np.concatenate(parts)
