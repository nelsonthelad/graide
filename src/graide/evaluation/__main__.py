"""Generate frozen dataset splits and evaluate the majority-class baseline."""

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

from ..collection.validate import load_validated_manifest
from ..config import GRADE_CLASSES
from .baseline import evaluate_majority
from .splits import SPLIT_VERSION, build_split

BASELINE_VERSION = 1


def _json_bytes(document):
    return (
        json.dumps(document, indent=2, sort_keys=True, allow_nan=False) + "\n"
    ).encode()


def _publish(path, content, *, frozen=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        temporary = Path(folder) / path.name
        temporary.write_bytes(content)
        if not frozen:
            temporary.replace(path)
            return
        try:
            # Publishing with a hard link is atomic and cannot replace an existing file.
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != content:
                raise ValueError(
                    f"{path} is already frozen with different assignments; choose another output"
                ) from None


def _assert_distinct_paths(inputs, outputs):
    paths = {path.resolve() for path in inputs}
    for path in outputs:
        resolved = path.resolve()
        if resolved in paths:
            raise ValueError(
                f"Output path must differ from all inputs and other outputs: {path}"
            )
        paths.add(resolved)


def _baseline(args, manifest):
    raw_split = args.split.read_bytes()
    split = json.loads(raw_split)
    if not isinstance(split, dict) or split.get("schema_version") != SPLIT_VERSION:
        raise ValueError("Unsupported split artifact version")
    if split.get("manifest_sha256") != manifest.sha256:
        raise ValueError("Split manifest fingerprint does not match the input manifest")
    expected = build_split(manifest, split.get("seed"))
    if raw_split != _json_bytes(expected):
        raise ValueError(
            "Split differs from the frozen assignments for this manifest and seed"
        )
    summary, predictions = evaluate_majority(expected)
    metadata = {
        "schema_version": BASELINE_VERSION,
        "manifest_schema_version": expected["manifest_schema_version"],
        "manifest_sha256": manifest.sha256,
        "split_schema_version": SPLIT_VERSION,
        "split_sha256": hashlib.sha256(raw_split).hexdigest(),
    }
    prediction_bytes = _json_bytes(
        {
            **metadata,
            "class_order": list(GRADE_CLASSES),
            "cohorts": predictions,
        }
    )
    _publish(args.predictions, prediction_bytes)
    _publish(
        args.output,
        _json_bytes(
            {
                **metadata,
                **summary,
                "predictions_sha256": hashlib.sha256(prediction_bytes).hexdigest(),
            }
        ),
    )
    if summary["training_support"]:
        print(
            f"Majority baseline fitted on {summary['training_support']} training card(s). Report: {args.output}"
        )
    else:
        print(
            f"Baseline unavailable without eligible training cards. Report: {args.output}"
        )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    split = commands.add_parser("split", help="freeze leakage-safe assignments")
    split.add_argument("--seed", type=int, default=42)
    baseline = commands.add_parser(
        "baseline", help="score the training majority against a frozen split"
    )
    baseline.add_argument("--split", type=Path, required=True)
    baseline.add_argument(
        "--predictions", type=Path, required=True, help="prediction JSON output"
    )
    for command in (split, baseline):
        command.add_argument("--manifest", type=Path, required=True)
        command.add_argument("--data-root", type=Path, required=True)
        command.add_argument(
            "--output", type=Path, required=True, help="split or summary JSON output"
        )
    args = parser.parse_args(argv)
    try:
        if args.command == "split":
            _assert_distinct_paths([args.manifest], [args.output])
        else:
            _assert_distinct_paths(
                [args.manifest, args.split], [args.output, args.predictions]
            )
        manifest = load_validated_manifest(args.manifest, args.data_root)
        if args.command == "split":
            artifact = build_split(manifest, args.seed)
            _publish(args.output, _json_bytes(artifact), frozen=True)
            counts = ", ".join(
                f"{partition}={len(samples)}"
                for partition, samples in artifact["samples"].items()
            )
            print(f"Frozen split: {args.output} ({counts})")
            for limitation in artifact["coverage"]["limitations"]:
                print(limitation)
        else:
            _baseline(args, manifest)
    except (OSError, ValueError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
