"""Read-only validation for the v1 card manifest and annotations."""

import argparse
import hashlib
import io
import json
import re
import sys
from dataclasses import dataclass
from datetime import date
from math import isfinite
from pathlib import Path, PurePosixPath

from PIL import Image

from ..config import grade_to_class

SCHEMA_VERSION = 1
SIDES = {"front", "back"}
SOURCES = {"psa_scan", "ebay", "box_raw", "phone_raw", "phone_slab"}
EDGES = ("left", "right", "top", "bottom")
CORNERS = {"top_left", "top_right", "bottom_left", "bottom_right"}
SEVERITIES = {"none", "mild", "moderate", "severe", "unassessable"}
CRITERIA = ("centering", "edges", "corners", "surface")
IDENTITY_FIELDS = ("set_code", "card_number", "language", "variant_code")
MANIFEST_IDS = {
    "printed_identity": "printed_identity_id",
    "physical_card": "physical_card_id",
    "capture": "capture_id",
}


@dataclass(frozen=True)
class ValidationResult:
    errors: tuple[str, ...]
    usable_capture_ids: tuple[str, ...]
    quarantined_capture_ids: tuple[str, ...]


@dataclass(frozen=True)
class ValidatedManifest:
    sha256: str
    printed_identities: dict[str, dict]
    physical_cards: dict[str, dict]
    captures: dict[str, dict]


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key {key!r}")
        obj[key] = value
    return obj


def _reject_constant(value):
    raise ValueError(f"invalid JSON constant {value}")


def _records(path, errors, *, contents=None):
    try:
        stream = path.open(encoding="utf-8") if contents is None else io.StringIO(contents, newline=None)
        with stream as f:
            for number, line in enumerate(f, 1):
                if not line.strip():
                    continue
                location = f"{path}:{number}"
                try:
                    row = json.loads(
                        line, object_pairs_hook=_unique_object, parse_constant=_reject_constant
                    )
                    if not isinstance(row, dict):
                        raise ValueError("expected a JSON object")
                    kind = row.get("record_type")
                    id_field = MANIFEST_IDS.get(kind) if isinstance(kind, str) else "annotation_id"
                    record_id = row.get(id_field)
                    if isinstance(record_id, str):
                        location = f"{location} [{record_id!r}]"
                    version = row.get("schema_version")
                    if type(version) is not int or version != SCHEMA_VERSION:
                        raise ValueError(f"schema_version must be {SCHEMA_VERSION}")
                except (ValueError, RecursionError) as exc:
                    errors.append(f"{location}: {exc}")
                    continue
                yield location, row
    except (OSError, UnicodeError) as exc:
        errors.append(f"{path}: {exc}")


def _fields(obj, required, optional=()):
    if not isinstance(obj, dict):
        raise ValueError("expected an object")
    missing = set(required) - obj.keys()
    unknown = obj.keys() - set(required) - set(optional)
    if missing:
        raise ValueError(f"missing fields: {', '.join(sorted(missing))}")
    if unknown:
        raise ValueError(f"unknown fields: {', '.join(sorted(unknown))}")


def _text(obj, field):
    value = obj[field]
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValueError(f"{field} must be nonempty text without surrounding whitespace")
    return value


def _pattern(obj, field, pattern, description):
    value = _text(obj, field)
    if not re.fullmatch(pattern, value):
        raise ValueError(f"{field} must be {description}")
    return value


def _code(obj, field):
    return _pattern(obj, field, r"[a-z0-9][a-z0-9_-]*", "a lowercase ASCII code")


def _choice(obj, field, choices):
    value = _text(obj, field)
    if value not in choices:
        raise ValueError(f"{field} must be one of {', '.join(sorted(choices))}")
    return value


def _number(value):
    return type(value) is int or (type(value) is float and isfinite(value))


def _grade(obj, field):
    value = obj[field]
    if not (_number(value) and 1 <= value <= 10 and value * 2 % 1 == 0):
        raise ValueError(f"{field} must be a number from 1 to 10 in half-point increments")
    return value


def validate_printed_identity(row):
    """Validate the fields of one v1 printed identity record."""
    _fields(
        row,
        ("schema_version", "record_type", "printed_identity_id", "artwork_group_id", *IDENTITY_FIELDS),
    )
    _code(row, "printed_identity_id")
    _code(row, "set_code")
    _pattern(row, "card_number", r"[a-z0-9][a-z0-9_/-]*", "a canonical lowercase card number")
    _pattern(row, "language", r"[a-z]{2,3}", "a lowercase language code of two or three letters")
    _code(row, "variant_code")
    _code(row, "artwork_group_id")


def _physical_card(row):
    _fields(
        row,
        ("schema_version", "record_type", "physical_card_id", "printed_identity_id"),
        ("psa_certificate", "psa_grade", "psa_class"),
    )
    _code(row, "printed_identity_id")
    if "psa_certificate" in row:
        _pattern(row, "psa_certificate", r"[0-9]+", "a string of digits")
    if "psa_grade" in row:
        grade = _grade(row, "psa_grade")
        if "psa_certificate" not in row:
            raise ValueError("psa_grade requires psa_certificate")
        expected_class = grade_to_class(grade)
        if row.get("psa_class") != expected_class:
            raise ValueError(f"psa_class must be {expected_class!r} for PSA grade {grade}")
    elif "psa_class" in row:
        raise ValueError("psa_class requires psa_grade")


def _capture(row):
    _fields(
        row,
        ("schema_version", "record_type", "capture_id", "physical_card_id", "source", "provenance",
         "date", "date_kind", "status", "images"),
        ("quarantine_reason",),
    )
    _code(row, "physical_card_id")
    _choice(row, "source", SOURCES)
    _text(row, "provenance")
    _choice(row, "date_kind", {"captured", "retrieved"})
    value = _text(row, "date")
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("date must use YYYY-MM-DD")
    date.fromisoformat(value)

    status = _choice(row, "status", {"complete", "quarantined"})
    images = row["images"]
    _fields(images, (), SIDES)
    if status == "quarantined":
        if "quarantine_reason" not in row:
            raise ValueError("quarantined capture requires quarantine_reason")
        _text(row, "quarantine_reason")
    else:
        missing = SIDES - images.keys()
        if missing:
            raise ValueError(f"missing pair members: {', '.join(sorted(missing))}; quarantine capture")
        if "quarantine_reason" in row:
            raise ValueError("quarantine_reason requires quarantined status")


def _image_path(image, data_root):
    _fields(image, ("path", "sha256"))
    value = _text(image, "path")
    relative = PurePosixPath(value)
    if (
        relative.is_absolute() or not relative.parts
        or any(part in {".", "..", ""} for part in value.split("/"))
        or any(char in value for char in ("\\", ":", "\0"))
    ):
        raise ValueError("image path must be a data-root-relative POSIX path")
    _pattern(image, "sha256", r"[0-9a-f]{64}", "a lowercase SHA-256 hex digest")
    path = (data_root / relative).resolve()
    if not path.is_relative_to(data_root):
        raise ValueError(f"image path escapes data root: {value}")
    return path


def _image_size(path, checksum):
    if not path.is_file():
        raise ValueError(f"image file does not exist: {path}")
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != checksum:
            raise ValueError(f"SHA-256 checksum mismatch: {path}")
        f.seek(0)
        with Image.open(f) as image:
            size = image.size
            image.verify()
    return size


def _read_manifest(path, errors, *, contents=None):
    validators = {
        "printed_identity": validate_printed_identity,
        "physical_card": _physical_card,
        "capture": _capture,
    }
    records = {kind: {} for kind in validators}
    for location, row in _records(path, errors, contents=contents):
        try:
            if "record_type" not in row:
                raise ValueError("missing fields: record_type")
            kind = _choice(row, "record_type", validators)
            validators[kind](row)
            identifier = _code(row, MANIFEST_IDS[kind])
            if identifier in records[kind]:
                raise ValueError(f"duplicate {kind} ID {identifier!r}")
            records[kind][identifier] = (location, row)
        except ValueError as exc:
            errors.append(f"{location}: {exc}")
    return records


def _validate_identities_and_cards(identities, cards, errors):
    printings = {}
    for identifier, (location, row) in identities.items():
        key = tuple(row[field] for field in IDENTITY_FIELDS)
        if key in printings:
            errors.append(f"{location}: duplicate printed identity tuple also used by {printings[key]!r}")
        else:
            printings[key] = identifier

    certificates = {}
    certificate_grades = {}
    for identifier, (location, row) in cards.items():
        identity = row["printed_identity_id"]
        if identity not in identities:
            errors.append(f"{location}: unknown printed_identity_id {identity!r}")
        certificate = row.get("psa_certificate")
        if certificate is None:
            continue
        if certificate in certificates:
            existing_id = certificates[certificate]
            errors.append(f"{location}: PSA certificate {certificate!r} already belongs to {existing_id!r}")
        else:
            certificates[certificate] = identifier
        if "psa_grade" in row:
            grade = row["psa_grade"]
            if certificate_grades.setdefault(certificate, grade) != grade:
                errors.append(f"{location}: conflicting PSA grades for certificate {certificate!r}")


def _validate_images(captures, cards, data_root, errors):
    sizes = {}
    for identifier, (location, row) in captures.items():
        card = row["physical_card_id"]
        if card not in cards:
            errors.append(f"{location}: unknown physical_card_id {card!r}")
        paths = set()
        for side, image in row["images"].items():
            try:
                path = _image_path(image, data_root)
                if path in paths:
                    raise ValueError("front and back must use distinct image paths")
                paths.add(path)
                sizes[identifier, side] = _image_size(path, image["sha256"])
            except (OSError, ValueError, RuntimeError, SyntaxError, Image.DecompressionBombError) as exc:
                errors.append(f"{location}: {side}: {exc}")
    return sizes


def _centering(payload, size):
    _fields(payload, EDGES)
    for value in payload.values():
        if not (_number(value) and value >= 0):
            raise ValueError("centering border widths must be nonnegative finite numbers")
    for dimension, first, second in ((0, "left", "right"), (1, "top", "bottom")):
        a, b = payload[first], payload[second]
        if not (a or b):
            raise ValueError("opposite centering borders must sum to a positive width")
        if size:
            limit = size[dimension]
            if a >= limit or b >= limit or a + b >= limit:
                raise ValueError("centering border widths must leave an inner region within the image")


def _region(payload, kind, size):
    _fields(payload, ("box", "label") if kind == "flaw" else ("box",))
    if kind == "flaw":
        _code(payload, "label")
    box = payload["box"]
    _fields(box, ("x", "y", "width", "height"))
    if any(type(value) is not int for value in box.values()):
        raise ValueError("box coordinates and dimensions must be integers")
    x, y, width, height = (box[key] for key in ("x", "y", "width", "height"))
    if x < 0 or y < 0 or width <= 0 or height <= 0:
        raise ValueError("box must have a nonnegative origin and positive dimensions")
    if size and (x + width > size[0] or y + height > size[1]):
        raise ValueError("box exceeds image bounds")


def _annotation(row, captures, sizes):
    kinds = {"centering", "edge", "corner", "flaw", "glare", "human_rating"}
    required = ("schema_version", "annotation_id", "capture_id", "annotator_id", "kind", "payload")
    _fields(row, required, ("side", "coordinate_system"))
    kind = _choice(row, "kind", kinds)
    capture = _code(row, "capture_id")
    _code(row, "annotator_id")
    if capture not in captures:
        raise ValueError(f"unknown capture_id {capture!r}")
    payload = row["payload"]
    if kind == "human_rating":
        _fields(row, required)
        _fields(payload, ("overall_grade", *CRITERIA))
        for field in ("overall_grade", *CRITERIA):
            _grade(payload, field)
        return

    _fields(row, (*required, "side", "coordinate_system"))
    side = _choice(row, "side", SIDES)
    _choice(row, "coordinate_system", {"image_px"})
    if side not in captures[capture]["images"]:
        raise ValueError(f"capture {capture!r} has no {side} image")
    size = sizes.get((capture, side))
    if kind == "centering":
        _centering(payload, size)
    elif kind in {"edge", "corner"}:
        _fields(payload, ("position", "label", "severity"))
        _choice(payload, "position", EDGES if kind == "edge" else CORNERS)
        _code(payload, "label")
        _choice(payload, "severity", SEVERITIES)
    else:
        _region(payload, kind, size)


def _validate_annotations(path, captures, sizes, errors):
    annotations = set()
    ratings = set()
    for location, row in _records(path, errors):
        try:
            _annotation(row, captures, sizes)
            identifier = _code(row, "annotation_id")
            if identifier in annotations:
                raise ValueError(f"duplicate annotation ID {identifier!r}")
            annotations.add(identifier)
            if row["kind"] == "human_rating":
                key = (row["capture_id"], row["annotator_id"])
                if key in ratings:
                    raise ValueError("duplicate human rating for the same capture and annotator")
                ratings.add(key)
        except ValueError as exc:
            errors.append(f"{location}: {exc}")


@dataclass(frozen=True)
class ManifestCapture:
    capture_id: str
    physical_card_id: str
    printed_identity_id: str
    source: str
    image_paths: dict[str, Path]
    quarantine_reason: str | None


def read_capture_manifest(path: Path, data_root: Path) -> list[ManifestCapture]:
    """Read capture identities and resolve paths without opening image files."""
    data_root = data_root.resolve(strict=True)
    if not data_root.is_dir():
        raise ValueError(f"{data_root}: data root must be a directory")
    errors = []
    records = _read_manifest(path, errors)
    cards = records["physical_card"]
    _validate_identities_and_cards(records["printed_identity"], cards, errors)
    captures = []
    for capture_id, (location, row) in records["capture"].items():
        card_id = row["physical_card_id"]
        try:
            if card_id not in cards:
                raise ValueError(f"unknown physical_card_id {card_id!r}")
            paths = {
                side: _image_path(image, data_root) for side, image in row["images"].items()
            }
            if len(set(paths.values())) != len(paths):
                raise ValueError("front and back must use distinct image paths")
        except (OSError, RuntimeError, ValueError) as exc:
            errors.append(f"{location}: {exc}")
            continue
        captures.append(ManifestCapture(
            capture_id, card_id, cards[card_id][1]["printed_identity_id"],
            row["source"], paths, row.get("quarantine_reason"),
        ))
    if errors:
        raise ValueError("\n".join(errors))
    return captures


def _check_manifest(path, data_root, errors):
    try:
        data_root = data_root.resolve()
    except (OSError, RuntimeError) as exc:
        errors.append(f"{data_root}: {exc}")
        return None, {}
    if not data_root.is_dir():
        errors.append(f"{data_root}: data root must be a directory")
    try:
        raw = path.read_bytes()
        contents = raw.decode("utf-8")
    except (OSError, UnicodeError) as exc:
        errors.append(f"{path}: {exc}")
        return None, {}
    records = _read_manifest(path, errors, contents=contents)
    captures = records["capture"]
    cards = records["physical_card"]
    _validate_identities_and_cards(records["printed_identity"], cards, errors)
    sizes = _validate_images(captures, cards, data_root, errors)
    manifest = ValidatedManifest(
        sha256=hashlib.sha256(raw).hexdigest(),
        printed_identities={key: row for key, (_, row) in records["printed_identity"].items()},
        physical_cards={key: row for key, (_, row) in cards.items()},
        captures={key: row for key, (_, row) in captures.items()},
    )
    return manifest, sizes


def load_validated_manifest(path: Path, data_root: Path) -> ValidatedManifest:
    """Load a v1 manifest and bind its validated rows to the input byte fingerprint."""
    errors = []
    manifest, _ = _check_manifest(path, data_root, errors)
    if manifest is None or errors:
        raise ValueError("Manifest validation failed:\n" + "\n".join(errors))
    return manifest


def validate_dataset(manifest: Path, annotations: Path, data_root: Path) -> ValidationResult:
    """Validate the input files and return IDs eligible for downstream use."""
    errors = []
    snapshot, sizes = _check_manifest(manifest, data_root, errors)
    captures = snapshot.captures if snapshot is not None else {}
    _validate_annotations(annotations, captures, sizes, errors)
    quarantined = tuple(sorted(key for key, row in captures.items() if row["status"] == "quarantined"))
    usable = () if errors else tuple(sorted(captures.keys() - set(quarantined)))
    return ValidationResult(tuple(errors), usable, quarantined)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    args = parser.parse_args(argv)
    result = validate_dataset(args.manifest, args.annotations, args.data_root)
    for error in result.errors:
        print(error, file=sys.stderr)
    for capture_id in result.quarantined_capture_ids:
        print(f"Quarantined: {capture_id}")
    print(
        f"{len(result.errors)} error(s), {len(result.usable_capture_ids)} usable capture(s), "
        f"{len(result.quarantined_capture_ids)} quarantined capture(s)"
    )
    return 1 if result.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
