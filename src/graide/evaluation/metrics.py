"""Prediction scoring in the shared five-class PSA grade order."""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from math import isclose

from ..config import GRADE_CLASSES

DISTANCE_BINS = (6, 7, 8, 9, 10)
CLASS_INDEX = {label: index for index, label in enumerate(GRADE_CLASSES)}
DISTANCE_NOTE = (
    "Distance metrics use grade bins 6–10. Mapping 6_or_below to 6 makes "
    "within-one-bin accuracy and MAE approximate relative to actual PSA grades."
)


def label_counts(labels: Iterable[str]) -> dict[str, int]:
    counts = Counter(labels)
    unknown = counts.keys() - CLASS_INDEX.keys()
    if unknown:
        raise ValueError(
            f"Unknown grade classes: {', '.join(sorted(map(repr, unknown)))}"
        )
    return {label: counts[label] for label in GRADE_CLASSES}


def unavailable_scores(truth: Mapping[str, str], reason: str) -> dict:
    return {
        "status": "unavailable",
        "reason": reason,
        "support": len(truth),
        "class_counts": label_counts(truth.values()),
        "exact_accuracy": None,
        "within_one_bin_accuracy": None,
        "bin_mae": None,
        "confusion_matrix": None,
    }


def score_predictions(
    truth: Mapping[str, str],
    predictions: Iterable[Mapping],
    *,
    class_order: Sequence[str] = GRADE_CLASSES,
) -> dict:
    """Score prediction records by sample ID, with confusion rows true and columns predicted.

    Each record supplies a unique sample_id and a JSON-style probabilities list in
    GRADE_CLASSES order. File or iterable order does not affect alignment.
    """
    if tuple(class_order) != GRADE_CLASSES:
        raise ValueError(f"Prediction class order must be {GRADE_CLASSES}")
    support = label_counts(truth.values())
    seen = set()
    size = len(GRADE_CLASSES)
    confusion = [[0] * size for _ in range(size)]
    for record in predictions:
        if not isinstance(record, Mapping):
            raise ValueError("Each prediction must be an object")
        sample_id = record.get("sample_id")
        if not isinstance(sample_id, str) or sample_id not in truth:
            raise ValueError(f"Unexpected prediction sample ID {sample_id!r}")
        if sample_id in seen:
            raise ValueError(f"Duplicate prediction for sample {sample_id!r}")
        probabilities = record.get("probabilities")
        if (
            not isinstance(probabilities, (list, tuple))
            or len(probabilities) != size
            or any(
                type(p) not in (int, float) or not 0 <= p <= 1 for p in probabilities
            )
            or not isclose(sum(probabilities), 1, rel_tol=0, abs_tol=1e-6)
        ):
            raise ValueError(
                f"Invalid probability vector for sample {sample_id!r} in {GRADE_CLASSES} order"
            )
        predicted = max(range(size), key=probabilities.__getitem__)
        confusion[CLASS_INDEX[truth[sample_id]]][predicted] += 1
        seen.add(sample_id)
    missing = truth.keys() - seen
    if missing:
        raise ValueError(
            f"Missing predictions for samples {', '.join(sorted(missing))}"
        )
    if not truth:
        return unavailable_scores(truth, "No samples in cohort.")

    exact = within_one = distance_total = 0
    for i, row in enumerate(confusion):
        exact += row[i]
        for j, count in enumerate(row):
            distance = abs(DISTANCE_BINS[i] - DISTANCE_BINS[j])
            within_one += count if distance <= 1 else 0
            distance_total += distance * count
    return {
        "status": "available",
        "support": len(truth),
        "class_counts": support,
        "exact_accuracy": exact / len(truth),
        "within_one_bin_accuracy": within_one / len(truth),
        "bin_mae": distance_total / len(truth),
        "confusion_matrix": confusion,
    }
