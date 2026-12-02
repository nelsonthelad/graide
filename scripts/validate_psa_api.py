# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Check PSA_API_TOKEN with one lookup for PSA certificate 105355702.

From the repo root:
    python -m uv run --env-file .env --script scripts/check_psa_api.py
"""

import os
import sys
from contextlib import closing
from http.client import HTTPException, HTTPSConnection


def main():
    token = os.environ.get("PSA_API_TOKEN", "").strip()
    if not token:
        print("Set PSA_API_TOKEN in .env.", file=sys.stderr)
        return 1

    try:
        with closing(HTTPSConnection("api.psacard.com", timeout=20)) as connection:
            connection.request(
                "GET",
                "/publicapi/cert/GetByCertNumber/105355702",
                headers={
                    "Authorization": f"bearer {token}",
                    "Accept": "application/json",
                },
            )
            with connection.getresponse() as response:
                status = response.status
                body = response.read().decode("utf-8", errors="replace")
    except (OSError, HTTPException, ValueError):
        print("Could not complete the PSA request.", file=sys.stderr)
        return 1

    print(f"HTTP {status}")
    print(body.replace(token, "[redacted]"))
    return 0 if status == 200 else 1


if __name__ == "__main__":
    raise SystemExit(main())
