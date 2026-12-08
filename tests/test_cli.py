import shutil
import subprocess
from pathlib import Path

import pytest

from graide import cli
from graide.app import __main__ as app_command
from graide.app.capture import SIDES, preset_card_photos
from graide.app.grading import GradingError


@pytest.mark.parametrize(
    ("options", "checkpoint"),
    [
        ([], cli.DEFAULT_CHECKPOINT),
        (["--capture-only"], None),
        (["--checkpoint", "other model.pt"], Path("other model.pt")),
    ],
)
def test_run_passes_checkpoint_and_server_options(monkeypatch, options, checkpoint):
    class Demo:
        def run(self, **kwargs):
            assert kwargs == {
                "host": "0.0.0.0",
                "port": 8123,
                "debug": False,
                "use_reloader": False,
            }

    def create_app(**kwargs):
        assert kwargs == {
            "checkpoint": checkpoint,
            "lan_url": "http://192.168.1.25:8123",
        }
        return Demo()

    monkeypatch.setattr(app_command, "create_app", create_app)
    assert (
        cli.main(
            [
                "run",
                "--host",
                "0.0.0.0",
                "--port",
                "8123",
                "--lan-url",
                "http://192.168.1.25:8123",
                *options,
            ]
        )
        == 0
    )


def test_grade_reports_preprocessing_failure_by_side(tmp_path, monkeypatch, capsys):
    checkpoint = tmp_path / "default.joblib"
    checkpoint.touch()
    monkeypatch.setattr(cli, "DEFAULT_CHECKPOINT", checkpoint)
    photos = preset_card_photos()
    paths = {side: tmp_path / f"{side} card.png" for side in SIDES}
    for side, path in paths.items():
        path.write_bytes(photos[side].content)
    output_dir = tmp_path / "artifacts"

    def grade_capture(capture, model, output, set_stage):
        assert capture.source == "phone_slab"
        assert {side: path.read_bytes() for side, path in capture.images.items()} == {
            side: photo.content for side, photo in photos.items()
        }
        assert model == checkpoint
        assert output == output_dir
        raise GradingError("Retake the photo.", {"back": "Card edge is obscured."})

    monkeypatch.setattr("graide.app.grading.grade_capture", grade_capture)
    assert (
        cli.main(
            [
                "grade",
                "--front",
                str(paths["front"]),
                "--back",
                str(paths["back"]),
                "--source",
                "phone_slab",
                "--output-dir",
                str(output_dir),
            ]
        )
        == 1
    )
    result = capsys.readouterr()
    assert result.out == ""
    assert "back: Card edge is obscured." in result.err


@pytest.mark.parametrize(
    ("model", "module"),
    [
        ("grade-v3", "graide.features"),
        ("forest", "graide.features.forest"),
        ("paired-resnet18", "graide.models"),
    ],
)
def test_launcher_forwards_trainer_options(tmp_path, model, module):
    launcher = tmp_path / "graide"
    shutil.copy2(cli.REPO_ROOT / "graide", launcher)
    python = tmp_path / "venv/bin/python"
    python.parent.mkdir(parents=True)
    python.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
    python.chmod(0o755)

    result = subprocess.run(
        [launcher, "train", model, "--manifest", "data with spaces.jsonl"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.splitlines() == [
        "-m",
        module,
        "train",
        "--manifest",
        "data with spaces.jsonl",
    ]
