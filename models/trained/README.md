# Trained models

These are the trained files behind the results in the report. Each one can be
rebuilt from the repository with the commands below; the files are committed so
the demo runs straight from a clone.

| File | What it is | Trained on |
|---|---|---|
| `grade-v3.joblib` | **The demo model.** Corner crops described by a pretrained ResNet-18, a ridge model that predicts the grade as a number, then PSA's centering limits. | 165 PSA pilot scans |
| `forest-v1.joblib` | Random forest on the four centering measurements (earlier comparison). | 82 PSA pilot scans |
| `resnet18-pilot-v1/` | Paired ResNet-18 fine-tuned on whole front and back images (`best.pt`, plus `training.json` with its settings). | 58 training cards of the 82-card split |

## grade-v3 results

Five-fold cross-validation grouped by artwork, mean of 10 shuffles, 165 cards
(PSA 6 or below: 16, 7: 27, 8: 22, 9: 37, 10: 63):

| | Exact | Within one grade | Average error (grades) |
|---|---|---|---|
| Always guess 10 (most common) | 38% | 61% | 1.37 |
| Always guess 8 (middle) | 22% | 74% | 1.13 |
| Forest on centering | 27% | 60% | 1.43 |
| Corner model (`grade-v3`) | 23% | 70% | 1.14 |

On 165 cards balanced across vintage and modern sets, no model beat a constant
guess by much: separating PSA 7 from 9 needs more cards than we have at scan
resolution. Treat the grade as a rough guide; the centering check and the
evidence image are the explainable part.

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
