# Frozen splits and majority baseline

Use a validated v1 manifest and its image data root from the
[PSA acquisition pilot](psa-pilot.md). The split command verifies the image
hashes and saves assignments keyed by physical card ID and capture ID.

```sh
uv run --no-sync python -m graide.evaluation split \
  --manifest data/manifests/psa_pilot.v1.jsonl --data-root data --seed 42 \
  --output data/splits/psa-pilot.v1.seed42.json

uv run --no-sync python -m graide.evaluation baseline \
  --manifest data/manifests/psa_pilot.v1.jsonl --data-root data \
  --split data/splits/psa-pilot.v1.seed42.json \
  --output results/metrics/psa-pilot-majority.json \
  --predictions results/predictions/psa-pilot-majority.json
```

Keep the frozen split file with the manifest used to generate it. It records
the SHA-256 of the exact manifest bytes, the manifest and split schema
versions, and the seed. The baseline verifies the split against that
manifest and seed before scoring. A changed manifest or seed needs a new
split path. Use the same frozen test assignments for model comparisons.

## Split and sample rules

- The split keeps each physical card, its captures, printings with shared
  artwork, and exact image duplicates together. Links are transitive.
  Front/back images and derived crops inherit the partition of their
  original `capture_id`. The audit reports repeated hashes and rejects
  overlap by printed identity, artwork, physical card, capture, or image hash.
- A graded card with a `phone_slab` capture reserves its whole group in
  `phone_eval`, including any matching scans. A quarantined phone capture
  still reserves the card. Phone results use eligible phone pairs. The
  matched-scan results use official scans for the subset with both sources.
- The three main cohorts use one official PSA scan pair per physical card.
  When a card has several eligible captures of the same source, the first
  capture ID in sorted order is used. Quarantined captures and cards
  without a known PSA class supply no scored samples. Human ratings remain
  in the separate annotation dataset.
- Assign whole groups in order of decreasing official-scan sample count,
  with seeded ordering for ties. The assignment aims for 70/15/15 across
  both sample totals and per-class totals. With one eligible group, use
  training only. With two, use training and test. Review the actual sample
  fractions, class counts, and coverage notes in the split file.

## Prediction contract

The baseline assigns the training class frequencies to every evaluation
sample. It selects the first maximum in the fixed order
`6_or_below`, `7`, `8`, `9`, `10`.

The prediction JSON contains a `class_order` array and `cohorts` with lists
of records. Each record has a `sample_id` equal to the physical card ID and
a `probabilities` array in class order. The frozen split supplies the
`capture_id` for each sample in each cohort. Phone and matched-scan cohorts
can share a physical card ID and use distinct captures.

For another model, pass the truth mapping from the frozen cohort and its
prediction records to `graide.evaluation.metrics.score_predictions`.
Pass the model export's declared `class_order` to validate it. The scorer
joins on sample ID and rejects missing, duplicate, unexpected, or malformed
predictions. Confusion matrix rows are true classes and columns are
predicted classes, both in fixed order.

The summary includes training priors, support, exact accuracy,
within-one-bin accuracy, bin MAE, and confusion matrices. Mapping
`6_or_below` to 6 makes distance metrics approximate relative to actual PSA
grades. Empty cohorts or an empty training set are reported as unavailable.
The summary and predictions carry the manifest and split fingerprints.
The summary also records the prediction export's SHA-256.

## Synthetic validation

The checked-in `data/manifests/synthetic.v1.jsonl` exercises the phone
holdout and empty-training path. Use a separate output path for it.
`tests/test_evaluation.py` builds a larger synthetic dataset and exercises
all three main partitions, duplicate-image grouping, frozen split checks,
and hand-computed metrics. Synthetic runs provide implementation checks
using fixtures whose images can be redistributed.
