import argparse
from pathlib import Path
from urllib.parse import urlsplit

from .web import create_app


def main(argv=None, *, default_checkpoint: Path | None = None, prog=None):
    parser = argparse.ArgumentParser(
        prog=prog, description="Run the GrAIde demo on the laptop."
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--lan-url", help="Phone-facing origin, e.g. http://192.168.1.25:8000"
    )
    checkpoints = parser.add_mutually_exclusive_group()
    checkpoints.add_argument(
        "--checkpoint",
        type=Path,
        help="Saved model: paired ResNet (.pt) or grade model (.joblib)",
    )
    checkpoints.add_argument(
        "--capture-only",
        dest="checkpoint",
        action="store_const",
        const=None,
        help="Start the demo without a grading model",
    )
    parser.set_defaults(checkpoint=default_checkpoint)
    args = parser.parse_args(argv)
    if args.lan_url:
        url = urlsplit(args.lan_url)
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.path not in {"", "/"}
            or url.query
            or url.fragment
            or url.username
        ):
            parser.error(
                "--lan-url must be an http(s) origin, with no path, query, or credentials"
            )

    create_app(checkpoint=args.checkpoint, lan_url=args.lan_url).run(
        host=args.host, port=args.port, debug=False, use_reloader=False
    )


if __name__ == "__main__":
    main()
