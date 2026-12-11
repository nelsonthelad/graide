"""Grade the public example with the real pipeline and export its PDF."""

import os
import time

import pytest
from PIL import Image
from test_demo_app import start_scan, upload

from graide.app import create_app
from graide.cli import DEFAULT_CHECKPOINT
from graide.config import REPO_ROOT

EXAMPLES = REPO_ROOT / "src/graide/app/static/examples"


@pytest.mark.skipif(
    os.environ.get("GRAIDE_RUN_MODEL_INTEGRATION") != "1",
    reason="Set GRAIDE_RUN_MODEL_INTEGRATION=1 to allow the ImageNet weights download",
)
def test_bundled_riolu_grades_and_exports_pdf(tmp_path):
    output_root = tmp_path / "outputs"
    app = create_app(
        capture_root=tmp_path / "captures",
        output_root=output_root,
        checkpoint=DEFAULT_CHECKPOINT,
    )
    app.testing = True
    try:
        client = app.test_client()
        assert client.get("/").status_code == 200
        scan = start_scan(client)
        assert (
            upload(
                client,
                scan,
                (EXAMPLES / "riolu-front.jpg").read_bytes(),
                (EXAMPLES / "riolu-back.jpg").read_bytes(),
            ).status_code
            == 202
        )
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            status = client.get(f"{scan}/status").json
            if status["stage"] in {"complete", "failed"}:
                break
            time.sleep(0.1)
        assert status["stage"] == "complete", status["message"]

        result = status["result"]
        assert result["grade"] in ("6 or below", "7", "8", "9", "10")
        assert [p["label"] for p in result["probabilities"]] == [
            "6 or below",
            "7",
            "8",
            "9",
            "10",
        ]
        values = [p["value"] for p in result["probabilities"]]
        assert all(0 <= p <= 1 for p in values)
        assert sum(values) == pytest.approx(1)
        output_dir = output_root / status["capture_id"]
        for side in ("front", "back"):
            with Image.open(output_dir / f"rectified-{side}.png") as rectified:
                assert rectified.size == (630, 880)
        assert (output_dir / "graide-evidence.png").is_file()
        assert result["criteria"]
        assert result["annotations"]

        pdf = client.get(f"{scan}/results.pdf")
        assert pdf.status_code == 200
        assert pdf.mimetype == "application/pdf"
        assert pdf.data.startswith(b"%PDF-")
    finally:
        app.extensions["grading_executor"].shutdown()
