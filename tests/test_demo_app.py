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
from graide.app import web as web_module


def image_bytes(format="JPEG", *, color=(40, 130, 230)):
    buffer = BytesIO()
    photo = Image.new("RGB", (240, 300), (15, 15, 15))
    photo.paste(color, (40, 38, 200, 262))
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


def start_scan(client, *, debug=False):
    response = client.post("/scans", data={"debug": "1"} if debug else {})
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
    phone_path = scan.replace("/scans/", "/capture/")
    assert f'data-status="{phone_path}/status"'.encode() in phone.get(phone_path).data
    assert phone.get(phone_path + "/status").json["phone_connected"]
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
    assert phone.get(phone_path + "/status").json["grade_request"]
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


def test_phone_pairing_expires_and_recovers(demo, monkeypatch):
    app, _, _, _ = demo
    laptop, phone = app.test_client(), app.test_client()
    now = 100.0
    monkeypatch.setattr(web_module, "monotonic", lambda: now)
    scan = start_scan(laptop)
    phone_path = scan.replace("/scans/", "/capture/")
    timeout = web_module.PHONE_TIMEOUT_SECONDS

    assert phone.get(phone_path).status_code == 200
    assert not laptop.get(scan + "/status").json["phone_connected"]
    assert phone.get(phone_path + "/status").json["phone_connected"]
    for side in ("front", "back"):
        response = phone.post(
            scan + f"/preview/{side}",
            data={"attempt": "0", "preview": (BytesIO(image_bytes()), "preview.jpg")},
        )
        assert response.status_code == 204
    assert laptop.post(scan + "/grade").status_code == 202

    now += timeout - 1
    assert phone.get(phone_path + "/status").json["grade_request"]
    now += timeout - 1
    assert laptop.get(scan + "/status").json["phone_grade_ready"]
    now += 1
    disconnected = laptop.get(scan + "/status").json
    assert not disconnected["phone_connected"]
    assert not disconnected["phone_grade_ready"]
    assert not disconnected["photos"]
    assert disconnected["grade_request"] is None
    assert laptop.post(scan + "/grade").status_code == 409

    reconnected = phone.get(phone_path + "/status").json
    assert reconnected["phone_connected"]
    assert reconnected["phone_grade_ready"]
    assert reconnected["grade_request"] is None

    assert phone.get(phone_path).status_code == 200
    reloaded = phone.get(phone_path + "/status").json
    assert reloaded["phone_connected"]
    assert not reloaded["phone_grade_ready"]
    assert not reloaded["photos"]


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


@pytest.mark.parametrize("from_phone", [False, True], ids=["desktop", "phone"])
def test_duplicate_photo_is_rejected_before_saving(demo, from_phone):
    app, originals, outputs, _ = demo
    laptop, phone = app.test_client(), app.test_client()
    scan = start_scan(laptop)
    client = laptop
    if from_phone:
        phone_path = scan.replace("/scans/", "/capture/")
        assert phone.get(phone_path).status_code == 200
        assert phone.get(phone_path + "/status").json["phone_connected"]
        client = phone

    front = image_bytes()
    response = client.post(
        scan + "/photos",
        data={
            "attempt": "0",
            "front": (BytesIO(front), "front.jpg"),
            "back": (BytesIO(front), "renamed.jpg"),
        },
    )
    assert response.status_code == 422
    assert response.json["side_errors"] == {
        "back": "This is the same photo as the front. Choose a photo of the back."
    }
    state = laptop.get(scan + "/status").json
    assert state["stage"] == "waiting"
    assert state["attempt"] == 0
    assert not originals.exists()
    assert not outputs.exists()

    back = image_bytes(color=(230, 130, 40))
    accepted = upload(client, scan, front, back)
    assert accepted.status_code == 202
    capture_id = accepted.json["capture_id"]
    assert (originals / capture_id / "front.jpg").read_bytes() == front
    assert (originals / capture_id / "back.jpg").read_bytes() == back
    assert "model weights not found" in finished(laptop, scan)["error_title"]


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
                "card_stats": {
                    "centering_cap": 9,
                    "weakest_corner": 8.5,
                    "edge_whitening": 0.02,
                },
                "annotations": [{"caption": "Back centering", "path": back_path}],
            }

        return predict

    monkeypatch.setattr(
        graide.preprocessing, "preprocess_capture", preprocess, raising=False
    )
    monkeypatch.setattr(graide.models, "load_paired_model", load_model, raising=False)
    laptop, phone = app.test_client(), app.test_client()
    scan = start_scan(laptop)
    pdf_url = scan + "/results.pdf"
    assert laptop.get("/scans/unknown/results.pdf").status_code == 404
    assert laptop.get(pdf_url).status_code == 409
    assert upload(phone, scan, front, image_bytes(color=(230, 130, 40))).status_code == 202
    rejected = finished(laptop, scan)
    assert rejected["side_errors"] == {"back": "The card boundary was unclear."}
    assert upload(phone, scan, front, back, attempt=0).status_code == 409
    assert (
        upload(phone, scan, front, back, attempt=rejected["attempt"]).status_code == 202
    )
    final = finished(laptop, scan)
    assert final["stage"] == "complete"
    for client in (laptop, phone):
        pdf = client.get(pdf_url)
        assert pdf.status_code == 200
        assert pdf.mimetype == "application/pdf"
        filename = f"graide-results-{scan.rsplit('/', 1)[1]}.pdf"
        assert pdf.headers["Content-Disposition"] == f"attachment; filename={filename}"
        assert pdf.data.startswith(b"%PDF-")
        assert b"/Subtype /Image" in pdf.data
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
    assert result["card_stats"] == {
        "centering_cap": 9,
        "weakest_corner": 8.5,
        "edge_whitening": 0.02,
    }
    phone_path = scan.replace("/scans/", "/capture/")
    assert phone.get(phone_path + "/status").json["result"]["card_stats"] == result["card_stats"]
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
    replacement = image_bytes(color=(230, 130, 40))
    assert upload(client, scan, front, replacement, attempt=state["attempt"]).status_code == 202
    assert "model weights not found" in finished(client, scan)["error_title"]


def test_debug_scan_shows_validation_crop_failure_and_retake(demo, monkeypatch):
    app, _, outputs, checkpoint = demo
    checkpoint.write_bytes(b"checkpoint fixture")
    monkeypatch.setattr(
        graide.models, "load_paired_model",
        lambda *args, **kwargs: lambda front, back: {
            "probabilities": dict.fromkeys(("6_or_below", "7", "8", "9", "10"), 0.2)
        },
    )
    laptop, phone = app.test_client(), app.test_client()
    home = laptop.get("/").data
    assert b'id="debug-toggle"' not in home
    assert b'name="debug" id="debug-value" value="0"' in home
    assert b'id="debug-toggle"' not in laptop.get("/?debug=0").data
    home = laptop.get("/?debug=1").data
    assert b'id="debug-toggle" class="secondary" aria-pressed="false"' in home
    assert b'name="debug" id="debug-value" value="0"' in home
    scan = start_scan(laptop, debug=True)
    other_scan = start_scan(laptop, debug=True)
    off_scan = start_scan(laptop)
    assert b'id="debug-panel"' in laptop.get(scan).data
    assert b'type="hidden" name="debug" value="1"' in laptop.get(scan).data
    assert b'id="debug-panel"' not in laptop.get(off_scan).data
    assert laptop.get(off_scan + "/diagnostics").status_code == 404
    phone_path = scan.replace("/scans/", "/capture/")
    assert b'id="debug-panel"' not in phone.get(phone_path).data
    assert "events" not in phone.get(phone_path + "/status").json

    diagnostics = scan + "/diagnostics"
    front = image_bytes()
    assert upload(phone, scan, front, b"invalid").status_code == 422
    last_event = laptop.get(diagnostics).json["events"][-1]
    assert (last_event["step"], last_event["side"], last_event["error"]) == (
        "Photo upload", "back", True
    )
    blank = BytesIO()
    Image.new("RGB", (240, 300), "gray").save(blank, "PNG")
    assert upload(phone, scan, front, blank.getvalue()).status_code == 202
    rejected = finished(laptop, scan)
    debug = laptop.get(diagnostics).json
    assert any(event["message"] == "Phone connected." for event in debug["events"])
    last_event = debug["events"][-1]
    assert (last_event["step"], last_event["side"], last_event["error"]) == (
        "Card detection and cropping", "back", True
    )
    images = debug["images"]
    assert [item["label"] for item in images["front"]] == [
        "Original photo", "Detected boundary and crop", "Rectified card"
    ]
    assert [item["label"] for item in images["back"]] == ["Original photo", "Detector edges"]
    for side in images.values():
        for item in side:
            response = laptop.get(item["url"])
            assert response.status_code == 200
            assert response.mimetype.startswith("image/")
    previous_edge = images["back"][-1]["url"]
    assert laptop.get(previous_edge.replace(scan, other_scan, 1)).status_code == 404
    assert laptop.get(previous_edge.replace(scan, off_scan, 1)).status_code == 404
    assert laptop.get(previous_edge.replace("edges.png", "arbitrary.png")).status_code == 404

    replacement = image_bytes(color=(230, 130, 40))
    assert upload(phone, scan, front, replacement, attempt=rejected["attempt"]).status_code == 202
    final = finished(laptop, scan)
    debug = laptop.get(diagnostics).json
    assert final["stage"] == "complete"
    assert debug["complete"]
    assert all(event["attempt"] == 2 for event in debug["events"][-3:])
    assert [event["step"] for event in debug["events"][-3:]] == [
        "Model checkpoint", "Inference", "Results"
    ]
    assert final["capture_id"] in debug["images"]["back"][0]["url"]
    assert laptop.get(previous_edge).status_code == 404

    assert upload(laptop, off_scan, front, blank.getvalue()).status_code == 202
    off_capture = finished(laptop, off_scan)["capture_id"]
    assert not list((outputs / off_capture).glob("debug-*.png"))


@pytest.mark.parametrize("missing", [True, False])
def test_debug_identifies_checkpoint_failures(demo, monkeypatch, missing):
    app, _, _, checkpoint = demo
    if not missing:
        checkpoint.write_bytes(b"bad checkpoint")

        def incompatible(*args, **kwargs):
            raise ValueError("Internal reason")

        monkeypatch.setattr(graide.models, "load_paired_model", incompatible)
    client = app.test_client()
    scan = start_scan(client, debug=True)
    assert upload(client, scan, image_bytes(), image_bytes(color=(230, 130, 40))).status_code == 202
    assert finished(client, scan)["stage"] == "failed"
    debug = client.get(scan + "/diagnostics").json
    last_event = debug["events"][-1]
    assert last_event["step"] == "Model checkpoint"
    assert last_event["error"]
    expected = "--checkpoint" if missing else "could not be loaded"
    assert expected in last_event["message"]
    assert "Internal reason" not in last_event["message"]
    assert all(len(images) == 3 for images in debug["images"].values())


def test_debug_preset_runs_the_paired_model_without_uploads(demo):
    from graide.models.paired import PairedResNet18, save_checkpoint

    app, originals, outputs, checkpoint = demo
    save_checkpoint(checkpoint, PairedResNet18(weights=None), {"purpose": "test"})
    laptop = app.test_client()
    normal_scan = start_scan(laptop)
    assert laptop.post(normal_scan + "/preset", data={"attempt": "0"}).status_code == 404
    assert b"Grade preset card" not in laptop.get(normal_scan).data

    scan = start_scan(laptop, debug=True)
    phone_page = scan.replace("/scans/", "/capture/")
    assert b"Grade preset card" in laptop.get(scan).data
    assert b"Grade preset card" not in laptop.get(phone_page).data
    assert laptop.post(scan + "/preset", data={"attempt": "1"}).status_code == 409

    response = laptop.post(scan + "/preset", data={"attempt": "0"})
    assert response.status_code == 202
    assert laptop.post(scan + "/preset", data={"attempt": "0"}).status_code == 409
    final = finished(laptop, scan)
    assert final["stage"] == "complete"
    assert len(final["result"]["probabilities"]) == 5
    assert sum(row["value"] for row in final["result"]["probabilities"]) == pytest.approx(1)
    capture_id = final["capture_id"]
    assert not originals.exists()
    preset = outputs / "preset-captures" / capture_id
    assert json.loads((preset / "capture.json").read_text())["source"] == "debug_preset"
    assert (preset / "front.png").read_bytes() != (preset / "back.png").read_bytes()
    diagnostics = laptop.get(scan + "/diagnostics").json
    assert any("preset card pair" in event["message"] for event in diagnostics["events"])
    for side in ("front", "back"):
        assert (outputs / capture_id / f"rectified-{side}.png").is_file()
        assert laptop.get(diagnostics["images"][side][0]["url"]).status_code == 200


def test_identify_reads_the_card_once_for_laptop_and_phone(tmp_path, monkeypatch):
    import threading

    import graide.identify

    checkpoint = tmp_path / "paired.pt"
    checkpoint.write_bytes(b"x")
    app = create_app(
        capture_root=tmp_path / "o", output_root=tmp_path / "i", checkpoint=checkpoint
    )
    app.testing = True

    def preprocess(*, capture_id, image_paths, output_dir, source):
        (output_dir / "rectified-front.png").write_bytes(image_bytes("PNG"))
        return {
            "rectified_paths": {
                "front": "rectified-front.png",
                "back": "rectified-front.png",
            }
        }

    def load_model(path, *, device):
        return lambda f, b: {
            "probabilities": {"10": 1.0, "9": 0, "8": 0, "7": 0, "6_or_below": 0}
        }

    reads = []

    def slow_identify(front):
        reads.append(front)
        time.sleep(0.2)
        return {"name": "Riolu", "query": "Riolu 76/132"}

    monkeypatch.setattr(
        graide.preprocessing, "preprocess_capture", preprocess, raising=False
    )
    monkeypatch.setattr(graide.models, "load_paired_model", load_model, raising=False)
    monkeypatch.setattr(graide.identify, "identify", slow_identify)
    try:
        client = app.test_client()
        scan = start_scan(client)
        assert upload(client, scan, image_bytes(), image_bytes(color=(230, 130, 40))).status_code == 202
        assert finished(client, scan)["stage"] == "complete"
        answers = []
        threads = [
            threading.Thread(
                target=lambda: answers.append(app.test_client().get(scan + "/identify").json)
            )
            for _ in range(2)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert len(reads) == 1
        assert [a["card"]["query"] for a in answers] == ["Riolu 76/132"] * 2
    finally:
        app.extensions["grading_executor"].shutdown()
