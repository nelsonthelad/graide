import hashlib
import json
import time
from io import BytesIO

import cv2
import numpy as np
import pytest
from PIL import Image

import graide.models
import graide.preprocessing
from graide.app import capture as capture_module
from graide.app import create_app


def image_bytes(format="JPEG"):
    buffer = BytesIO()
    photo = Image.new("RGB", (240, 300), (15, 15, 15))
    photo.paste((40, 130, 230), (40, 38, 200, 262))
    photo.save(buffer, format)
    return buffer.getvalue()


@pytest.fixture
def demo(tmp_path):
    originals = tmp_path / "originals"
    outputs = tmp_path / "interim"
    checkpoint = tmp_path / "paired.pt"
    app = create_app(
        capture_root=originals,
        output_root=outputs,
        checkpoint=checkpoint,
        lan_url="http://192.168.1.25:8000",
    )
    app.testing = True
    yield app, originals, outputs, checkpoint
    app.extensions["grading_executor"].shutdown()


def start_scan(client):
    response = client.post("/scans")
    assert response.status_code == 303
    scan = response.headers["Location"]
    assert client.get(scan + "/status").json["stage"] == "waiting"
    return scan


def upload(client, scan, front=None, back=None, attempt=0, source="phone_raw"):
    data = {"attempt": str(attempt), "source": source}
    for side, image in {"front": front, "back": back}.items():
        if image is not None:
            data[side] = (BytesIO(image), "photo.txt", "text/plain")
    return client.post(scan + "/photos", data=data)


def finished(client, scan):
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        state = client.get(scan + "/status").json
        if state["stage"] in {"failed", "complete"}:
            return state
        time.sleep(0.01)
    pytest.fail("Grading did not finish")


def test_phone_link_and_missing_model(demo):
    app, originals, _, _ = demo
    laptop, phone = app.test_client(), app.test_client()
    scan = start_scan(laptop)
    phone_path = "/capture/" + scan.rsplit("/", 1)[-1]
    phone_url = "http://192.168.1.25:8000" + phone_path
    assert phone_url.encode() in laptop.get(scan).data
    assert b'capture="environment"' in phone.get(phone_path).data
    png = laptop.get(scan + "/qr.png")
    qr = cv2.imdecode(np.frombuffer(png.data, np.uint8), cv2.IMREAD_GRAYSCALE)
    assert cv2.QRCodeDetector().detectAndDecode(qr)[0] == phone_url

    front, back = image_bytes(), image_bytes("PNG")
    accepted = upload(phone, scan, front, back)
    assert accepted.status_code == 202
    capture_id = accepted.json["capture_id"]
    assert upload(phone, scan, front, back).status_code == 409
    folder = originals / capture_id
    assert list(originals.iterdir()) == [folder]
    assert (folder / "front.jpg").read_bytes() == front
    assert (folder / "back.png").read_bytes() == back
    metadata = json.loads((folder / "capture.json").read_text())
    assert metadata["capture_id"] == capture_id
    assert metadata["images"] == [
        {
            "side": side,
            "path": f"{capture_id}/{file}",
            "sha256": hashlib.sha256(data).hexdigest(),
        }
        for side, file, data in [
            ("front", "front.jpg", front),
            ("back", "back.png", back),
        ]
    ]
    state = finished(laptop, scan)
    assert state["capture_id"] == capture_id
    assert state["stage"] == "failed"
    assert "--checkpoint" in state["message"]


def test_live_photos_and_saved_pair_are_visible_on_laptop(demo):
    app, originals, _, _ = demo
    laptop, phone = app.test_client(), app.test_client()
    scan = start_scan(laptop)
    assert b"Front card photo" in laptop.get(scan).data
    assert not laptop.get(scan + "/status").json["phone_connected"]
    assert phone.get("/capture/" + scan.rsplit("/", 1)[-1]).status_code == 200
    assert laptop.get(scan + "/status").json["phone_connected"]
    assert laptop.post(scan + "/grade").status_code == 409

    def preview(side, content):
        return phone.post(
            scan + f"/preview/{side}",
            data={"attempt": "0", "preview": (BytesIO(content), "preview.jpg")},
        )

    front = image_bytes()
    back = image_bytes("PNG")
    assert preview("front", b"invalid").status_code == 422
    assert preview("front", front).status_code == 204
    state = laptop.get(scan + "/status").json
    assert state["stage"] == "waiting"
    assert set(state["photos"]) == {"front"}
    assert laptop.get(state["photos"]["front"]).data == front
    assert preview("back", front).status_code == 204
    assert set(laptop.get(scan + "/status").json["photos"]) == {"front", "back"}
    assert laptop.post(scan + "/grade").status_code == 202
    assert phone.get(scan + "/status").json["grade_request"]
    assert not originals.exists()

    assert upload(phone, scan, front, back).status_code == 202
    state = finished(laptop, scan)
    assert state["stage"] == "failed"  # No checkpoint is configured.
    assert "model weights not found" in state["error_title"]
    assert state["grade_request"] is None
    assert laptop.get(state["photos"]["front"]).data == front
    assert laptop.get(state["photos"]["back"]).data == back
    assert preview("back", front).status_code == 409
    assert laptop.post(scan + "/grade").status_code == 202
    retried = finished(laptop, scan)
    assert retried["capture_id"] == state["capture_id"]
    assert len(list(originals.iterdir())) == 1


@pytest.mark.parametrize(
    ("invalid", "message"),
    [
        (None, "Take or choose"),
        (b"pretend image", "JPEG or PNG"),
        (b"x" * (12 * 1024**2 + 1), "12 MiB"),
        (image_bytes()[:-10], "could not be read"),
    ],
    ids=["missing", "unsupported", "oversized", "truncated"],
)
def test_pair_validation_is_side_specific(demo, invalid, message):
    app, originals, _, _ = demo
    client = app.test_client()
    scan = start_scan(client)
    response = upload(client, scan, image_bytes(), invalid)
    assert response.status_code == 422
    assert set(response.json["side_errors"]) == {"back"}
    assert message in response.json["side_errors"]["back"]
    assert client.get(scan + "/status").json["stage"] == "waiting"
    assert not originals.exists()


def test_image_dimensions_and_request_limit(demo, monkeypatch):
    app, originals, _, _ = demo
    client = app.test_client()
    scan = start_scan(client)
    monkeypatch.setattr(capture_module, "MAX_IMAGE_PIXELS", 100)
    response = upload(client, scan, image_bytes(), image_bytes("PNG"))
    assert response.status_code == 422
    assert set(response.json["side_errors"]) == {"front", "back"}
    assert "25 megapixels" in response.json["side_errors"]["front"]

    app.config["MAX_CONTENT_LENGTH"] = 100
    assert upload(client, scan, image_bytes(), image_bytes("PNG")).status_code == 413
    assert not originals.exists()


def test_shared_pipeline_retake_and_result(demo, monkeypatch):
    app, originals, outputs, checkpoint = demo
    checkpoint.write_bytes(b"checkpoint fixture")
    front, back = image_bytes(), image_bytes("PNG")

    def preprocess(*, capture_id, image_paths, output_dir, source):
        assert source == "phone_raw"
        assert output_dir == outputs / capture_id
        assert image_paths["front"].read_bytes() == front
        if image_paths["back"].suffix != ".png":
            return {"side_errors": {"back": "The card boundary was unclear."}}
        (output_dir / "rectified-front.png").write_bytes(back)
        (output_dir / "rectified-back.png").write_bytes(back)
        return {
            "rectified_paths": {
                "front": "rectified-front.png",
                "back": "rectified-back.png",
            },
            "annotations": [
                {"caption": "Front card boundary", "path": "rectified-front.png"}
            ],
        }

    def load_model(path, *, device):
        assert path.read_bytes() == b"checkpoint fixture"
        assert device == "cpu"

        def predict(front_path, back_path):
            assert front_path.name == "rectified-front.png"
            assert back_path.name == "rectified-back.png"
            return {
                "probabilities": {
                    "10": 0.1,
                    "9": 0.6,
                    "8": 0.1,
                    "7": 0.1,
                    "6_or_below": 0.1,
                },
                "criteria": ["Centering measurement available"],
                "annotations": [{"caption": "Back centering", "path": back_path}],
            }

        return predict

    monkeypatch.setattr(
        graide.preprocessing, "preprocess_capture", preprocess, raising=False
    )
    monkeypatch.setattr(graide.models, "load_paired_model", load_model, raising=False)
    laptop, phone = app.test_client(), app.test_client()
    scan = start_scan(laptop)
    assert upload(phone, scan, front, front).status_code == 202
    rejected = finished(laptop, scan)
    assert rejected["side_errors"] == {"back": "The card boundary was unclear."}
    assert upload(phone, scan, front, back, attempt=0).status_code == 409
    assert (
        upload(phone, scan, front, back, attempt=rejected["attempt"]).status_code == 202
    )
    final = finished(laptop, scan)
    assert final["stage"] == "complete"
    assert final["capture_id"] != rejected["capture_id"]
    assert len(list(originals.iterdir())) == 2
    result = final["result"]
    assert result["grade"] == "9"
    assert [item["label"] for item in result["probabilities"]] == [
        "6 or below",
        "7",
        "8",
        "9",
        "10",
    ]
    assert result["criteria"] == ["Centering measurement available"]
    assert [item["caption"] for item in result["annotations"]] == [
        "Front card boundary",
        "Back centering",
    ]
    assert phone.get(result["annotations"][1]["url"]).data == back


def test_preprocessing_requests_retake_before_checkpoint_check(demo):
    app, originals, outputs, checkpoint = demo
    client = app.test_client()
    scan = start_scan(client)
    blank = BytesIO()
    Image.new("RGB", (240, 300), "gray").save(blank, "PNG")
    front, back = image_bytes(), blank.getvalue()
    assert not checkpoint.exists()

    assert upload(client, scan, front, back, source="invalid").status_code == 422
    assert upload(client, scan, front, back).status_code == 202
    state = finished(client, scan)
    assert state["stage"] == "failed"
    assert set(state["side_errors"]) == {"back"}
    assert "retake" in state["side_errors"]["back"]
    capture_id = state["capture_id"]
    assert (originals / capture_id / "back.png").read_bytes() == back
    assert (outputs / capture_id / "rectified-front.png").is_file()
    assert upload(client, scan, front, image_bytes(), attempt=state["attempt"]).status_code == 202
    assert "model weights not found" in finished(client, scan)["error_title"]
