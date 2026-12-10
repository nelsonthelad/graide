"""Random forest on card measurements, with grouped cross-validation.

Train on every ready pair in a preprocessing run:

    python -m graide.features train \
        --manifest data/manifests/psa_pilot.v1.jsonl \
        --preprocessing-summary data/interim/<run>/summary.json \
        --output models/trained/forest-v1.joblib \
        --report results/metrics/forest-v1.json

With only 82 cards, a single 12-card test set is too noisy, so the report
uses 5-fold cross-validation repeated over 10 shuffles. Folds are grouped by
artwork, so copies of the same picture never sit on both sides of a split.
The model is then refit on every card and saved with the measurements of the
training cards, which the explanations compare against.

``load_forest_model(path)`` returns the demo's ``predict(front, back)``.
"""

import argparse
import json
import sys
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedGroupKFold

from ..config import GRADE_CLASSES
from . import FEATURE_NAMES, feature_vector, measure_card

FORMAT = "graide-forest-v1"
# Centering was the only measurement that beat guessing on the PSA pilot (see the report).
MODEL_FEATURES = ("front_lr_off", "front_tb_off", "back_lr_off", "back_tb_off")
CAP_WEIGHT = 0.25


def load_training_cards(manifest_path: Path, summary_path: Path):
    """Measurements, PSA classes and artwork groups for every ready pair."""
    records = [
        json.loads(line)
        for line in manifest_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    cards = {
        r["physical_card_id"]: r for r in records if r["record_type"] == "physical_card"
    }
    identities = {
        r["printed_identity_id"]: r
        for r in records
        if r["record_type"] == "printed_identity"
    }
    captures = {r["capture_id"]: r for r in records if r["record_type"] == "capture"}
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    root = summary_path.resolve().parent
    rows = []
    for row in summary["captures"]:
        if row.get("status") != "ready" or row["capture_id"] not in captures:
            continue
        metadata_path = root / row["metadata"]
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        paths = {
            side: metadata_path.parent / metadata["sides"][side]["rectified_path"]
            for side in ("front", "back")
        }
        card = cards[captures[row["capture_id"]]["physical_card_id"]]
        group = identities[card["printed_identity_id"]]["artwork_group_id"]
        rows.append((row["capture_id"], paths, card["psa_class"], group))
    if not rows:
        raise ValueError("No ready pairs in the preprocessing summary")
    ids, X, y, groups = [], [], [], []
    for capture_id, paths, psa_class, group in sorted(rows):
        X.append(feature_vector(measure_card(paths["front"], paths["back"])))
        ids.append(capture_id)
        y.append(GRADE_CLASSES.index(psa_class))
        groups.append(group)
    return ids, np.array(X), np.array(y), np.array(groups)


def _columns(names):
    return [FEATURE_NAMES.index(n) for n in names]


def _forest(seed):
    return RandomForestClassifier(
        n_estimators=300, min_samples_leaf=3, class_weight="balanced", random_state=seed
    )


def _scores(pred, y):
    return {
        "exact_accuracy": float((pred == y).mean()),
        "within_one_bin_accuracy": float((np.abs(pred - y) <= 1).mean()),
        "bin_mae": float(np.abs(pred - y).mean()),
    }


def cross_validate(X, y, groups, columns, seeds=10):
    runs = []
    for seed in range(seeds):
        pred = np.zeros(len(y), int)
        folds = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=seed)
        for train, test in folds.split(X, y, groups):
            model = _forest(seed).fit(X[train][:, columns], y[train])
            pred[test] = model.classes_[
                model.predict_proba(X[test][:, columns]).argmax(1)
            ]
        runs.append(_scores(pred, y))
    return {key: float(np.mean([r[key] for r in runs])) for key in runs[0]}


def train(manifest: Path, summary: Path, output: Path, report_path: Path) -> dict:
    ids, X, y, groups = load_training_cards(manifest, summary)
    report = {
        "format": FORMAT,
        "cards": len(ids),
        "class_order": list(GRADE_CLASSES),
        "class_counts": {
            GRADE_CLASSES[k]: int((y == k).sum()) for k in range(len(GRADE_CLASSES))
        },
        "evaluation": "5-fold cross-validation grouped by artwork, mean of 10 shuffles",
        "majority_class": _scores(np.full(len(y), np.bincount(y).argmax()), y),
        "feature_sets": {
            "centering": cross_validate(X, y, groups, _columns(MODEL_FEATURES)),
            "all_measurements": cross_validate(
                X, y, groups, list(range(len(FEATURE_NAMES)))
            ),
        },
        "model_features": list(MODEL_FEATURES),
    }
    model = _forest(0).fit(X[:, _columns(MODEL_FEATURES)], y)
    bundle = {
        "format": FORMAT,
        "model": model,
        "model_features": list(MODEL_FEATURES),
        "feature_names": list(FEATURE_NAMES),
        "class_order": list(GRADE_CLASSES),
        "training_features": X,
        "training_classes": y,
        "cross_validation": report["feature_sets"]["centering"],
        "cards": len(ids),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, output)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def load_forest_model(path: Path, device: str = "cpu"):
    """Load a saved forest and return the demo's ``predict(front, back)``."""
    from ..explainability import annotate, centering_cap, explain, mean_whitening

    bundle = joblib.load(path)
    if not isinstance(bundle, dict) or bundle.get("format") != FORMAT:
        raise ValueError("Not a GrAIde forest model")
    model = bundle["model"]
    columns = _columns(bundle["model_features"])

    def predict(front: Path, back: Path) -> dict:
        sides = measure_card(front, back)
        x = feature_vector(sides)[columns][None]
        proba = np.zeros(len(GRADE_CLASSES))
        proba[model.classes_] = model.predict_proba(x)[0]
        # Grades that PSA's centering limits rule out keep a quarter of their weight:
        # the limit is published, but our centering reading can be off on full-art cards.
        cap = centering_cap(sides)
        proba[
            [
                GRADE_CLASSES.index(c)
                for c in GRADE_CLASSES
                if c != "6_or_below" and int(c) > cap
            ]
        ] *= CAP_WEIGHT
        proba = proba / proba.sum()
        evidence = Path(front).parent / "graide-evidence.png"
        annotate(front, back, sides, evidence)
        return {
            "probabilities": dict(zip(GRADE_CLASSES, map(float, proba), strict=True)),
            "card_stats": {
                "centering_cap": cap,
                "corner_whitening": mean_whitening(sides, "corner_whitening"),
                "edge_whitening": mean_whitening(sides, "edge_whitening"),
            },
            "criteria": explain(sides, bundle),
            "annotations": [
                {
                    "caption": "Front (left) and back (right). Measured borders (blue), card edge (green) "
                    "and pale spots on edges and corners (red)",
                    "path": evidence,
                }
            ],
        }

    return predict


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    training = commands.add_parser(
        "train", help="cross-validate, then fit on every ready pair"
    )
    training.add_argument("--manifest", type=Path, required=True)
    training.add_argument("--preprocessing-summary", type=Path, required=True)
    training.add_argument("--output", type=Path, required=True)
    training.add_argument("--report", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = train(
            args.manifest, args.preprocessing_summary, args.output, args.report
        )
    except (OSError, ValueError, KeyError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Trained on {report['cards']} cards. Grouped 5-fold cross-validation:")
    rows = [("always guess the most common grade", report["majority_class"])]
    rows += [
        (f"forest on {name.replace('_', ' ')}", s)
        for name, s in report["feature_sets"].items()
    ]
    for name, s in rows:
        print(
            f"  {name:38} exact {s['exact_accuracy']:.0%}  within one {s['within_one_bin_accuracy']:.0%}"
            f"  average error {s['bin_mae']:.2f} grades"
        )
    print(f"Model: {args.output}\nReport: {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
