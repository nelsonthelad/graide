"""GrAIde's grade model: corner features from a pretrained network, plus PSA's centering rules.

Train on every ready pair in a preprocessing run:

    python -m graide.features train \
        --manifest data/manifests/psa_pilot.v1.jsonl \
        --preprocessing-summary data/interim/<run>/summary.json \
        --output results/grade-v3.joblib \
        --report results/metrics/grade-v3.json

How it works:

1. Each corner of both sides is cropped from the rectified card, converted to
   grayscale with the area beyond the rounded corner blacked out, and
   described by a pretrained ResNet-18 (``graide.features.corners``).
2. For each side, the mean and the worst case over its four corners are
   reduced to 20 principal components and fed to a ridge regression that
   predicts the grade as a number (6 or below = 6, then 7 to 10). Predicting
   a number respects the order of grades, which matters with so few cards.
3. The number becomes probabilities for each grade using the spread of the
   model's errors in cross-validation.
4. Grades that PSA's published centering limits rule out keep a quarter of
   their weight.

Phone photos in the tray look different from PSA's scans (lighting, plastic,
sharpness), which shifts every card's description the same way. With
``--photo-reference`` pointing at rectified tray photos of ordinary cards, the
model stores the difference between their average description and the PSA
scans' average, and adds it to every photo it grades. This assumes the
reference cards are, on average, in condition similar to the training cards.

The report compares this against simple baselines with 5-fold
cross-validation grouped by artwork, repeated over 10 shuffles, plus a control
where the grades are shuffled.

``load_grade_model(path)`` returns the demo's ``predict(front, back)``.
"""

import argparse
import json
import sys
from pathlib import Path

import joblib
import numpy as np
from sklearn.decomposition import PCA
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import Ridge
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ..config import GRADE_CLASSES
from . import FEATURE_NAMES, feature_vector
from .corners import CORNER_NAMES, card_embedding, corner_vector

FORMAT = "graide-grade-v2"
COMPONENTS = 20
ALPHA = 10.0
CAP_WEIGHT = 0.25
CENTERING = [
    FEATURE_NAMES.index(n)
    for n in ("front_lr_off", "front_tb_off", "back_lr_off", "back_tb_off")
]


def _ridge():
    return make_pipeline(StandardScaler(), PCA(COMPONENTS), Ridge(alpha=ALPHA))


def _load_rows(manifest_path: Path, summary_path: Path):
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
        rows.append(
            (row["capture_id"], paths, GRADE_CLASSES.index(card["psa_class"]), group)
        )
    if not rows:
        raise ValueError("No ready pairs in the preprocessing summary")
    return sorted(rows)


def _scores(pred, y):
    return {
        "exact_accuracy": float((pred == y).mean()),
        "within_one_bin_accuracy": float((np.abs(pred - y) <= 1).mean()),
        "bin_mae": float(np.abs(pred - y).mean()),
    }


def constant_baselines(y: np.ndarray) -> dict:
    """Score the modal bin and the rounded mean bin against the supplied labels."""
    return {
        "always_most_common_grade": _scores(
            np.full(len(y), np.bincount(y).argmax()), y
        ),
        "always_middle_grade": _scores(np.full(len(y), int(np.rint(y.mean()))), y),
    }


def _cross_validate(X, y, groups, make, regress, seeds=10):
    runs, residuals = [], []
    for seed in range(seeds):
        pred = np.zeros(len(y))
        for train, test in StratifiedGroupKFold(
            5, shuffle=True, random_state=seed
        ).split(X, y, groups):
            pred[test] = make(seed).fit(X[train], y[train]).predict(X[test])
        if regress:
            residuals.append(pred - y)
            pred = np.clip(np.rint(pred), 0, len(GRADE_CLASSES) - 1)
        runs.append(_scores(pred.astype(int), y))
    result = {key: float(np.mean([r[key] for r in runs])) for key in runs[0]}
    if regress:
        result["residual_sd"] = float(np.std(np.concatenate(residuals)))
    return result


def _reference_vectors(folder: Path):
    """Corner vectors for every rectified pair under ``folder``."""
    vectors = []
    for front in sorted(folder.rglob("rectified-front.png")):
        back = front.with_name("rectified-back.png")
        if back.is_file():
            vectors.append(corner_vector(card_embedding(front, back)))
    if not vectors:
        raise ValueError(
            f"No rectified-front.png / rectified-back.png pairs under {folder}"
        )
    return np.array(vectors)


def train(
    manifest: Path,
    summary: Path,
    output: Path,
    report_path: Path,
    photo_reference: Path | None = None,
    progress=print,
) -> dict:
    rows = _load_rows(manifest, summary)
    X_corner, X_measure, y, groups = [], [], [], []
    for k, (capture_id, paths, grade, group) in enumerate(rows, 1):
        embedding = card_embedding(paths["front"], paths["back"])
        X_corner.append(corner_vector(embedding))
        sides = {side: embedding[side]["measurement"] for side in ("front", "back")}
        X_measure.append(feature_vector(sides))
        y.append(grade)
        groups.append(group)
        if k % 20 == 0:
            progress(f"  described {k}/{len(rows)} cards")
    X_corner, X_measure, y, groups = map(np.array, (X_corner, X_measure, y, groups))

    corner = _cross_validate(X_corner, y, groups, lambda s: _ridge(), regress=True)
    rng = np.random.default_rng(0)
    shuffled = [
        _cross_validate(
            X_corner,
            rng.permutation(y),
            groups,
            lambda s: _ridge(),
            regress=True,
            seeds=2,
        )
        for _ in range(10)
    ]
    report = {
        "format": FORMAT,
        "cards": len(y),
        "class_order": list(GRADE_CLASSES),
        "class_counts": {
            GRADE_CLASSES[k]: int((y == k).sum()) for k in range(len(GRADE_CLASSES))
        },
        "evaluation": "5-fold cross-validation grouped by artwork, mean of 10 shuffles",
        "baselines": constant_baselines(y),
        "models": {
            "forest_on_centering": _cross_validate(
                X_measure[:, CENTERING],
                y,
                groups,
                lambda s: RandomForestClassifier(
                    300, min_samples_leaf=3, class_weight="balanced", random_state=s
                ),
                regress=False,
            ),
            "corner_features_ridge": corner,
        },
        "shuffled_grade_control": {
            key: float(np.mean([s[key] for s in shuffled]))
            for key in ("within_one_bin_accuracy", "bin_mae")
        },
        "selected": "corner_features_ridge",
    }
    model = _ridge().fit(X_corner, y)
    offset = np.zeros(X_corner.shape[1])
    if photo_reference is not None:
        photos = _reference_vectors(photo_reference)
        offset = X_corner.mean(0) - photos.mean(0)
        shift = float(
            model.predict((photos + offset)).mean() - model.predict(photos).mean()
        )
        report["photo_reference"] = {"pairs": len(photos), "grade_shift": shift}
        progress(
            f"  photo reference: {len(photos)} tray photos, shifts photo grades by {shift:+.2f}"
        )
    bundle = {
        "format": FORMAT,
        "model": model,
        "photo_offset": offset,
        "residual_sd": max(0.6, corner["residual_sd"]),
        "class_order": list(GRADE_CLASSES),
        "cross_validation": corner,
        "cards": len(y),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, output)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def score_to_probabilities(score: float, sd: float) -> np.ndarray:
    """Spread a predicted grade (0 = 6 or below ... 4 = 10) over the five classes."""
    k = np.arange(len(GRADE_CLASSES))
    weights = np.exp(-0.5 * ((k - score) / sd) ** 2)
    return weights / weights.sum()


def corner_grades(model, embedding, offset=0.0) -> dict:
    """A PSA-like grade for each corner: the model's answer if every corner looked like this one."""
    out = {}
    for side in ("front", "back"):
        out[side] = {}
        for index, name in enumerate(CORNER_NAMES):
            alone = {
                s: {"corners": embedding[s]["corners"].copy()}
                for s in ("front", "back")
            }
            alone[side]["corners"][:] = embedding[side]["corners"][index]
            score = model.predict((corner_vector(alone) + offset)[None])[0]
            out[side][name] = float(np.clip(score, 0, 4) + 6)
    return out


def load_grade_model(path: Path, device: str = "cpu"):
    """Load a saved grade model and return the demo's ``predict(front, back)``."""
    from ..explainability import (
        annotate,
        centering_cap,
        centering_lines,
        mean_whitening,
        whitening_lines,
    )

    bundle = joblib.load(path)
    if not isinstance(bundle, dict):
        raise ValueError("Not a GrAIde grade model")
    if bundle.get("format") == "graide-forest-v1":
        from .forest import load_forest_model

        return load_forest_model(path, device)
    if bundle.get("format") != FORMAT:
        raise ValueError("Not a GrAIde grade model")
    model = bundle["model"]

    def predict(front: Path, back: Path) -> dict:
        embedding = card_embedding(front, back)
        sides = {side: embedding[side]["measurement"] for side in ("front", "back")}
        offset = bundle.get("photo_offset", 0.0)
        score = float(model.predict((corner_vector(embedding) + offset)[None])[0])
        proba = score_to_probabilities(score, bundle["residual_sd"])
        cap = centering_cap(sides)
        above = [
            GRADE_CLASSES.index(c)
            for c in GRADE_CLASSES
            if c != "6_or_below" and int(c) > cap
        ]
        proba[above] *= CAP_WEIGHT
        proba = proba / proba.sum()

        corners = corner_grades(model, embedding, offset)
        flat = [(corners[s][c], s, c) for s in corners for c in corners[s]]
        worst = min(flat)
        best = max(flat)
        cv = bundle["cross_validation"]
        criteria = centering_lines(sides)
        criteria.append(
            f"Corners: the weakest is the {worst[1]} {worst[2].replace('_', ' ')}, which looks most like the "
            f"corners of PSA {worst[0]:.0f} cards we trained on; the best is the {best[1]} "
            f"{best[2].replace('_', ' ')} (about PSA {best[0]:.0f}). Corner circles in the image are coloured "
            "by these scores."
        )
        criteria += whitening_lines(sides)
        criteria.append(
            f"How the grade was estimated: a pretrained image network described each corner, and a model "
            f"trained on {bundle['cards']} PSA-graded cards turned that into a grade of about "
            f"{min(10.0, score + 6):.1f}, then PSA's centering limits were applied. In cross-validation it was "
            f"within one grade {cv['within_one_bin_accuracy']:.0%} of the time (exact grade "
            f"{cv['exact_accuracy']:.0%}), so treat it as a guide, not a PSA result."
        )
        evidence = Path(front).parent / "graide-evidence.png"
        annotate(front, back, sides, evidence, corner_scores=corners)
        return {
            "probabilities": dict(zip(GRADE_CLASSES, map(float, proba), strict=True)),
            "card_stats": {
                "centering_cap": cap,
                "weakest_corner": worst[0],
                "edge_whitening": mean_whitening(sides, "edge_whitening"),
            },
            "criteria": criteria,
            "annotations": [
                {
                    "caption": "Front (left) and back (right). Corner scores (circles), measured borders (blue), card edge (green) and pale "
                    "spots (red)",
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
    training.add_argument(
        "--photo-reference",
        type=Path,
        help="folder of rectified tray photos used to adjust for phone photos",
    )
    args = parser.parse_args(argv)
    try:
        report = train(
            args.manifest,
            args.preprocessing_summary,
            args.output,
            args.report,
            args.photo_reference,
        )
    except (OSError, ValueError, KeyError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Trained on {report['cards']} cards. Grouped 5-fold cross-validation:")
    rows = [(name.replace("_", " "), s) for name, s in report["baselines"].items()]
    rows += [(name.replace("_", " "), s) for name, s in report["models"].items()]
    for name, s in rows:
        print(
            f"  {name:28} exact {s['exact_accuracy']:.0%}  within one {s['within_one_bin_accuracy']:.0%}"
            f"  average error {s['bin_mae']:.2f} grades"
        )
    c = report["shuffled_grade_control"]
    print(
        f"  {'same model, shuffled grades':28} {'':10} within one {c['within_one_bin_accuracy']:.0%}"
        f"  average error {c['bin_mae']:.2f} grades"
    )
    print(f"Model: {args.output}\nReport: {args.report}")
    return 0
