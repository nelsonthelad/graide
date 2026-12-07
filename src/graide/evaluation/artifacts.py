"""Shared serialization and atomic publication for evaluation artifacts."""

import json
import os
import tempfile
from pathlib import Path


def json_bytes(document):
    return (
        json.dumps(document, indent=2, sort_keys=True, allow_nan=False) + "\n"
    ).encode()


def publish(path, content, *, frozen=False):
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
