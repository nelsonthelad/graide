import json
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

from graide.preprocessing import HEIGHT, WIDTH, preprocess_capture
from graide.preprocessing.__main__ import main


def preprocess(tmp_path, front, back, **kwargs):
    return preprocess_capture(
        capture_id="pilot-1",
        image_paths={"front": front, "back": back},
        output_dir=tmp_path / "processed",
        **kwargs,
    )


def metadata(tmp_path):
    return json.loads((tmp_path / "processed/preprocessing.json").read_text())


def test_perspective_and_crop_coordinates(tmp_path):
    polygon = np.array([[120, 100], [410, 65], [455, 480], [108, 495]])
    image = np.zeros((555, 570, 3), dtype=np.uint8)
    cv2.fillConvexPoly(image, polygon, (90, 130, 235))
    photo = tmp_path / "phone.png"
    Image.fromarray(image).save(photo)
    original = photo.read_bytes()

    result = preprocess(tmp_path, photo, photo, physical_card_id="copy-1")
    assert set(result["rectified_paths"]) == {"front", "back"}
    info = metadata(tmp_path)
    assert info["physical_card_id"] == "copy-1"
    front = info["sides"]["front"]
    np.testing.assert_allclose(front["source_polygon"], polygon, atol=3)
    matrix = np.array(front["source_to_rectified"])
    inverse = np.array(front["rectified_to_source"])
    np.testing.assert_allclose(matrix @ inverse, np.eye(3), atol=1e-8)
    rectified = cv2.perspectiveTransform(np.float32([front["source_polygon"]]), matrix)[0]
    np.testing.assert_allclose(
        rectified, [[0, 0], [WIDTH - 1, 0], [WIDTH - 1, HEIGHT - 1], [0, HEIGHT - 1]], atol=1e-3
    )
    with Image.open(tmp_path / "processed" / front["rectified_path"]) as card:
        assert card.size == (WIDTH, HEIGHT)
        for crop in front["crops"].values():
            x, y, w, h = crop["box"]
            with Image.open(tmp_path / "processed" / crop["path"]) as saved_crop:
                np.testing.assert_array_equal(saved_crop, card.crop((x, y, x + w, y + h)))
    assert len(front["crops"]) == 8
    assert photo.read_bytes() == original


@pytest.mark.parametrize("source", ["psa_scan", "phone_slab"])
def test_slab_label_excluded_and_missing_outline_flagged(tmp_path, source):
    image = np.zeros((820, 490, 3), dtype=np.uint8)
    image[50:770, 60:430] = (120, 120, 120)
    image[100:190, 101:389] = (250, 5, 5)
    image[258:698, 89:401] = (10, 130, 235)
    photo = tmp_path / "slab.png"
    Image.fromarray(image).save(photo)
    result = preprocess(tmp_path, photo, photo, source=source)
    assert "rectified_paths" in result
    with Image.open(tmp_path / "processed/rectified-front.png") as crop:
        assert np.asarray(crop)[:, :, 0].max() < 200

    image[258:698, 89:401] = (120, 120, 120)
    bad = tmp_path / "missing.png"
    Image.fromarray(image).save(bad)
    assert set(preprocess(tmp_path, photo, bad, source=source)["side_errors"]) == {"back"}
    assert metadata(tmp_path)["sides"]["back"]["status"] == "review"


def test_manual_override_must_be_valid_and_is_reported(tmp_path):
    photo = tmp_path / "blank.png"
    Image.new("RGB", (400, 500)).save(photo)
    corners = [[50, 50], [330, 50], [330, 440], [50, 440]]
    result = preprocess(
        tmp_path, photo, photo, overrides={"front": corners, "back": corners[::-1]}
    )
    assert set(result["side_errors"]) == {"back"}
    front = metadata(tmp_path)["sides"]["front"]
    assert front["boundary_method"] == "manual"
    assert front["source_polygon"] == corners


def test_exif_orientation_preserves_stored_coordinate_mapping(tmp_path):
    upright = np.zeros((580, 500, 3), dtype=np.uint8)
    upright[80:520, 94:406] = (20, 100, 230)
    upright[80:150, 94:406] = (180, 140, 230)
    stored = Image.fromarray(upright).transpose(Image.Transpose.ROTATE_90)
    exif = stored.getexif()
    exif[274] = 6
    photo = tmp_path / "exif.jpg"
    stored.save(photo, exif=exif)
    assert "rectified_paths" in preprocess(tmp_path, photo, photo)
    front = metadata(tmp_path)["sides"]["front"]
    np.testing.assert_allclose(front["source_polygon"][0], [80, 499 - 94], atol=4)
    with Image.open(tmp_path / "processed/rectified-front.png") as card:
        assert card.getpixel((WIDTH // 2, 50))[0] > 150
        assert card.getpixel((WIDTH // 2, HEIGHT // 2))[0] < 40


def test_batch_reports_review_and_quarantine(tmp_path):
    data_root = Path(__file__).resolve().parents[1] / "data"
    assert main([
        "--manifest", str(data_root / "manifests/synthetic.v1.jsonl"),
        "--data-root", str(data_root),
        "--output-dir", str(tmp_path),
    ]) == 0
    (run,) = tmp_path.iterdir()
    summary = json.loads((run / "summary.json").read_text())
    assert summary["counts"] == {"ready": 0, "review": 3, "quarantined": 1}
    assert (run / summary["contact_sheet"]).is_file()
    capture = next(row for row in summary["captures"] if row["status"] == "review")
    info = json.loads((run / capture["metadata"]).read_text())
    assert info["capture_id"] == capture["capture_id"]
    assert info["physical_card_id"]
    assert info["printed_identity_id"]
    assert all(side["status"] == "review" for side in info["sides"].values())
