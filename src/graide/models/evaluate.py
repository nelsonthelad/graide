"""Score a selected checkpoint against the training-derived majority comparator."""

import hashlib
from pathlib import Path

import torch

from ..config import GRADE_CLASSES
from ..evaluation.artifacts import json_bytes, publish
from ..evaluation.baseline import evaluate_majority
from ..evaluation.metrics import DISTANCE_BINS, DISTANCE_NOTE, score_predictions
from .data import PreparedDataset
from .paired import predict_pair, read_checkpoint


def evaluate(
    dataset: PreparedDataset, checkpoint: Path, output: Path, device: str
) -> None:
    """Evaluate held-out cohorts only and publish predictions for both models."""
    if device == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA is unavailable in this runtime")
    with checkpoint.open("rb") as stream:
        checkpoint_hash = hashlib.file_digest(stream, "sha256").hexdigest()
        stream.seek(0)
        model, training = read_checkpoint(stream, device)
    if training.get("fingerprints") != dataset.fingerprint:
        raise ValueError(
            "Checkpoint was selected against different manifest, split, or preprocessing inputs"
        )

    eligible_samples = {}
    scores = {}
    predictions = {}
    for cohort, members in dataset.samples.items():
        eligible_samples[cohort] = [
            {"sample_id": sample.sample_id, "psa_class": sample.psa_class}
            for sample in members
        ]
        if cohort == "train":
            continue
        rows = []
        truth = {}
        for sample in members:
            rows.append(
                {
                    "sample_id": sample.sample_id,
                    "probabilities": predict_pair(
                        model, sample.front, sample.back, device
                    ),
                }
            )
            truth[sample.sample_id] = sample.psa_class
        predictions[cohort] = rows
        scores[cohort] = score_predictions(truth, rows)

    majority, majority_predictions = evaluate_majority(
        {**dataset.split, "samples": eligible_samples}
    )
    metadata = {
        "schema_version": 1,
        **dataset.fingerprint,
        "class_order": list(GRADE_CLASSES),
    }
    output.mkdir(parents=True, exist_ok=False)
    for name, rows in (("resnet18", predictions), ("majority", majority_predictions)):
        publish(
            output / f"{name}-predictions.json",
            json_bytes({**metadata, "cohorts": rows}),
        )
    report = {
        **metadata,
        "checkpoint_sha256": checkpoint_hash,
        "checkpoint_epoch": training["epoch"],
        "checkpoint_initialization": training["configuration"]["initialization"],
        "checkpoint_validation_loss": training["validation_loss"],
        "support": dataset.support(),
        "distance_bins": list(DISTANCE_BINS),
        "distance_note": DISTANCE_NOTE,
        "split_limitations": dataset.split["coverage"]["limitations"],
        "resnet18_metrics": scores,
        "majority": majority,
    }
    publish(output / "evaluation.json", json_bytes(report))
