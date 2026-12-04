"""Fit and evaluate the training-derived majority-class baseline."""

from ..config import GRADE_CLASSES
from .metrics import (
    DISTANCE_BINS,
    DISTANCE_NOTE,
    label_counts,
    score_predictions,
    unavailable_scores,
)
from .splits import COHORTS


def evaluate_majority(split: dict) -> tuple[dict, dict]:
    """Return baseline summary and prediction cohorts from a verified split artifact."""
    training = split["samples"]["train"]
    counts = label_counts(sample["psa_class"] for sample in training)
    majority = max(GRADE_CLASSES, key=counts.__getitem__) if training else None
    probabilities = (
        [count / len(training) for count in counts.values()] if training else None
    )
    predictions = {}
    scores = {}
    for cohort in COHORTS:
        if cohort == "train":
            continue
        truth = {
            sample["sample_id"]: sample["psa_class"]
            for sample in split["samples"][cohort]
        }
        cohort_predictions = (
            [
                {"sample_id": sample_id, "probabilities": probabilities.copy()}
                for sample_id in truth
            ]
            if probabilities is not None
            else []
        )
        predictions[cohort] = cohort_predictions
        if probabilities is None and truth:
            scores[cohort] = unavailable_scores(truth, "No eligible training samples.")
        else:
            scores[cohort] = score_predictions(truth, cohort_predictions)

    summary = {
        "class_order": list(GRADE_CLASSES),
        "distance_bins": list(DISTANCE_BINS),
        "distance_note": DISTANCE_NOTE,
        "training_support": len(training),
        "training_class_counts": counts,
        "majority_class": majority,
        "training_probabilities": probabilities,
        "metrics": scores,
        "split_limitations": split["coverage"]["limitations"],
    }
    return summary, predictions
