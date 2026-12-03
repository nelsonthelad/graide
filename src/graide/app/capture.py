import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from errno import EEXIST, ENOTEMPTY
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from PIL import Image
from werkzeug.datastructures import FileStorage

SIDES = ("front", "back")
MAX_IMAGE_BYTES = 12 * 1024**2
MAX_IMAGE_PIXELS = 25_000_000
MAX_REQUEST_BYTES = 26 * 1024**2
FORMATS = {"JPEG": ".jpg", "PNG": ".png"}
MAX_CARD_NAME = 60


@dataclass(frozen=True)
class Photo:
    content: bytes
    extension: str


@dataclass(frozen=True)
class Capture:
    id: str
    images: dict[str, Path]


def read_photo(upload: FileStorage | None, *, max_pixels: int | None = None) -> Photo:
    if upload is None:
        raise ValueError("Take or choose a photo.")
    content = upload.stream.read(MAX_IMAGE_BYTES + 1)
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


def card_folder_name(name: str) -> str:
    if not name:
        raise ValueError("Enter a card name.")
    if len(name) > MAX_CARD_NAME:
        raise ValueError(f"Use a card name up to {MAX_CARD_NAME} characters.")
    folder = re.sub(r"[^\w .'-]+", "-", name).strip(" .-")
    if not any(character.isalnum() for character in folder):
        raise ValueError("Use at least one letter or number in the card name.")
    return folder


def save_capture(
    root: Path, photos: dict[str, Photo], *, card_name: str | None = None
) -> Capture:
    capture_id = uuid4().hex
    folder = card_folder_name(card_name) if card_name is not None else capture_id
    filenames = {side: f"{side}{photos[side].extension}" for side in SIDES}
    metadata = {
        "schema_version": 1,
        "capture_id": capture_id,
        "source": "demo_upload",
        "received_at": datetime.now(UTC).isoformat(),
        "images": [
            {
                "side": side,
                "path": filename,
                "sha256": hashlib.sha256(photos[side].content).hexdigest(),
            }
            for side, filename in filenames.items()
        ],
    }
    if card_name is not None:
        metadata["card_name"] = card_name
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root, prefix=".upload-") as staged:
        staged_dir = Path(staged)
        for side, filename in filenames.items():
            (staged_dir / filename).write_bytes(photos[side].content)
        suffix = 1
        while True:
            target = root / (folder if suffix == 1 else f"{folder} ({suffix})")
            suffix += 1
            if target.exists() or target.is_symlink():
                continue
            for image in metadata["images"]:
                image["path"] = f"{target.name}/{filenames[image['side']]}"
            (staged_dir / "capture.json").write_text(
                json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
            )
            try:
                staged_dir.rename(target)
            except OSError as error:
                if error.errno not in {EEXIST, ENOTEMPTY}:
                    raise
            else:
                return Capture(
                    capture_id,
                    {side: target / name for side, name in filenames.items()},
                )
