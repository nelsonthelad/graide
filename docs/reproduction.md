# Dataset and training reproduction

## Dataset snapshots

The original official-scan pilot used 82 physical cards. The expanded
[manifest](../data/manifests/psa_pilot.v1.jsonl) records 165 physical cards,
165 complete front/back pairs (330 images), 106 printed identities,
96 artwork groups and 31 set codes. The five grade bins contain 16, 27, 22,
37 and 63 cards respectively, from PSA 6 or below through PSA 10.
The figures and report in [evaluation results](results/README.md) derive
these counts directly from the manifest.

Each PSA certificate identifies one physical card and its numeric grade.
The manifest associates that card with a reviewed printed identity (set,
number, language and variant). Shared artwork across printings gets the same
artwork group. Each official capture pairs the two sides retrieved for that
certificate, records PSA provenance and stores SHA-256 checksums of both
images. The [manifest validator](design/card-data-schema.md) checks the
schema, links, side pairing, decodable files and checksums. Half grades are
binned downward at the thresholds for 7, 8 and 9, with all grades below 7
represented as the lowest class.

The [acquisition protocol](design/psa-pilot.md) covers authorized PSA API
collection and offline import. The [crop review protocol](design/card-preprocessing.md)
explains detection and manual correction. The v1 override and edge-fix
files document the earlier pilot. The v2 files cover the expanded dataset.
Review rectified pairs before training to keep slab labels and holders out of
the model input. Keep captures in the same partition as their physical card.
The frozen split also joins printings, shared artwork and exact duplicate
images. The repeated cross-validation for the forest and ridge groups by
artwork.

Official scans are slabbed, with resolution, lighting and optical conditions
that differ from raw phone photos. Rare grades, variants and non-English
prints have limited coverage. Small condition defects and surface imperfections
can be hard to see. The raw tray reference is for feature alignment and
preprocessing review. Grading accuracy on labelled phone photos remains
unmeasured.

## Install and obtain the scans

Follow the [installation guide](../README.md#install-and-run) using uv
0.10.12, then run `./graide build`. All commands below run from the repository
root. The images are external. For exact reproduction, get the original
`raw/psa_scans/pilot/` directory from the team and keep it under an external
data root with the same relative paths and hashes as the public manifest.
The original 82-card manifest is available in Git at `85f01ed`. Its CRLF checkout bytes match the manifest fingerprint from the original
paired run. The split and preprocessing summary are separately fingerprinted in
the [training log](../models/trained/resnet18-pilot-v1/training.json).

Alternatively, import a verified bundle to reconstruct a dataset. Supply the
original metadata CSV and both images per card as described in the
[import instructions](design/psa-pilot.md#import-a-verified-bundle).
Import can produce a different manifest fingerprint. PSA API collection
requires a local `PSA_API_TOKEN`. Offline import and demo grading do not
require that credential.

```sh
DATA="$PWD/.local-data"
venv/bin/python scripts/collect_psa_pilot.py import \
  --bundle /path/to/verified-bundle.csv --data-dir "$DATA" --target 165
```

## Validate, rectify and split

Use the checked-in manifest with original files or set `MANIFEST` to the
imported manifest. The empty annotation file below is appropriate for the
official-scan grade dataset. Use the matching annotations for a dataset with
human ratings. The commands generate new files outside tracked paths.

```sh
DATA="$PWD/.local-data"
MANIFEST=data/manifests/psa_pilot.v1.jsonl
RUN="$PWD/results/reproduction"
mkdir -p "$RUN"
touch "$RUN/annotations.jsonl"

venv/bin/python -m graide.collection.validate --manifest "$MANIFEST" \
  --annotations "$RUN/annotations.jsonl" --data-root "$DATA"
venv/bin/python -m graide.preprocessing --manifest "$MANIFEST" \
  --data-root "$DATA" --output-dir "$RUN" \
  --overrides data/annotations/psa-scan-overrides.v2.json
venv/bin/python -m graide.evaluation split --manifest "$MANIFEST" \
  --data-root "$DATA" --seed 42 --output "$RUN/split.json"
venv/bin/python -m graide.evaluation baseline --manifest "$MANIFEST" \
  --data-root "$DATA" --split "$RUN/split.json" --output "$RUN/majority.json" \
  --predictions "$RUN/majority-predictions.json"
```

Use the `summary.json` path printed by preprocessing in the commands below.
The checked-in overrides are for the corresponding image geometry. If you
collect different images, regenerate and review [PSA overrides](design/card-preprocessing.md#official-psa-scans).

## Train and evaluate

```sh
PREP="$RUN/preprocess-REPLACE_ME/summary.json"

./graide train grade-v3 --manifest "$MANIFEST" --preprocessing-summary "$PREP" \
  --output "$RUN/grade-v3.joblib" --report "$RUN/grade-v3.json"

./graide train forest --manifest "$MANIFEST" --preprocessing-summary "$PREP" \
  --output "$RUN/forest.joblib" --report "$RUN/forest.json"

./graide train paired-resnet18 --manifest "$MANIFEST" --data-root "$DATA" \
  --preprocessing-summary "$PREP" --split "$RUN/split.json" \
  --output-dir "$RUN/paired" --device cpu

venv/bin/python -m graide.models evaluate --manifest "$MANIFEST" --data-root "$DATA" \
  --preprocessing-summary "$PREP" --split "$RUN/split.json" \
  --checkpoint "$RUN/paired/best.pt" --output-dir "$RUN/paired-eval" --device cpu
```

The ridge and forest training commands write their grouped cross-validation
metrics before refitting on all ready pairs. Their CLI has no separate
held-out evaluator. The paired command trains with a frozen split, selects
on validation and writes held-out evaluation artifacts in a second command.
Use the matching v1 manifest, images and v1 overrides to run the historical
pilot recipe. Regenerating the split or preprocessing may change fingerprints.

To reproduce the deployed ridge checkpoint's photo offset, add
`--photo-reference /path/to/reference` to the ridge command. It expects the
original 16 pairs as `rectified-front.png` and `rectified-back.png` underneath
the reference directory. Without that option the model uses a zero offset.
The original official scans, training inputs and exact photo reference
bundle were unavailable for the submission audit. The checked-in synthetic
fixtures exercise validation, splitting and preprocessing, and the paired
test exercises training and evaluation on synthetic data.

## Run the bundled checkpoint

```sh
./graide grade \
  --front src/graide/app/static/examples/riolu-front.jpg \
  --back src/graide/app/static/examples/riolu-back.jpg
```

The first grade may download TorchVision's ImageNet weights. The example
verifies the inference path and has no ground-truth PSA label.

## Run the verification suites

```sh
UV_PROJECT_ENVIRONMENT=venv uv run --no-sync ruff check .
UV_PROJECT_ENVIRONMENT=venv uv run --no-sync pytest -q
GRAIDE_RUN_MODEL_INTEGRATION=1 UV_PROJECT_ENVIRONMENT=venv \
  uv run --no-sync pytest -q tests/test_riolu_integration.py
```

The opt-in test uses the public Riolu pair, bundled checkpoint and ImageNet
backbone. Torch caches the weights after the first successful download.
This test sends no OCR or price requests. Run the separate browser check
against a locally running `./graide run` to exercise desktop upload, PDF
download and stale-price handling:

```sh
uv run --no-project --with playwright playwright install chromium
uv run --no-project --with playwright python scripts/verify_browser.py
```

On Linux, Chromium also needs its [host libraries](https://playwright.dev/python/docs/browsers#install-system-dependencies).
The browser check uses real grading and intercepts pricing responses during
the race test so the test needs no PokeInvest key.
