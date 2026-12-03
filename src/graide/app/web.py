from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from uuid import uuid4

import cv2
from flask import (
    Flask,
    Response,
    abort,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from werkzeug.exceptions import RequestEntityTooLarge

from .capture import (
    MAX_CARD_NAME,
    MAX_IMAGE_BYTES,
    MAX_REQUEST_BYTES,
    SIDES,
    Capture,
    card_folder_name,
    read_photo,
    save_capture,
)
from .grading import GradingError, grade_capture

STAGE_MESSAGES = {
    "waiting": "Waiting for front and back photos.",
    "saving": "Saving the original photos.",
    "saved": "Card saved. You can move on to the next card.",
    "queued": "Photos saved. Waiting to preprocess.",
    "preprocessing": "Isolating the card on both sides.",
    "grading": "Predicting the grade.",
    "complete": "Grading complete.",
    "failed": "This scan needs attention.",
}
COLLECTION_ROOT = Path("data/raw/phone_photos/collection")
ANNOTATION_MIME_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}


@dataclass
class Scan:
    stage: str = "waiting"
    attempt: int = 0
    capture: Capture | None = None
    previews: dict[str, tuple[str, bytes]] = field(default_factory=dict)
    phone_connected: bool = False
    grade_request: str | None = None
    requested_card_name: str = ""
    message: str | None = None
    error_title: str | None = None
    side_errors: dict[str, str] = field(default_factory=dict)
    result: dict | None = None

    def accepts(self, attempt: int | None) -> bool:
        return self.attempt == attempt and (
            self.stage == "waiting"
            or (self.stage == "failed" and bool(self.side_errors))
        )

    def can_request_phone_grade(self) -> bool:
        return (
            self.phone_connected
            and self.accepts(self.attempt)
            and all(
                side in self.previews
                or (self.capture is not None and side not in self.side_errors)
                for side in SIDES
            )
        )


def create_app(
    *,
    capture_root: Path | None = None,
    capture_only: bool = False,
    output_root: Path = Path("data/interim") / "demo",
    checkpoint: Path | None = None,
    lan_url: str | None = None,
    grader: Callable = grade_capture,
) -> Flask:
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=MAX_REQUEST_BYTES, MAX_FORM_PARTS=8)
    default_root = COLLECTION_ROOT if capture_only else COLLECTION_ROOT.parent
    capture_root = (capture_root or default_root).expanduser().resolve()
    output_root = output_root.resolve()
    checkpoint = checkpoint.resolve() if checkpoint else None
    scans: dict[str, Scan] = {}
    lock = Lock()
    executor = ThreadPoolExecutor(max_workers=1)
    app.extensions["grading_executor"] = executor

    def get_scan(scan_id):
        scan = scans.get(scan_id)
        if scan is None:
            abort(404)
        return scan

    def phone_url(scan_id):
        base = (lan_url or request.url_root).rstrip("/")
        return base + url_for("capture_page", scan_id=scan_id)

    @app.after_request
    def prevent_caching(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.errorhandler(RequestEntityTooLarge)
    def request_too_large(_error):
        return {"message": "Upload one image per side, up to 12 MiB each."}, 413

    @app.get("/")
    def home():
        return render_template("home.html", capture_only=capture_only)

    @app.post("/scans")
    def new_scan():
        scan_id = uuid4().hex
        with lock:
            scans[scan_id] = Scan()
        return redirect(url_for("scan_page", scan_id=scan_id), code=303)

    @app.get("/scans/<scan_id>")
    def scan_page(scan_id):
        get_scan(scan_id)
        return render_template(
            "scan.html",
            scan_id=scan_id,
            phone_url=phone_url(scan_id),
            is_phone=False,
            capture_only=capture_only,
            max_card_name=MAX_CARD_NAME,
            sides=SIDES,
            max_image_bytes=MAX_IMAGE_BYTES,
        )

    @app.get("/capture/<scan_id>")
    def capture_page(scan_id):
        with lock:
            get_scan(scan_id).phone_connected = True
        return render_template(
            "scan.html",
            scan_id=scan_id,
            is_phone=True,
            capture_only=capture_only,
            max_card_name=MAX_CARD_NAME,
            sides=SIDES,
            max_image_bytes=MAX_IMAGE_BYTES,
        )

    @app.get("/scans/<scan_id>/qr.png")
    def scan_qr(scan_id):
        get_scan(scan_id)
        modules = cv2.QRCodeEncoder_create().encode(phone_url(scan_id))
        padded = cv2.copyMakeBorder(modules, 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=255)
        image = cv2.resize(padded, None, fx=6, fy=6, interpolation=cv2.INTER_NEAREST)
        _, png = cv2.imencode(".png", image)
        return Response(png.tobytes(), mimetype="image/png")

    @app.get("/scans/<scan_id>/status")
    def scan_status(scan_id):
        with lock:
            scan = get_scan(scan_id)
            result = None
            if scan.result is not None:
                result = {
                    **scan.result,
                    "annotations": [
                        {
                            "caption": image["caption"],
                            "url": url_for("annotation", scan_id=scan_id, index=index),
                        }
                        for index, image in enumerate(scan.result["annotations"])
                    ],
                }
            photo_urls = {
                side: url_for("scan_photo", scan_id=scan_id, side=side, version=version)
                for side, (version, _) in scan.previews.items()
            }
            if scan.capture:
                for side in SIDES:
                    photo_urls.setdefault(
                        side,
                        url_for(
                            "scan_photo",
                            scan_id=scan_id,
                            side=side,
                            version=scan.capture.id,
                        ),
                    )
            return {
                "stage": scan.stage,
                "message": (scan.message if scan.stage == "failed" else None)
                or STAGE_MESSAGES[scan.stage],
                "attempt": scan.attempt,
                "capture_id": scan.capture.id if scan.capture else None,
                "saved_folder": scan.capture.images["front"].parent.name
                if capture_only and scan.capture
                else None,
                "phone_connected": scan.phone_connected,
                "grade_request": scan.grade_request,
                "requested_card_name": scan.requested_card_name,
                "phone_grade_ready": scan.can_request_phone_grade(),
                "error_title": scan.error_title,
                "photos": photo_urls,
                "side_errors": scan.side_errors,
                "result": result,
            }

    @app.post("/scans/<scan_id>/preview/<side>")
    def share_preview(scan_id, side):
        if side not in SIDES:
            abort(404)
        scan = get_scan(scan_id)
        request.max_content_length = 1024**2
        attempt = request.form.get("attempt", type=int)
        try:
            photo = read_photo(request.files.get("preview"), max_pixels=1024**2)
        except ValueError:
            return {"message": "Could not display this preview on the laptop."}, 422
        if photo.extension != ".jpg":
            return {"message": "The preview must be JPEG."}, 422
        with lock:
            if not scan.accepts(attempt):
                return {"message": "This scan has changed."}, 409
            scan.previews[side] = (uuid4().hex, photo.content)
        return "", 204

    @app.get("/scans/<scan_id>/photo/<side>/<version>")
    def scan_photo(scan_id, side, version):
        if side not in SIDES:
            abort(404)
        with lock:
            scan = get_scan(scan_id)
            preview = scan.previews.get(side)
            if preview and preview[0] == version:
                return Response(preview[1], mimetype="image/jpeg")
            capture = scan.capture
            if capture is None or capture.id != version:
                abort(404)
            path = capture.images[side]
        if not path.is_file():
            abort(404)
        return send_file(path, mimetype=ANNOTATION_MIME_TYPES[path.suffix])

    @app.get("/scans/<scan_id>/annotations/<int:index>")
    def annotation(scan_id, index):
        with lock:
            scan = get_scan(scan_id)
            if scan.result is None or index >= len(scan.result["annotations"]):
                abort(404)
            path = scan.result["annotations"][index]["path"]
        if path.suffix.lower() not in ANNOTATION_MIME_TYPES or not path.is_file():
            abort(404)
        return send_file(path, mimetype=ANNOTATION_MIME_TYPES[path.suffix.lower()])

    def run_grading(scan, capture):
        def set_stage(stage):
            with lock:
                scan.stage = stage

        try:
            set_stage("preprocessing")
            result = grader(capture, checkpoint, output_root, set_stage)
        except GradingError as error:
            with lock:
                scan.stage = "failed"
                scan.message = str(error)
                scan.error_title = error.title
                scan.side_errors = error.side_errors
                scan.attempt += 1
        except Exception:
            app.logger.exception("Grading failed for capture %s", capture.id)
            with lock:
                scan.stage = "failed"
                scan.message = (
                    "Grading stopped. Check the laptop log before starting a new scan."
                )
        else:
            with lock:
                scan.result = result
                scan.stage = "complete"

    @app.post("/scans/<scan_id>/grade")
    def request_grade(scan_id):
        card_name = request.form.get("card_name", "").strip() if capture_only else ""
        if card_name:
            try:
                card_folder_name(card_name)
            except ValueError as error:
                return {"name_error": str(error)}, 422
        with lock:
            scan = get_scan(scan_id)
            if capture_only and not scan.accepts(request.form.get("attempt", type=int)):
                return {
                    "message": "This card has changed. Check its current status."
                }, 409
            if (
                not capture_only
                and scan.stage == "failed"
                and scan.capture
                and not scan.side_errors
            ):
                scan.stage = "queued"
                scan.message = None
                scan.error_title = None
                executor.submit(run_grading, scan, scan.capture)
            elif scan.can_request_phone_grade():
                scan.grade_request = uuid4().hex
                scan.requested_card_name = card_name
            else:
                return {"message": "Wait until both photos are ready."}, 409
        return "", 202

    @app.post("/scans/<scan_id>/next")
    def next_card(scan_id):
        if not capture_only:
            abort(404)
        with lock:
            scan = get_scan(scan_id)
            if scan.stage != "saved" or scan.attempt != request.form.get(
                "attempt", type=int
            ):
                return {
                    "message": "This card has changed. Check its current status."
                }, 409
            scans[scan_id] = Scan(
                attempt=scan.attempt + 1, phone_connected=scan.phone_connected
            )
        return "", 204

    @app.post("/scans/<scan_id>/photos")
    def upload_pair(scan_id):
        scan = get_scan(scan_id)
        attempt = request.form.get("attempt", type=int)
        with lock:
            if not scan.accepts(attempt):
                return {
                    "message": "This scan has changed. Check its current status."
                }, 409

        photos, errors = {}, {}
        for side in SIDES:
            try:
                photos[side] = read_photo(request.files.get(side))
            except ValueError as error:
                errors[side] = str(error)
        if errors:
            return {"side_errors": errors}, 422
        card_name = request.form.get("card_name", "").strip() if capture_only else None
        if card_name is not None:
            try:
                card_folder_name(card_name)
            except ValueError as error:
                return {"name_error": str(error)}, 422

        with lock:
            if not scan.accepts(attempt):
                return {
                    "message": "This scan has changed. Check its current status."
                }, 409
            previous_stage = scan.stage
            scan.stage = "saving"

        try:
            capture = save_capture(capture_root, photos, card_name=card_name)
        except OSError:
            app.logger.exception("Could not save capture for scan %s", scan_id)
            with lock:
                scan.stage = previous_stage
            return {
                "message": "The laptop could not save the photos. Check disk space and retry."
            }, 500

        with lock:
            scan.capture = capture
            scan.previews.clear()
            scan.message = None
            scan.error_title = None
            scan.grade_request = None
            scan.side_errors = {}
            scan.stage = "saved" if capture_only else "queued"
        if not capture_only:
            executor.submit(run_grading, scan, capture)
        return {"capture_id": capture.id}, 202

    return app
