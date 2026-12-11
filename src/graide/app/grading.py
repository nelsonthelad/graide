from collections.abc import Callable
from importlib import import_module
from math import isclose, isfinite
from pathlib import Path

from .. import preprocessing
from ..config import GRADE_CLASSES
from ..features.corners import CornerModelError
from .capture import SIDES, Capture

GRADE_LABELS = ("6 or below", "7", "8", "9", "10")


class GradingError(Exception):
    def __init__(
        self,
        message: str,
        side_errors: dict[str, str] | None = None,
        *,
        title: str | None = None,
    ):
        super().__init__(message)
        self.side_errors = side_errors or {}
        self.title = title


def _shared_function(module_name: str, name: str, message: str):
    try:
        module = import_module(module_name)
    except ModuleNotFoundError as error:
        if error.name != module_name:
            raise
        raise GradingError(message) from error
    function = getattr(module, name, None)
    if not callable(function):
        raise GradingError(message)
    return function


def _output_path(path: str | Path, output_dir: Path) -> Path:
    path = Path(path)
    if not path.is_absolute():
        path = output_dir / path
    path = path.resolve()
    if not path.is_relative_to(output_dir) or not path.is_file():
        raise ValueError(
            "Pipeline output must be a file inside the capture output directory."
        )
    return path


def grade_capture(
    capture: Capture,
    checkpoint: Path | None,
    output_root: Path,
    set_stage: Callable[[str], None],
) -> dict:
    output_dir = (output_root / capture.id).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    prepared = preprocessing.preprocess_capture(
        capture_id=capture.id,
        image_paths=capture.images,
        output_dir=output_dir,
        source=capture.source,
        **({"debug": True} if capture.debug else {}),
    )
    if side_errors := prepared.get("side_errors"):
        raise GradingError(
            "Retake the marked photo and submit the pair again.", side_errors
        )
    rectified = {
        side: _output_path(prepared["rectified_paths"][side], output_dir)
        for side in SIDES
    }

    set_stage("checkpoint")
    if checkpoint is None or not checkpoint.is_file():
        raise GradingError(
            "Start GrAIde with --checkpoint and the path to a saved model (.pt or .joblib).",
            title="Grading unavailable: model weights not found",
        )

    try:
        if checkpoint.suffix == ".joblib":
            # Grade model: corner features and PSA's centering rules, with an evidence image.
            load_model = _shared_function(
                "graide.features.model",
                "load_grade_model",
                "Measurement grading is unavailable. Install the shared GrAIde pipeline.",
            )
        else:
            load_model = _shared_function(
                "graide.models",
                "load_paired_model",
                "Paired inference is unavailable. Install the shared GrAIde model pipeline.",
            )
        predict = load_model(checkpoint, device="cpu")
    except ModuleNotFoundError as exc:
        if exc.name not in {"torch", "torchvision"}:
            raise
        raise GradingError("Install GrAIde with the CPU extra to load the model.") from exc
    except (OSError, RuntimeError, ValueError) as exc:
        raise GradingError(
            "The checkpoint could not be loaded. Check that it is a saved GrAIde model."
        ) from exc
    set_stage("grading")
    try:
        prediction = predict(rectified["front"], rectified["back"])
    except CornerModelError as exc:
        raise GradingError(str(exc), title="Feature extractor unavailable") from exc
    probabilities = prediction["probabilities"]
    values = [float(probabilities[key]) for key in GRADE_CLASSES]
    if any(
        not isfinite(value) or not 0 <= value <= 1 for value in values
    ) or not isclose(sum(values), 1.0, abs_tol=1e-5):
        raise GradingError(
            "The model returned invalid probabilities. Check the paired checkpoint."
        )

    annotations = [*prepared.get("annotations", []), *prediction.get("annotations", [])]
    return {
        "grade": GRADE_LABELS[max(range(len(values)), key=values.__getitem__)],
        "probabilities": [
            {"label": label, "value": value}
            for label, value in zip(GRADE_LABELS, values, strict=True)
        ],
        "card_stats": prediction.get("card_stats", {}),
        "criteria": [*prepared.get("criteria", []), *prediction.get("criteria", [])],
        "annotations": [
            {
                "caption": image["caption"],
                "path": _output_path(image["path"], output_dir),
            }
            for image in annotations
        ],
    }
