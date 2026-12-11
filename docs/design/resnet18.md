# Paired whole-card ResNet-18

The model predicts the five PSA grade classes for a physical card. Both
rectified sides pass through the same ImageNet-pretrained ResNet-18.
Concatenate the pooled front and back embeddings in that order and apply a
linear five-class head. Training uses logits and inference applies softmax.

Use RGB bilinear resize to 160 × 224 and ImageNet channel normalization.
The resize retains the complete card. The baseline uses the same
deterministic transform throughout and disables random augmentation to
preserve centering, edges, corners, and visible surface marks.

Overall PSA grades supervise the whole-card prediction. Defect-specific
surface scoring, crop aggregation, and Grad-CAM require separate validation.

## Prepare the pilot

Get the v1 manifest and original scan data root from
[issue #18](https://github.com/nelsonthelad/graide/issues/18), and the
frozen split from [issue #19](https://github.com/nelsonthelad/graide/issues/19).
Keep the split with the exact manifest and original images.

Run [batch preprocessing](card-preprocessing.md) and review the rectified
fronts and backs for a complete card outline and absence of slab labels.
Use verified boundary overrides or leave uncertain captures in review.
The model reads rectified images from ready pairs only. It uses the source
and rectified image hashes to reject mismatched outputs. Regenerate older
preprocessing runs that lack the manifest or per-side fingerprints.

## Train in Colab

Select a GPU runtime and make the pilot bundle and a persistent run folder
available in Colab. Check out GrAIde and switch to the repository root.
Install uv 0.10.12 with `%pip install uv==0.10.12`. Use an x86-64 Linux
runtime with an NVIDIA driver compatible with CUDA 12.8. To verify the
locked GPU setup, run this in a `%%bash` cell:

```bash
export UV_PROJECT_ENVIRONMENT=venv
uv sync --locked --extra cuda --no-dev
uv run --no-sync python -c 'import torch; assert torch.cuda.is_available(); print(torch.cuda.get_device_name())'
```

Run the training commands in another `%%bash` cell, setting the paths to
your bundle:

```bash
set -e
export UV_PROJECT_ENVIRONMENT=venv
DATA=/content/drive/MyDrive/graide/pilot
MANIFEST="$DATA/manifests/psa_pilot.v1.jsonl"
SPLIT="$DATA/splits/psa-pilot.v1.seed42.json"
PREP="$DATA/interim/preprocess-reviewed/summary.json"
RUN=/content/drive/MyDrive/graide/runs/resnet18-pilot-v1

uv run --no-sync python -m graide.models train \
  --manifest "$MANIFEST" --data-root "$DATA" --split "$SPLIT" \
  --preprocessing-summary "$PREP" --device cuda --output-dir "$RUN"
```

Use the `summary.json` path printed by the preprocessing command. The first
pretrained run needs TorchVision's ImageNet weights in its local cache or
access to download them. The default recipe is seed 42, AdamW at `1e-4`,
15 epochs, and batch size 8. Training alone supplies class weights. The
checkpoint with the lowest unweighted validation loss is saved, with the
earlier epoch winning ties. A pilot with no eligible training or validation
pairs produces an unavailable report and needs more reviewed pairs.

## Run final evaluation

After selecting the run from validation, use the selected checkpoint once
for the held-out benchmark. With the same variables and input files:

```bash
uv run --no-sync python -m graide.models evaluate \
  --manifest "$MANIFEST" --data-root "$DATA" --split "$SPLIT" \
  --preprocessing-summary "$PREP" --device cuda \
  --checkpoint "$RUN/best.pt" --output-dir "$RUN/final"
```

Both models score the same eligible sample IDs. If preprocessing has
excluded captures, the comparator recomputes its majority prior on the
same eligible training subset. Split assignments stay frozen. The report
lists excluded sample IDs, cohort support, and split limitations. An empty
evaluation cohort is recorded as unavailable. Predictions and class order
follow the [shared scoring contract](evaluation.md).

## Retrieve and verify artifacts

Keep `best.pt`, `training.json`, and the `final/` reports and predictions
in the persistent run folder outside Git. Share that folder's location
alongside the referenced dataset snapshot. The checkpoint and reports
record data fingerprints, and the training report records dependencies,
seed, configuration, and epoch history. Copy `best.pt` to
`models/trained/` on the demo laptop and pass its path with
`python -m graide.app --checkpoint`.

Run the offline CPU smoke test with
`uv run --no-sync pytest -q tests/test_paired_model.py` after installing the
CPU extra. It generates synthetic images, rectifies them, overfits a small
training set with random initialization, scores the held-out cohort, and
checks checkpoint parity through the demo adapter.
