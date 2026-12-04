"""Train or evaluate the paired whole-card ResNet-18 baseline."""

import argparse
import sys
from pathlib import Path

from .data import load_prepared_dataset
from .evaluate import evaluate
from .training import TrainingConfig, train


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    training = commands.add_parser(
        "train", help="train and select a checkpoint on validation"
    )
    training.add_argument("--seed", type=int, default=42)
    training.add_argument("--epochs", type=int, default=15)
    training.add_argument("--batch-size", type=int, default=8)
    training.add_argument("--learning-rate", type=float, default=1e-4)
    training.add_argument(
        "--scratch",
        action="store_true",
        help="random initialization for offline smoke tests",
    )
    evaluation = commands.add_parser(
        "evaluate", help="score a selected checkpoint and its majority comparator"
    )
    evaluation.add_argument("--checkpoint", type=Path, required=True)
    for command in (training, evaluation):
        command.add_argument("--manifest", type=Path, required=True)
        command.add_argument("--data-root", type=Path, required=True)
        command.add_argument("--split", type=Path, required=True)
        command.add_argument("--preprocessing-summary", type=Path, required=True)
        command.add_argument(
            "--output-dir",
            type=Path,
            required=True,
            help="new directory for run artifacts",
        )
        command.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    args = parser.parse_args(argv)
    try:
        dataset = load_prepared_dataset(
            args.manifest, args.data_root, args.split, args.preprocessing_summary
        )
        if args.command == "train":
            config = TrainingConfig(
                seed=args.seed,
                epochs=args.epochs,
                batch_size=args.batch_size,
                learning_rate=args.learning_rate,
                device=args.device,
                scratch=args.scratch,
            )
            complete = train(dataset, args.output_dir, config)
            if not complete:
                print(
                    f"Training unavailable. See {args.output_dir / 'training.json'}",
                    file=sys.stderr,
                )
                return 2
        else:
            evaluate(dataset, args.checkpoint, args.output_dir, args.device)
    except (OSError, RuntimeError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Paired model command interrupted.", file=sys.stderr)
        return 130
    print(f"Run artifacts: {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
