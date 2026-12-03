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
    Image.new("RGB", (32, 40), (10, 90, 190)).save(buffer, format)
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


def upload(client, scan, front=None, back=None, attempt=0, card_name=None):
    data = {"attempt": str(attempt)}
    if card_name is not None:
        data["card_name"] = card_name
    for side, image in {"front": front, "back": back}.items():
        if image is not None:
            data[side] = (BytesIO(image), "photo.txt", "text/plain")
    return client.post(scan + "/photos", data=data)


def test_capture_only_saves_named_pairs_and_advances_both_devices(tmp_path):
    def grade(*args):
        pytest.fail("Capture-only upload must not call the grader")

    app = create_app(capture_only=True, capture_root=tmp_path, grader=grade)
    laptop, phone = app.test_client(), app.test_client()
    assert b"Start collecting" in laptop.get("/").data
    scan = start_scan(laptop)
    phone_url = "/capture/" + scan.rsplit("/", 1)[-1]
    assert phone.get(phone_url).status_code == 200
    front, back = image_bytes(), image_bytes("PNG")
    status = scan + "/status"
    next_url = scan + "/next"

    assert laptop.post(next_url, data={"attempt": "0"}).status_code == 409
    assert upload(phone, scan, front, back).json == {"name_error": "Enter a card name."}
    assert upload(phone, scan, front, back, card_name="...").status_code == 422
    assert not list(tmp_path.iterdir())

    name = "Pikachu 025/165"
    posted = upload(phone, scan, front, back, card_name=name)
    assert posted.status_code == 202
    saved = laptop.get(status).json
    assert saved["stage"] == "saved"
    assert saved["result"] is None
    assert saved["saved_folder"] == "Pikachu 025-165"
    folder = tmp_path / saved["saved_folder"]
    assert (folder / "front.jpg").read_bytes() == front
    assert (folder / "back.png").read_bytes() == back
    assert json.loads((folder / "capture.json").read_text())["card_name"] == name
    assert upload(phone, scan, front, back, card_name=name).status_code == 409

    assert phone.post(next_url, data={"attempt": "0"}).status_code == 204
    waiting = laptop.get(status).json
    assert waiting["stage"] == "waiting"
    assert waiting["attempt"] == 1
    assert waiting["phone_connected"]
    assert not waiting["photos"]
    assert upload(phone, scan, front, back, card_name=name).status_code == 409

    for side in ("front", "back"):
        assert (
            phone.post(
                scan + f"/preview/{side}",
                data={"attempt": "1", "preview": (BytesIO(front), "preview.jpg")},
            ).status_code
            == 204
        )
    assert (
        laptop.post(
            scan + "/grade", data={"attempt": "1", "card_name": name}
        ).status_code
        == 202
    )
    relay = phone.get(status).json
    assert relay["requested_card_name"] == name
    assert relay["grade_request"]
    assert (
        upload(phone, scan, back, front, attempt=1, card_name=name).status_code == 202
    )
    second = laptop.get(status).json
    assert second["saved_folder"] == "Pikachu 025-165 (2)"
    assert (tmp_path / second["saved_folder"] / "front.png").read_bytes() == back
    assert (folder / "front.jpg").read_bytes() == front
    assert laptop.post(next_url, data={"attempt": "0"}).status_code == 409
    assert laptop.post(next_url, data={"attempt": "1"}).status_code == 204
    assert phone.get(status).json["attempt"] == 2
    assert phone.get(phone_url).status_code == 200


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

    def preprocess(*, capture_id, image_paths, output_dir):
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
