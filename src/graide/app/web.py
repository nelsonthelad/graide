from collections import deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path
from threading import Lock
from time import monotonic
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
    MAX_IMAGE_BYTES,
    MAX_REQUEST_BYTES,
    SIDES,
    Capture,
    preset_card_photos,
    read_photo,
    save_capture,
)
from .grading import GradingError, grade_capture
from .report import grade_report

STAGE_MESSAGES = {
    "waiting": "Waiting for front and back photos.",
    "saving": "Saving the original photos.",
    "queued": "Photos saved. Waiting to preprocess.",
    "preprocessing": "Isolating the card on both sides.",
    "checkpoint": "Loading the grading checkpoint.",
    "grading": "Evaluating the card. The first grade may download ResNet-18 weights.",
    "complete": "Grading complete.",
    "failed": "This scan needs attention.",
}
ANNOTATION_MIME_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}
PHONE_TIMEOUT_SECONDS = 8
DEBUG_STEPS = {
    "pairing": "Phone pairing",
    "upload": "Photo upload",
    "saving": "Save originals",
    "queued": "Grading queue",
    "preprocessing": "Card detection and cropping",
    "checkpoint": "Model checkpoint",
    "grading": "Inference",
    "complete": "Results",
}
DEBUG_IMAGES = {
    "boundary": ("Detected boundary and crop", "review-{side}-outline.png"),
    "rectified": ("Rectified card", "rectified-{side}.png"),
    "edges": ("Detector edges", "debug-{side}.edges.png"),
    "tray": ("Tray detector input", "debug-{side}.tray.png"),
}


@dataclass
class Scan:
    stage: str = "waiting"
    attempt: int = 0
    capture: Capture | None = None
    previews: dict[str, tuple[str, bytes]] = field(default_factory=dict)
    phone_seen_at: float | None = None
    grade_request: str | None = None
    message: str | None = None
    error_title: str | None = None
    side_errors: dict[str, str] = field(default_factory=dict)
    result: dict | None = None
    debug: bool = False
    debug_events: deque[dict] = field(default_factory=lambda: deque(maxlen=40))

    def record(self, step: str, message: str, *, error=False, side=None):
        if self.debug:
            self.debug_events.append({
                "step": DEBUG_STEPS[step],
                "message": message,
                "error": error,
                "side": side,
                "attempt": self.attempt + 1,
            })

    def accepts(self, attempt: int | None) -> bool:
        return self.attempt == attempt and (
            self.stage == "waiting"
            or (self.stage == "failed" and bool(self.side_errors))
        )

    @property
    def phone_connected(self) -> bool:
        return (
            self.phone_seen_at is not None
            and monotonic() - self.phone_seen_at < PHONE_TIMEOUT_SECONDS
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
    capture_root: Path = Path("data/raw/phone_photos"),
    output_root: Path = Path("data/interim") / "demo",
    checkpoint: Path | None = None,
    lan_url: str | None = None,
    grader: Callable = grade_capture,
) -> Flask:
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=MAX_REQUEST_BYTES, MAX_FORM_PARTS=8)
    capture_root = capture_root.resolve()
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
        message = "Upload one image per side, up to 12 MiB each."
        if request.endpoint in {"upload_pair", "share_preview"}:
            with lock:
                scan = get_scan(request.view_args["scan_id"])
                preview = request.endpoint == "share_preview"
                scan.record(
                    "pairing" if preview else "upload",
                    "The photo preview exceeded the upload limit." if preview else message,
                    error=True,
                    side=request.view_args.get("side"),
                )
        return {"message": message}, 413

    @app.get("/")
    def home():
        return render_template("home.html")

    @app.post("/scans")
    def new_scan():
        scan_id = uuid4().hex
        with lock:
            scan = Scan(debug=request.form.get("debug") == "1")
            scan.record("pairing", "Waiting for the phone or a desktop upload.")
            scans[scan_id] = scan
        return redirect(url_for("scan_page", scan_id=scan_id), code=303)

    @app.get("/scans/<scan_id>")
    def scan_page(scan_id):
        scan = get_scan(scan_id)
        return render_template(
            "scan.html",
            scan_id=scan_id,
            phone_url=phone_url(scan_id),
            is_phone=False,
            sides=SIDES,
            max_image_bytes=MAX_IMAGE_BYTES,
            debug=scan.debug,
        )

    @app.get("/capture/<scan_id>")
    def capture_page(scan_id):
        with lock:
            scan = get_scan(scan_id)
            if scan.accepts(scan.attempt):
                scan.previews.clear()
                scan.grade_request = None
        return render_template(
            "scan.html",
            scan_id=scan_id,
            is_phone=True,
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

    @app.get("/capture/<scan_id>/status")
    def phone_scan_status(scan_id):
        return scan_status(scan_id, from_phone=True)

    @app.get("/scans/<scan_id>/status")
    def scan_status(scan_id, *, from_phone=False):
        with lock:
            scan = get_scan(scan_id)
            if from_phone:
                if not scan.phone_connected:
                    scan.grade_request = None
                    scan.record("pairing", "Phone connected.")
                scan.phone_seen_at = monotonic()
            phone_connected = scan.phone_connected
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
            } if phone_connected else {}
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
                "phone_connected": phone_connected,
                "grade_request": scan.grade_request if phone_connected else None,
                "phone_grade_ready": scan.can_request_phone_grade(),
                "error_title": scan.error_title,
                "photos": photo_urls,
                "side_errors": scan.side_errors,
                "result": result,
            }

    def debug_image_path(capture, side, kind):
        directory = output_root / capture.id
        path = (directory / DEBUG_IMAGES[kind][1].format(side=side)).resolve()
        if path.is_relative_to(directory) and path.is_file():
            return path

    @app.get("/scans/<scan_id>/diagnostics")
    def scan_diagnostics(scan_id):
        with lock:
            scan = get_scan(scan_id)
            if not scan.debug:
                abort(404)
            capture = scan.capture
            events = list(scan.debug_events)
            complete = scan.stage == "complete"
            show_artifacts = scan.stage not in {"queued", "preprocessing"}
        images = {side: [] for side in SIDES}
        if capture is not None:
            for side in SIDES:
                images[side].append({
                    "label": "Original photo",
                    "url": url_for("scan_photo", scan_id=scan_id, side=side, version=capture.id),
                })
                if show_artifacts:
                    for kind, (label, _) in DEBUG_IMAGES.items():
                        if debug_image_path(capture, side, kind):
                            images[side].append({
                                "label": label,
                                "url": url_for(
                                    "scan_debug_image", scan_id=scan_id, version=capture.id,
                                    side=side, kind=kind,
                                ),
                            })
        return {"events": events, "images": images, "complete": complete}

    @app.get("/scans/<scan_id>/diagnostics/<version>/<side>/<kind>.png")
    def scan_debug_image(scan_id, version, side, kind):
        if side not in SIDES or kind not in DEBUG_IMAGES:
            abort(404)
        with lock:
            scan = get_scan(scan_id)
            capture = scan.capture
            if not scan.debug or capture is None or capture.id != version:
                abort(404)
            if scan.stage in {"queued", "preprocessing"}:
                abort(404)
            path = debug_image_path(capture, side, kind)
        if path is None:
            abort(404)
        return send_file(path, mimetype="image/png")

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
            message = "Could not display this preview on the laptop."
            with lock:
                scan.record("pairing", message, error=True, side=side)
            return {"message": message}, 422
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

    @app.get("/scans/<scan_id>/results.pdf")
    def download_results(scan_id):
        with lock:
            scan = get_scan(scan_id)
            result = scan.result
            if scan.stage != "complete" or result is None:
                return {"message": "Grade the card first."}, 409
        return send_file(
            grade_report(result),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=f"graide-results-{scan_id}.pdf",
        )

    @app.post("/scans/<scan_id>/prices")
    def card_prices(scan_id):
        """Raw price and PSA prices around the predicted grade for the card typed in."""
        with lock:
            scan = get_scan(scan_id)
            if scan.result is None:
                return {"message": "Grade the card first."}, 409
            grade = scan.result["grade"]
            probabilities = {row["label"]: row["value"] for row in scan.result["probabilities"]}
        query = str((request.get_json(silent=True) or {}).get("card", ""))[:120]
        from ..pricing import PriceError, price_summary

        try:
            prices, others = price_client().lookup(query)
        except PriceError as exc:
            return {"message": str(exc)}, 422
        return price_summary(prices, grade, probabilities, others)

    @app.get("/scans/<scan_id>/identify")
    def identify_card(scan_id):
        """Read the card's name and number from its flattened front (slow; run after grading)."""
        with lock:
            scan = get_scan(scan_id)
            if scan.result is None or scan.capture is None:
                return {"message": "Grade the card first."}, 409
            capture_id = scan.capture.id
            # The laptop and the phone both ask once results show; read the card only once.
            guess = app.extensions.setdefault("card_guesses", {}).setdefault(
                capture_id, {"lock": Lock()}
            )
        with guess["lock"]:
            if "card" not in guess:
                from ..identify import identify

                front = next(iter(sorted((output_root / capture_id).glob("rectified-front.*"))), None)
                guess["card"] = identify(front) if front else None
        return {"card": guess["card"]}

    def price_client():
        if "price_client" not in app.extensions:
            from ..pricing import PriceClient

            app.extensions["price_client"] = PriceClient()
        return app.extensions["price_client"]

    def run_grading(scan, capture):
        def set_stage(stage):
            with lock:
                scan.stage = stage
                scan.record(stage, STAGE_MESSAGES[stage])

        try:
            set_stage("preprocessing")
            result = grader(capture, checkpoint, output_root, set_stage)
        except GradingError as error:
            with lock:
                if error.side_errors:
                    for side, message in error.side_errors.items():
                        scan.record(scan.stage, message, error=True, side=side)
                else:
                    scan.record(scan.stage, str(error), error=True)
                scan.stage = "failed"
                scan.message = str(error)
                scan.error_title = error.title
                scan.side_errors = error.side_errors
                scan.attempt += 1
        except Exception:
            app.logger.exception("Grading failed for capture %s", capture.id)
            with lock:
                scan.record(scan.stage, "Grading stopped. Check the laptop log.", error=True)
                scan.stage = "failed"
                scan.message = (
                    "Grading stopped. Check the laptop log before starting a new scan."
                )
        else:
            with lock:
                scan.result = result
                scan.stage = "complete"
                scan.record("complete", STAGE_MESSAGES["complete"])

    @app.post("/scans/<scan_id>/grade")
    def request_grade(scan_id):
        with lock:
            scan = get_scan(scan_id)
            if scan.stage == "failed" and scan.capture and not scan.side_errors:
                scan.stage = "queued"
                scan.message = None
                scan.error_title = None
                scan.record("queued", "Retrying grading with the saved photos.")
                executor.submit(run_grading, scan, scan.capture)
            elif scan.can_request_phone_grade():
                scan.grade_request = uuid4().hex
                scan.record("upload", "Requested the original photos from the phone.")
            else:
                return {"message": "Wait until both sides are ready to grade."}, 409
        return "", 202

    @app.post("/scans/<scan_id>/photos")
    def upload_pair(scan_id):
        scan = get_scan(scan_id)
        attempt = request.form.get("attempt", type=int)
        with lock:
            if not scan.accepts(attempt):
                return {
                    "message": "This scan has changed. Check its current status."
                }, 409
            scan.record("upload", "Validating the submitted front and back photos.")

        source = request.form.get("source", "phone_raw")
        if source not in {"phone_raw", "phone_slab"}:
            message = "Choose whether the card is raw or in a PSA slab."
            with lock:
                scan.record("upload", message, error=True)
            return {"message": message}, 422

        photos, errors = {}, {}
        for side in SIDES:
            try:
                photos[side] = read_photo(request.files.get(side))
            except ValueError as error:
                errors[side] = str(error)
        if not errors and photos["front"].content == photos["back"].content:
            errors["back"] = "This is the same photo as the front. Choose a photo of the back."
        if errors:
            with lock:
                for side, message in errors.items():
                    scan.record("upload", message, error=True, side=side)
            return {"side_errors": errors}, 422
        return queue_capture(scan_id, scan, attempt, photos, source=source)

    @app.post("/scans/<scan_id>/preset")
    def use_preset_card(scan_id):
        scan = get_scan(scan_id)
        if not scan.debug:
            abort(404)
        attempt = request.form.get("attempt", type=int)
        return queue_capture(scan_id, scan, attempt, preset_card_photos(), preset=True)

    def queue_capture(scan_id, scan, attempt, photos, *, source="phone_raw", preset=False):
        with lock:
            if not scan.accepts(attempt):
                return {
                    "message": "This scan has changed. Check its current status."
                }, 409
            previous_stage = scan.stage
            scan.stage = "saving"
            if preset:
                scan.record("upload", "Using the synthetic preset card pair.")
            scan.record("saving", STAGE_MESSAGES["saving"])

        try:
            if preset:
                capture = save_capture(
                    output_root / "preset-captures", photos,
                    source=source, provenance="debug_preset",
                )
            else:
                capture = save_capture(capture_root, photos, source=source)
        except OSError:
            app.logger.exception("Could not save capture for scan %s", scan_id)
            with lock:
                scan.stage = previous_stage
                scan.record("saving", "The laptop could not save the photos. Check disk space.", error=True)
            return {
                "message": "The laptop could not save the photos. Check disk space and retry."
            }, 500

        if scan.debug:
            capture = replace(capture, debug=True)
        with lock:
            scan.capture = capture
            scan.previews.clear()
            scan.message = None
            scan.error_title = None
            scan.grade_request = None
            scan.side_errors = {}
            scan.stage = "queued"
            scan.record("queued", STAGE_MESSAGES["queued"])
        executor.submit(run_grading, scan, capture)
        return {"capture_id": capture.id}, 202

    return app
