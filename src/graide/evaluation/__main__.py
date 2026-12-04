"""Generate frozen dataset splits and evaluate the majority-class baseline."""

import argparse
import hashlib
import sys
from pathlib import Path

from ..collection.validate import load_validated_manifest
from ..config import GRADE_CLASSES
from .artifacts import json_bytes, publish
from .baseline import evaluate_majority
from .splits import SPLIT_VERSION, build_split, load_frozen_split

BASELINE_VERSION = 1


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
    expected, split_hash = load_frozen_split(args.split, manifest)
    summary, predictions = evaluate_majority(expected)
    metadata = {
        "schema_version": BASELINE_VERSION,
        "manifest_schema_version": expected["manifest_schema_version"],
        "manifest_sha256": manifest.sha256,
        "split_schema_version": SPLIT_VERSION,
        "split_sha256": split_hash,
    }
    prediction_bytes = json_bytes(
        {
            **metadata,
            "class_order": list(GRADE_CLASSES),
            "cohorts": predictions,
        }
    )
    publish(args.predictions, prediction_bytes)
    publish(
        args.output,
        json_bytes(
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
            publish(args.output, json_bytes(artifact), frozen=True)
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
