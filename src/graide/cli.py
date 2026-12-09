"""Development workflows used by the repository's ./graide launcher."""

import argparse
import sys
from pathlib import Path
from pickle import UnpicklingError
from tempfile import TemporaryDirectory

from .config import REPO_ROOT

DEFAULT_CHECKPOINT = REPO_ROOT / "models/trained/grade-v3.joblib"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "results/predictions/cli"


def grade(argv: list[str]) -> int:
    from .app.capture import SIDES, read_photo_stream, save_capture
    from .app.grading import GradingError, grade_capture

    parser = argparse.ArgumentParser(
        prog="./graide grade", description="Grade a local photo pair."
    )
    for side in SIDES:
        parser.add_argument(
            f"--{side}", type=Path, required=True, help=f"{side} JPEG or PNG"
        )
    parser.add_argument(
        "--source",
        choices=("phone_raw", "phone_slab"),
        default="phone_raw",
        help="photo of a raw or slabbed card (default: phone_raw)",
    )
    parser.add_argument(
        "--checkpoint",
        type=Path,
        default=DEFAULT_CHECKPOINT,
        help="saved .pt or .joblib model (default: bundled grade-v3)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="parent directory for grading artifacts (default: results/predictions/cli/)",
    )
    args = parser.parse_args(argv)
    if (
        args.checkpoint.suffix not in {".pt", ".joblib"}
        or not args.checkpoint.is_file()
    ):
        print(
            f"Checkpoint must be an existing .pt or .joblib file: {args.checkpoint}",
            file=sys.stderr,
        )
        return 1

    photos = {}
    errors = {}
    for side in SIDES:
        path = getattr(args, side)
        try:
            with path.open("rb") as stream:
                photos[side] = read_photo_stream(stream)
        except (OSError, ValueError) as exc:
            errors[side] = str(exc)
    if errors:
        for side, message in errors.items():
            print(f"{side}: {message}", file=sys.stderr)
        return 1

    try:
        with TemporaryDirectory(prefix="graide-cli-") as directory:
            capture = save_capture(
                Path(directory), photos, source=args.source, provenance="cli"
            )
            result = grade_capture(
                capture, args.checkpoint, args.output_dir, lambda _: None
            )
    except GradingError as exc:
        print(exc, file=sys.stderr)
        for side, message in exc.side_errors.items():
            print(f"{side}: {message}", file=sys.stderr)
        return 1
    except (
        OSError,
        RuntimeError,
        ValueError,
        EOFError,
        KeyError,
        UnpicklingError,
    ) as exc:
        print(f"Grading failed: {exc}", file=sys.stderr)
        return 1

    print(f"Estimated PSA grade: {result['grade']}")
    print("Grade probabilities")
    for item in result["probabilities"]:
        print(f"  {item['label']}: {item['value']:.1%}")
    for line in result["criteria"]:
        print(f"  {line}")
    for annotation in result["annotations"]:
        print(f"{annotation['caption']}: {annotation['path']}")
    print(f"Artifacts: {(args.output_dir / capture.id).resolve()}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="./graide", add_help=False)
    parser.add_argument("command", choices=("run", "grade"))
    parser.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            from .app.__main__ import main as run_demo

            run_demo(
                args.arguments,
                default_checkpoint=DEFAULT_CHECKPOINT,
                prog="./graide run",
                auto_lan=True,
            )
            return 0
        return grade(args.arguments)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
