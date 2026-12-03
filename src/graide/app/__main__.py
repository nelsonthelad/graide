import argparse
from pathlib import Path
from urllib.parse import urlsplit

from .web import COLLECTION_ROOT, create_app


def main():
    parser = argparse.ArgumentParser(
        description="Collect paired GrAIde card photos on the laptop."
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--lan-url", help="Phone-facing origin, e.g. http://192.168.1.25:8000"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--capture-dir",
        type=Path,
        help=f"Collection directory (default: {COLLECTION_ROOT})",
    )
    mode.add_argument(
        "--checkpoint", type=Path, help="Run the grading demo with a saved paired model"
    )
    args = parser.parse_args()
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

    create_app(
        checkpoint=args.checkpoint,
        lan_url=args.lan_url,
        capture_root=args.capture_dir,
        capture_only=args.checkpoint is None,
    ).run(host=args.host, port=args.port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
