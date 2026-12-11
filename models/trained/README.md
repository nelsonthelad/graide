# Trained models

These checkpoints are bundled for inference. Rebuilding them requires the original
PSA images and the matching manifest, preprocessing outputs and split where applicable.

| File | What it is | Trained on |
|---|---|---|
| `grade-v3.joblib` | **The demo model.** Corner crops described by a pretrained ResNet-18, a ridge model that predicts the grade as a number, then PSA's centering limits. | 165 physical cards (330 official PSA scans) |
| `forest-v1.joblib` | Random forest on the four centering measurements (earlier comparison). | 82 physical cards (original PSA pilot) |
| `resnet18-pilot-v1/` | Paired ResNet-18 fine-tuned on whole front and back images (`best.pt`, plus `training.json` with its settings). | 58 training cards of the 82-card split |

## grade-v3 results

Five-fold cross-validation grouped by artwork, mean of 10 shuffles, 165 cards
(PSA 6 or below: 16, 7: 27, 8: 22, 9: 37, 10: 63):

| | Exact | Within one grade | Average error (grades) |
|---|---|---|---|
| Always predict PSA 10 (most common) | 38% | 61% | 1.37 |
| Always predict PSA 9 (rounded mean bin) | 22% | 74% | 1.13 |
| Forest on centering (recorded in project notes) | 27% | 60% | 1.43 |
| Corner model (`grade-v3`) | 23% | 70% | 1.14 |

The PSA 10 constant had the highest exact accuracy. The PSA 9 constant had
the highest within-one-bin accuracy and the lowest bin MAE. Treat the corner
model estimate as a rough guide and use the centering and annotated evidence
to inspect the card. The forest comparison above is the 165-card run.
The bundled forest checkpoint comes from the earlier 82-card pilot.

Phone photos are adjusted using 16 tray photos of raw cards
(`--photo-reference`), which shifted photo grades by about +1.8.

## Rebuilding

```bash
python scripts/collect_psa_pilot.py import --bundle <bundle_all.csv> --target 166
python scripts/psa_scan_overrides.py --manifest data/manifests/psa_pilot.v1.jsonl --data-root data \
  --fixes data/annotations/psa-scan-edge-fixes.v2.json --output data/annotations/psa-scan-overrides.v2.json
python -m graide.preprocessing --manifest data/manifests/psa_pilot.v1.jsonl --data-root data \
  --output-dir data/interim --overrides data/annotations/psa-scan-overrides.v2.json
python -m graide.features train --manifest data/manifests/psa_pilot.v1.jsonl \
  --preprocessing-summary data/interim/<run>/summary.json \
  --output models/trained/grade-v3.joblib --report results/metrics/grade-v3.json \
  --photo-reference data/interim/photo-reference
```

`resnet18-pilot-v1` comes from `python -m graide.models train ... --device cpu`
on the 82-card manifest and its seed-42 split (see `training.json`).

## Running the demo

```bash
python -m graide.app --checkpoint models/trained/grade-v3.joblib
```
