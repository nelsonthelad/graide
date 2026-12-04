"""Join frozen samples to checksummed, rectified front/back pairs."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from torch.utils.data import Dataset

from ..collection.validate import load_validated_manifest
from ..evaluation.artifacts import json_bytes
from ..evaluation.metrics import CLASS_INDEX
from ..evaluation.splits import load_frozen_split
from ..preprocessing import HEIGHT, SIDES, VERSION, WIDTH
from .paired import image_tensor


@dataclass(frozen=True)
class Sample:
    sample_id: str
    capture_id: str
    psa_class: str
    front: Path
    back: Path


@dataclass(frozen=True)
class PreparedDataset:
    split: dict
    samples: dict[str, list[Sample]]
    fingerprint: dict
    excluded: dict[str, list[dict]]

    def support(self) -> dict:
        return {
            cohort: {
                "frozen": len(self.split["samples"][cohort]),
                "eligible": len(samples),
                "excluded": self.excluded[cohort],
            }
            for cohort, samples in self.samples.items()
        }


class PairDataset(Dataset):
    def __init__(self, samples: list[Sample]):
        self.samples = samples

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, index):
        sample = self.samples[index]
        return (
            image_tensor(sample.front),
            image_tensor(sample.back),
            CLASS_INDEX[sample.psa_class],
        )


def _contained_file(root: Path, value, capture_id: str) -> Path:
    if not isinstance(value, str) or Path(value).is_absolute():
        raise ValueError(f"{capture_id}: expected a relative preprocessing path")
    path = (root / value).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(
            f"{capture_id}: preprocessing file is missing or outside its directory"
        )
    return path


def _rectified_pair(manifest, capture_id, root, row):
    path = _contained_file(root, row.get("metadata"), capture_id)
    raw = path.read_bytes()
    metadata = json.loads(raw)
    capture = manifest.captures[capture_id]
    physical_id = capture["physical_card_id"]
    expected = {
        "capture_id": capture_id,
        "physical_card_id": physical_id,
        "printed_identity_id": manifest.physical_cards[physical_id][
            "printed_identity_id"
        ],
        "source": capture["source"],
        "preprocessing_version": VERSION,
    }
    if not isinstance(metadata, dict) or any(
        metadata.get(key) != value for key, value in expected.items()
    ):
        raise ValueError(
            f"{capture_id}: preprocessing metadata does not match the manifest capture"
        )
    configuration = metadata.get("configuration")
    sides = metadata.get("sides")
    if (
        not isinstance(configuration, dict)
        or configuration.get("rectified_size") != [WIDTH, HEIGHT]
        or not isinstance(sides, dict)
        or set(sides) != set(SIDES)
    ):
        raise ValueError(f"{capture_id}: invalid rectified pair metadata")
    images = {}
    for side in SIDES:
        info = sides[side]
        if (
            not isinstance(info, dict)
            or info.get("status") != "ready"
            or info.get("side") != side
            or info.get("source_sha256") != capture["images"][side]["sha256"]
        ):
            raise ValueError(
                f"{capture_id}/{side}: preprocessing source or status mismatch; rerun preprocessing"
            )
        image = _contained_file(path.parent, info.get("rectified_path"), capture_id)
        with image.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        if checksum != info.get("rectified_sha256"):
            raise ValueError(f"{capture_id}/{side}: rectified image checksum mismatch")
        images[side] = image
    if images["front"] == images["back"]:
        raise ValueError(
            f"{capture_id}: front and back must use distinct rectified paths"
        )
    return images, hashlib.sha256(raw).hexdigest()


def load_prepared_dataset(
    manifest_path: Path, data_root: Path, split_path: Path, preprocessing_summary: Path
) -> PreparedDataset:
    manifest = load_validated_manifest(manifest_path, data_root)
    split, split_hash = load_frozen_split(split_path, manifest)
    raw_summary = preprocessing_summary.read_bytes()
    summary = json.loads(raw_summary)
    if (
        not isinstance(summary, dict)
        or summary.get("manifest_sha256") != manifest.sha256
    ):
        raise ValueError(
            "Preprocessing manifest fingerprint is missing or mismatched; rerun batch preprocessing"
        )
    rows = summary.get("captures")
    if not isinstance(rows, list):
        raise ValueError("Preprocessing summary must contain capture records")

    captures = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("capture_id"), str):
            raise ValueError("Preprocessing summary has an invalid capture record")
        capture_id = row["capture_id"]
        if capture_id in captures or capture_id not in manifest.captures:
            raise ValueError(
                f"{capture_id}: duplicate or unknown capture in preprocessing summary"
            )
        if row.get("status") not in ("ready", "review", "quarantined"):
            raise ValueError(f"{capture_id}: invalid preprocessing status")
        captures[capture_id] = row

    root = preprocessing_summary.resolve().parent
    prepared = {}
    excluded = {}
    metadata_hashes = {}
    for cohort, members in split["samples"].items():
        prepared[cohort] = []
        excluded[cohort] = []
        for member in members:
            capture_id = member["capture_id"]
            row = captures.get(capture_id)
            if row is None or row["status"] != "ready":
                reason = (
                    "missing preprocessing result" if row is None else row["status"]
                )
                excluded[cohort].append(
                    {
                        "sample_id": member["sample_id"],
                        "capture_id": capture_id,
                        "reason": reason,
                    }
                )
                continue
            images, metadata_hashes[capture_id] = _rectified_pair(
                manifest, capture_id, root, row
            )
            prepared[cohort].append(Sample(**member, **images))
    fingerprint = {
        "manifest_schema_version": split["manifest_schema_version"],
        "split_schema_version": split["schema_version"],
        "manifest_sha256": manifest.sha256,
        "split_sha256": split_hash,
        "preprocessing_summary_sha256": hashlib.sha256(raw_summary).hexdigest(),
        "rectified_metadata_sha256": hashlib.sha256(
            json_bytes(metadata_hashes)
        ).hexdigest(),
    }
    return PreparedDataset(
        split=split, samples=prepared, fingerprint=fingerprint, excluded=excluded
    )
