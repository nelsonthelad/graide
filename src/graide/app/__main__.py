import argparse
import sys
from pathlib import Path
from urllib.parse import urlsplit

from werkzeug.serving import make_server

from .lan import find_lan_address
from .web import create_app


def main(
    argv=None, *, default_checkpoint: Path | None = None, prog=None, auto_lan=False
):
    parser = argparse.ArgumentParser(
        prog=prog, description="Run the GrAIde demo on the laptop."
    )
    parser.add_argument(
        "--host",
        help=(
            "Server bind address (default: automatic LAN access when available; "
            "use 127.0.0.1 for desktop only)"
            if auto_lan
            else "Server bind address (default: 127.0.0.1)"
        ),
    )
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

    host = args.host or "127.0.0.1"
    lan_url = args.lan_url
    if auto_lan and args.host is None and lan_url is None and args.port != 0:
        address = find_lan_address()
        if address:
            host = "0.0.0.0"
            lan_url = f"http://{address}:{args.port}"
            print(f"Phone access on the same network: {lan_url}", flush=True)
        else:
            print(
                "No LAN address detected. Starting on localhost. "
                "For phone access, see the 'Scan from a phone' section in README.md.",
                file=sys.stderr,
            )

    app = create_app(checkpoint=args.checkpoint, lan_url=lan_url)
    try:
        server = make_server(host, args.port, app, threaded=True)
        # Let in-flight OCR and other requests finish before native libraries shut down.
        server.daemon_threads = False
        server.log_startup()
        server.serve_forever()
    finally:
        app.extensions["grading_executor"].shutdown()


if __name__ == "__main__":
    main()
