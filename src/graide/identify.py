"""Read a card's name and collector number from its rectified front.

On a flattened, upright card the name always sits in the top strip and the
collector number ("020/191") in the bottom strip: bottom left on modern cards,
and at the end of the copyright line, bottom right, on older ones. Each strip
is read with RapidOCR, an OCR engine whose models ship inside its pip package.

The guess fills in the price box in the demo; the user can correct it. OCR is
optional, so it is not in pyproject.toml yet; install it with

    pip install rapidocr onnxruntime

Without it, ``identify`` returns ``None`` and the price box starts empty.

    python -m graide.identify data/interim/<run>/<capture>/rectified-front.png
"""

import re
import sys
from pathlib import Path

import cv2
import numpy as np

TOP = (0.0, 0.11)  # name strip, as fractions of the card's height
BOTTOM = (0.895, 1.0)  # number strip
SCALE = 1.6  # enlarge the 630 px wide strips so small print is legible
NUMBER = re.compile(r"(?<!\d)(\d{1,3})\s*/\s*(\d{2,3})(?!\d)")
# Modern numbers are three digits each; OCR sometimes reads the slash as 1 or l.
NUMBER_LOOSE = re.compile(r"(?<!\d)(\d{3})[1lI|](\d{3})(?!\d)")
NOT_NAME = re.compile(
    r"^(basi[cg]|stage\s*\w*|hp|\d.*|evolves.*|put .*|from .*|v|vmax|vstar|v-union|ex|gx|lv\..*|level.*|trainer|"
    r"item|supporter|stadium|energy|pok[eé]mon tool|tera|ability|mega evolution)$",
    re.I,
)
_engine = None


def _ocr():
    global _engine
    if _engine is None:
        from rapidocr import RapidOCR

        _engine = RapidOCR(params={"Global.log_level": "error"})
    return _engine


def _read(image, band):
    h = image.shape[0]
    strip = image[int(band[0] * h) : int(band[1] * h)]
    strip = cv2.resize(strip, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_CUBIC)
    out = _ocr()(strip)
    if out is None or out.txts is None:
        return []
    items = []
    for box, text, score in zip(out.boxes, out.txts, out.scores, strict=True):
        box = np.asarray(box, dtype=float)
        items.append(
            {
                "text": str(text).strip(),
                "score": float(score),
                "x": float(box[:, 0].min()),
                "height": float(np.ptp(box[:, 1])),
            }
        )
    return items


def card_number(texts) -> tuple[str, str] | None:
    """The collector number, e.g. ("20", "191") from "020/191"."""
    for pattern in (NUMBER, NUMBER_LOOSE):
        for text in texts:
            matches = pattern.findall(text.replace(" ", ""))
            if matches:
                number, total = matches[-1]
                return str(int(number)), total
    return None


def card_name(items) -> str | None:
    """The largest words in the top strip that are not labels such as BASIC or HP."""
    words = [
        item
        for item in items
        if item["score"] >= 0.5
        and len(re.sub(r"[^A-Za-z]", "", item["text"])) >= 3
        and not NOT_NAME.match(item["text"])
    ]
    if not words:
        return None
    tallest = max(item["height"] for item in words)
    line = sorted(
        (item for item in words if item["height"] >= 0.6 * tallest),
        key=lambda item: item["x"],
    )
    name = " ".join(item["text"] for item in line)
    name = re.sub(r"\bbasic\s+pok\S*mon\b", "", name, flags=re.I)
    name = re.sub(r"[^A-Za-z0-9'’.\- ]", "", name)
    name = " ".join(name.split())
    return name or None


def identify(front) -> dict | None:
    """Guess the card from its rectified front: name, number and a search query."""
    try:
        image = (
            front
            if isinstance(front, np.ndarray)
            else cv2.imread(str(front), cv2.IMREAD_COLOR)
        )
        if image is None:
            return None
        if image.shape[:2] != (880, 630):
            image = cv2.resize(image, (630, 880), interpolation=cv2.INTER_AREA)
        name = card_name(_read(image, TOP))
        number = card_number([item["text"] for item in _read(image, BOTTOM)])
    except ImportError:
        return None
    if not name and not number:
        return None
    parts = [name or ""]
    if number:
        parts.append(f"{number[0]}/{number[1]}")
    return {
        "name": name,
        "number": number[0] if number else None,
        "set_total": number[1] if number else None,
        "query": " ".join(p for p in parts if p),
    }


def main(argv=None) -> int:
    paths = argv if argv is not None else sys.argv[1:]
    if not paths:
        print("usage: python -m graide.identify <rectified-front.png> [...]")
        return 2
    for path in paths:
        guess = identify(Path(path))
        print(f"{path}: {guess['query'] if guess else 'not recognised'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
