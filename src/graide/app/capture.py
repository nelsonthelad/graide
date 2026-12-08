import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO
from uuid import uuid4

from PIL import Image, ImageDraw
from werkzeug.datastructures import FileStorage

SIDES = ("front", "back")
MAX_IMAGE_BYTES = 12 * 1024**2
MAX_IMAGE_PIXELS = 25_000_000
MAX_REQUEST_BYTES = 26 * 1024**2
FORMATS = {"JPEG": ".jpg", "PNG": ".png"}


@dataclass(frozen=True)
class Photo:
    content: bytes
    extension: str


@dataclass(frozen=True)
class Capture:
    id: str
    images: dict[str, Path]
    source: str = "phone_raw"
    debug: bool = False


def read_photo(upload: FileStorage | None, *, max_pixels: int | None = None) -> Photo:
    if upload is None:
        raise ValueError("Take or choose a photo.")
    return read_photo_stream(upload.stream, max_pixels=max_pixels)


def read_photo_stream(stream: BinaryIO, *, max_pixels: int | None = None) -> Photo:
    content = stream.read(MAX_IMAGE_BYTES + 1)
    if not content:
        raise ValueError("Take or choose a photo.")
    if len(content) > MAX_IMAGE_BYTES:
        raise ValueError("Choose a photo that is 12 MiB or smaller.")

    try:
        with Image.open(BytesIO(content), formats=tuple(FORMATS)) as image:
            if image.width * image.height > (max_pixels or MAX_IMAGE_PIXELS):
                raise ValueError("Choose a photo that is 25 megapixels or smaller.")
            if getattr(image, "n_frames", 1) != 1:
                raise ValueError("Choose a still photo.")
            image.verify()
        with Image.open(BytesIO(content), formats=tuple(FORMATS)) as image:
            image.load()
            return Photo(content, FORMATS[image.format])
    except Image.DecompressionBombError:
        raise ValueError("Choose a photo that is 25 megapixels or smaller.") from None
    except (OSError, SyntaxError, EOFError):
        raise ValueError(
            "This photo could not be read. Choose a JPEG or PNG. "
            "If your phone saved HEIC, export a JPEG or use its JPEG camera setting."
        ) from None


def preset_card_photos() -> dict[str, Photo]:
    """Generate a fixed synthetic pair with a detectable card border."""
    photos = {}
    for side, border, artwork in (
        ("front", "#eac55e", "#34796d"),
        ("back", "#5488d7", "#263a70"),
    ):
        image = Image.new("RGB", (360, 440), "#202229")
        draw = ImageDraw.Draw(image)
        draw.rectangle((60, 52, 299, 387), fill=border)
        draw.rectangle((75, 67, 284, 372), fill="#f3f0df")
        draw.rectangle((87, 120, 272, 279), fill=artwork)
        draw.ellipse((134, 154, 226, 246), fill=border)
        draw.text((87, 87), f"GRAIDE TEST CARD · {side.upper()}", fill="#202229")
        draw.line((87, 313, 272, 313), fill=artwork, width=4)
        draw.line((87, 334, 243, 334), fill=artwork, width=4)
        with BytesIO() as buffer:
            image.save(buffer, "PNG")
            photos[side] = Photo(buffer.getvalue(), ".png")
    return photos


def save_capture(
    root: Path,
    photos: dict[str, Photo],
    *,
    source: str = "phone_raw",
    provenance: str = "demo_upload",
) -> Capture:
    capture_id = uuid4().hex
    capture_dir = root / capture_id
    images = {side: capture_dir / f"{side}{photos[side].extension}" for side in SIDES}
    metadata = {
        "schema_version": 1,
        "capture_id": capture_id,
        "source": provenance,
        "card_source": source,
        "received_at": datetime.now(UTC).isoformat(),
        "images": [
            {
                "side": side,
                "path": (Path(capture_id) / images[side].name).as_posix(),
                "sha256": hashlib.sha256(photos[side].content).hexdigest(),
            }
            for side in SIDES
        ],
    }
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root, prefix=".upload-") as staged:
        staged_dir = Path(staged)
        for side, path in images.items():
            (staged_dir / path.name).write_bytes(photos[side].content)
        (staged_dir / "capture.json").write_text(
            json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
        )
        staged_dir.rename(capture_dir)
    return Capture(capture_id, images, source)
