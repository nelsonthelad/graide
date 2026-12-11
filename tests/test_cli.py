import shutil
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from graide import cli
from graide.app import __main__ as app_command
from graide.app import lan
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
    executor = Mock()
    app = Mock(extensions={"grading_executor": executor})
    server = Mock(daemon_threads=True)
    create_app = Mock(return_value=app)
    make_server = Mock(return_value=server)

    def serve():
        assert server.daemon_threads is False

    server.serve_forever.side_effect = serve
    monkeypatch.setattr(app_command, "create_app", create_app)
    monkeypatch.setattr(app_command, "make_server", make_server)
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

    create_app.assert_called_once_with(
        checkpoint=checkpoint, lan_url="http://192.168.1.25:8123"
    )
    make_server.assert_called_once_with("0.0.0.0", 8123, app, threaded=True)
    server.serve_forever.assert_called_once_with()
    executor.shutdown.assert_called_once_with()


@pytest.mark.parametrize(
    ("address", "host", "lan_url"),
    [
        ("192.168.1.25", "0.0.0.0", "http://192.168.1.25:8123"),
        (None, "127.0.0.1", None),
    ],
)
def test_run_sets_phone_origin_when_lan_available(monkeypatch, address, host, lan_url):
    app = Mock(extensions={"grading_executor": Mock()})
    create_app = Mock(return_value=app)
    make_server = Mock()

    monkeypatch.setattr(app_command, "find_lan_address", lambda: address)
    monkeypatch.setattr(app_command, "create_app", create_app)
    monkeypatch.setattr(app_command, "make_server", make_server)
    assert cli.main(["run", "--port", "8123"]) == 0
    create_app.assert_called_once_with(
        checkpoint=cli.DEFAULT_CHECKPOINT, lan_url=lan_url
    )
    make_server.assert_called_once_with(host, 8123, app, threaded=True)


def test_macos_lan_address_ignores_vpn_and_inactive_adapters(monkeypatch):
    monkeypatch.setattr(lan.sys, "platform", "darwin")
    output = (
        "utun0: flags=8051<UP,POINTOPOINT,RUNNING,MULTICAST> mtu 1280\n"
        "\tinet 10.0.0.1 netmask 0xffffff00\n"
        "en0: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500\n"
        "\tinet 192.168.1.25 netmask 0xffffff00\n"
        "\tstatus: active\n"
        "en1: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500\n"
        "\tinet 192.168.2.25 netmask 0xffffff00\n"
        "\tstatus: inactive\n"
    )
    monkeypatch.setattr(lan, "network_output", lambda *args: output)
    assert lan.find_lan_address() == "192.168.1.25"


def test_linux_lan_address_prefers_wifi_and_skips_wsl_nat(monkeypatch):
    monkeypatch.setattr(lan.sys, "platform", "linux")
    monkeypatch.setattr(lan.platform, "release", lambda: "6.12.0")
    output = (
        "2: eth0    inet 192.168.1.25/24 brd 192.168.1.255 scope global eth0\n"
        "3: wlp1s0    inet 192.168.2.25/24 brd 192.168.2.255 scope global wlp1s0\n"
    )
    monkeypatch.setattr(lan, "network_output", lambda *args: output)
    assert lan.find_lan_address() == "192.168.2.25"

    monkeypatch.setattr(lan.platform, "release", lambda: "6.6.0-microsoft-standard")
    assert lan.find_lan_address() is None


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
