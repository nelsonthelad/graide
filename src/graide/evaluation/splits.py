"""Freeze leakage-safe assignments for a validated card manifest."""

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from random import Random

from ..collection.validate import SCHEMA_VERSION, ValidatedManifest
from ..config import GRADE_CLASSES
from .artifacts import json_bytes

SPLIT_VERSION = 1
TARGET_RATIOS = {"train": 0.70, "val": 0.15, "test": 0.15}
PARTITIONS = (*TARGET_RATIOS, "phone_eval", "excluded")
COHORTS = (*TARGET_RATIOS, "phone", "phone_matched_scan")


def load_frozen_split(path: Path, manifest: ValidatedManifest) -> tuple[dict, str]:
    """Bind the canonical frozen assignments to this validated manifest."""
    raw = path.read_bytes()
    split = json.loads(raw)
    if not isinstance(split, dict) or split.get("schema_version") != SPLIT_VERSION:
        raise ValueError("Unsupported split artifact version")
    if split.get("manifest_sha256") != manifest.sha256:
        raise ValueError("Split manifest fingerprint does not match the input manifest")
    expected = build_split(manifest, split.get("seed"))
    if raw != json_bytes(expected):
        raise ValueError("Split differs from the frozen assignments for this manifest and seed")
    return expected, hashlib.sha256(raw).hexdigest()


def _groups(manifest):
    parents = {card_id: card_id for card_id in manifest.physical_cards}
    first_seen = {}

    def root(card_id):
        while card_id != parents[card_id]:
            parents[card_id] = parents[parents[card_id]]
            card_id = parents[card_id]
        return card_id

    def link(card_id, kind, value):
        other = first_seen.setdefault((kind, value), card_id)
        parents[root(card_id)] = root(other)

    for card_id, card in manifest.physical_cards.items():
        identity_id = card["printed_identity_id"]
        artwork = manifest.printed_identities[identity_id]["artwork_group_id"]
        link(card_id, "artwork", artwork)
    for capture in manifest.captures.values():
        if capture["status"] == "complete":
            for image in capture["images"].values():
                link(capture["physical_card_id"], "sha256", image["sha256"])

    groups = defaultdict(list)
    for card_id in sorted(parents):
        groups[root(card_id)].append(card_id)
    # The representative can depend on union order. The sorted members cannot.
    return sorted(groups.values())


def _capture_choices(manifest):
    choices = {}
    owned = set()
    for capture_id, capture in sorted(manifest.captures.items()):
        card_id = capture["physical_card_id"]
        source = capture["source"]
        if "psa_class" not in manifest.physical_cards[card_id]:
            continue
        if source == "phone_slab":
            owned.add(card_id)
        if capture["status"] == "complete" and source in {"psa_scan", "phone_slab"}:
            choices.setdefault((card_id, source), capture_id)
    return choices, owned


def _balance(group_counts, seed):
    """Choose the partition with the smallest increase in normalized target error."""
    total = sum(group_counts.values(), Counter())
    columns = ("all", *GRADE_CLASSES)
    counts = {partition: Counter() for partition in TARGET_RATIOS}
    indices = list(group_counts)
    Random(seed).shuffle(indices)
    indices.sort(key=lambda index: -group_counts[index]["all"])
    if len(indices) == 1:
        active = ("train",)
    elif len(indices) == 2:
        active = ("train", "test")
    else:
        active = tuple(TARGET_RATIOS)

    def increase(partition, group):
        change = 0.0
        for label in columns:
            denominator = max(total[label], 1)
            before = counts[partition][label] / denominator - TARGET_RATIOS[partition]
            after = before + group[label] / denominator
            change += after * after - before * before
        return change

    placements = {}
    for position, index in enumerate(indices):
        empty = [partition for partition in active if not counts[partition]["all"]]
        candidates = empty if len(indices) - position == len(empty) else active
        group = group_counts[index]
        partition = min(candidates, key=lambda name: increase(name, group))
        placements[index] = partition
        counts[partition].update(group)
    return placements


def audit_assignments(manifest: ValidatedManifest, assignments: dict) -> dict:
    """Verify assignment coverage and reject cross-partition leakage."""
    cards = assignments["physical_cards"]
    captures = assignments["captures"]
    if (
        cards.keys() != manifest.physical_cards.keys()
        or captures.keys() != manifest.captures.keys()
    ):
        raise ValueError("Assignment IDs must match the manifest card and capture IDs")
    if any(
        partition not in PARTITIONS
        for partition in (*cards.values(), *captures.values())
    ):
        raise ValueError("Assignments contain an unknown partition")

    owners = defaultdict(set)
    hashes = Counter()
    for card_id, card in manifest.physical_cards.items():
        partition = cards[card_id]
        identity_id = card["printed_identity_id"]
        identity = manifest.printed_identities[identity_id]
        owners["printed_identity_id", identity_id].add(partition)
        owners["artwork_group_id", identity["artwork_group_id"]].add(partition)
        owners["physical_card_id", card_id].add(partition)
    for capture_id, capture in manifest.captures.items():
        partition = captures[capture_id]
        card_id = capture["physical_card_id"]
        owners["physical_card_id", card_id].add(partition)
        owners["capture_id", capture_id].update((partition, cards[card_id]))
        if capture["status"] == "complete":
            for image in capture["images"].values():
                digest = image["sha256"]
                owners["sha256", digest].add(partition)
                hashes[digest] += 1

    conflicts = [
        f"{kind} {value!r} crosses partitions {', '.join(sorted(partitions))}"
        for (kind, value), partitions in sorted(owners.items())
        if len(partitions) > 1
    ]
    if conflicts:
        raise ValueError("Split leakage detected:\n" + "\n".join(conflicts))
    return {
        "cross_partition_overlaps": 0,
        "repeated_image_hashes": sum(n > 1 for n in hashes.values()),
    }


def _samples(manifest, card_partitions, choices, owned):
    cohorts = {name: [] for name in COHORTS}

    def add(cohort, card_id, capture_id):
        cohorts[cohort].append(
            {
                "sample_id": card_id,
                "capture_id": capture_id,
                "psa_class": manifest.physical_cards[card_id]["psa_class"],
            }
        )

    for card_id, partition in sorted(card_partitions.items()):
        scan = choices.get((card_id, "psa_scan"))
        if partition in TARGET_RATIOS and scan is not None:
            add(partition, card_id, scan)
        if partition == "phone_eval" and card_id in owned:
            phone = choices.get((card_id, "phone_slab"))
            if phone is not None:
                add("phone", card_id, phone)
                if scan is not None:
                    add("phone_matched_scan", card_id, scan)
    return cohorts


def _partition_counts(manifest, assignments, samples):
    cards = defaultdict(list)
    for card_id, partition in assignments["physical_cards"].items():
        cards[partition].append(manifest.physical_cards[card_id])
    captures = Counter(assignments["captures"].values())
    total_scans = sum(len(samples[partition]) for partition in TARGET_RATIOS)
    counts = {}
    for partition in PARTITIONS:
        physical_cards = cards[partition]
        grades = Counter(card.get("psa_class") for card in physical_cards)
        scan_grades = Counter(sample["psa_class"] for sample in samples.get(partition, ()))
        scans = sum(scan_grades.values())
        counts[partition] = {
            "physical_cards": len(physical_cards),
            "printed_identities": len(
                {card["printed_identity_id"] for card in physical_cards}
            ),
            "captures": captures[partition],
            "psa_class_counts": {label: grades[label] for label in GRADE_CLASSES},
            "official_scan_samples": scans,
            "official_scan_class_counts": {label: scan_grades[label] for label in GRADE_CLASSES},
            "official_scan_fraction": scans / total_scans
            if total_scans and partition in TARGET_RATIOS
            else None,
        }
    return counts


def _coverage(group_counts, samples):
    groups_per_class = {
        label: sum(counts[label] > 0 for counts in group_counts.values())
        for label in GRADE_CLASSES
    }
    notes = []
    if len(group_counts) < len(TARGET_RATIOS):
        notes.append("Too few eligible groups for three nonempty partitions.")
    scan_total = sum(len(samples[partition]) for partition in TARGET_RATIOS)
    if any(
        abs(len(samples[partition]) - scan_total * ratio) > 1
        for partition, ratio in TARGET_RATIOS.items()
    ):
        notes.append("The grouped assignment differs from the 70/15/15 targets by more than one card.")
    for label, group_count in groups_per_class.items():
        if group_count < len(TARGET_RATIOS):
            notes.append(
                f"Class {label} has {group_count} eligible group(s); three-way coverage is impossible."
            )
    for partition in TARGET_RATIOS:
        present = {sample["psa_class"] for sample in samples[partition]}
        missing = [label for label in GRADE_CLASSES if label not in present]
        if missing:
            notes.append(f"{partition} is missing classes {', '.join(missing)}.")
    return {
        "eligible_groups": len(group_counts),
        "eligible_groups_per_class": groups_per_class,
        "limitations": notes,
    }


def build_split(manifest: ValidatedManifest, seed: int = 42) -> dict:
    """Build a versioned assignment artifact and one paired sample per physical card."""
    if type(seed) is not int:
        raise ValueError("Split seed must be an integer")
    groups = _groups(manifest)
    choices, owned = _capture_choices(manifest)
    reserved = {
        index for index, group in enumerate(groups) if owned.intersection(group)
    }
    group_counts = {}
    for index, group in enumerate(groups):
        if index in reserved:
            continue
        grades = Counter(
            manifest.physical_cards[card_id]["psa_class"]
            for card_id in group
            if (card_id, "psa_scan") in choices
        )
        if grades:
            grades["all"] = sum(grades.values())
            group_counts[index] = grades

    placements = _balance(group_counts, seed)
    card_partitions = {}
    for index, group in enumerate(groups):
        partition = (
            "phone_eval" if index in reserved else placements.get(index, "excluded")
        )
        card_partitions.update(dict.fromkeys(group, partition))
    assignments = {
        "physical_cards": card_partitions,
        "captures": {
            capture_id: card_partitions[capture["physical_card_id"]]
            for capture_id, capture in manifest.captures.items()
        },
    }
    audit = audit_assignments(manifest, assignments)
    samples = _samples(manifest, card_partitions, choices, owned)
    return {
        "schema_version": SPLIT_VERSION,
        "manifest_schema_version": SCHEMA_VERSION,
        "manifest_sha256": manifest.sha256,
        "seed": seed,
        "target_ratios": TARGET_RATIOS.copy(),
        "assignments": assignments,
        "samples": samples,
        "audit": audit,
        "partition_counts": _partition_counts(manifest, assignments, samples),
        "coverage": _coverage(group_counts, samples),
    }
