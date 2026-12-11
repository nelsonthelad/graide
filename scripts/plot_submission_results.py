"""Regenerate public submission figures from the local manifest and checkpoints."""

import json
from collections import Counter
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from graide.config import GRADE_CLASSES
from graide.features.model import constant_baselines

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/results"
TRAINED = ROOT / "models/trained"
MANIFEST = ROOT / "data/manifests/psa_pilot.v1.jsonl"
GREEN = "#146356"
BLUE = "#3e6594"
RED = "#ad2948"
INK = "#253345"


def save(fig, name):
    fig.savefig(OUT / f"{name}.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def score_plot(names, series, xlabel, upper, filename):
    fig, ax = plt.subplots(figsize=(7, 2.8), layout="constrained")
    positions = np.arange(len(names))
    offsets = np.linspace(-0.15, 0.15, len(series)) if len(series) > 1 else [0]
    for (label, values, color, fmt), offset in zip(series, offsets, strict=True):
        bars = ax.barh(
            positions + offset, values, height=0.28, color=color, label=label
        )
        ax.bar_label(bars, labels=[format(v, fmt) for v in values], padding=5)
    ax.set(yticks=positions, yticklabels=names, xlabel=xlabel, xlim=(0, upper))
    ax.invert_yaxis()
    if len(series) > 1:
        ax.legend(loc="lower right", frameon=False)
    save(fig, filename)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "text.color": INK,
            "axes.labelcolor": INK,
            "xtick.color": INK,
            "ytick.color": INK,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )
    rows = [
        json.loads(line) for line in MANIFEST.read_text(encoding="utf-8").splitlines()
    ]
    counts = Counter(
        r["psa_class"] for r in rows if r["record_type"] == "physical_card"
    )
    truth = np.repeat(np.arange(len(GRADE_CLASSES)), [counts[c] for c in GRADE_CLASSES])
    baselines = constant_baselines(truth)
    ridge = joblib.load(TRAINED / "grade-v3.joblib")
    forest = joblib.load(TRAINED / "forest-v1.joblib")
    paired = json.loads((TRAINED / "resnet18-pilot-v1/training.json").read_text())
    assert len(truth) == ridge["cards"]

    fig, ax = plt.subplots(figsize=(6.3, 3.2), layout="constrained")
    bars = ax.bar(
        ["6 or below", "7", "8", "9", "10"],
        [counts[c] for c in GRADE_CLASSES],
        color=GREEN,
    )
    ax.bar_label(bars, padding=3)
    ax.set(xlabel="PSA grade bin", ylabel="Physical cards", ylim=(0, 72))
    save(fig, "grade-distribution")

    names = ["Always PSA 10", "Always PSA 9", "Corner ridge"]
    scores = [*baselines.values(), ridge["cross_validation"]]
    score_plot(
        names,
        [
            ("Exact", [100 * row["exact_accuracy"] for row in scores], BLUE, ".1f"),
            (
                "Within one bin",
                [100 * row["within_one_bin_accuracy"] for row in scores],
                GREEN,
                ".1f",
            ),
        ],
        "Accuracy (%)",
        100,
        "accuracy",
    )
    score_plot(
        names,
        [("Bin MAE", [row["bin_mae"] for row in scores], GREEN, ".3f")],
        "Mean absolute error (grade bins)",
        1.6,
        "mean-absolute-error",
    )

    fig, ax = plt.subplots(figsize=(6.5, 3.4), layout="constrained")
    epochs = [row["epoch"] for row in paired["history"]]
    for key, label, color in (
        ("train_loss", "Training (weighted)", BLUE),
        ("validation_loss", "Validation (unweighted)", RED),
    ):
        ax.plot(
            epochs,
            [row[key] for row in paired["history"]],
            label=label,
            color=color,
            marker="o",
            ms=3,
        )
    ax.axvline(
        paired["best_epoch"], color=GREEN, linestyle="--", label="Selected epoch"
    )
    ax.set(
        xlabel="Epoch",
        ylabel="Cross-entropy loss",
        xticks=[1, 3, 6, 9, 12, 15],
        ylim=(0, 3),
    )
    ax.legend(frameon=False)
    save(fig, "paired-resnet18-loss")

    summary = {
        "grade_v3_manifest": {
            "physical_cards": len(truth),
            "scan_images": sum(
                len(r["images"]) for r in rows if r.get("source") == "psa_scan"
            ),
            "grade_bin_counts": {c: counts[c] for c in GRADE_CLASSES},
            "printed_identities": sum(
                r["record_type"] == "printed_identity" for r in rows
            ),
            "artwork_groups": len(
                {
                    r["artwork_group_id"]
                    for r in rows
                    if r["record_type"] == "printed_identity"
                }
            ),
            "set_codes": len(
                {r["set_code"] for r in rows if r["record_type"] == "printed_identity"}
            ),
            "constant_baselines_recomputed_from_labels": baselines,
        },
        "cross_validation_extracted_from_bundles": {
            "grade-v3": {"cards": ridge["cards"], **ridge["cross_validation"]},
            "forest-v1": {"cards": forest["cards"], **forest["cross_validation"]},
        },
        "paired_resnet18": {
            "best_epoch": paired["best_epoch"],
            "history": paired["history"],
        },
    }
    (OUT / "verified-summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
