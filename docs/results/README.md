# Grading evaluation

## Expanded dataset · 165 physical cards

The official-scan manifest contains 165 complete front/back pairs and 96
artwork groups. The chart groups PSA grades below 7 into the lowest bin.

![Grade distribution: 16, 27, 22, 37 and 63 physical cards from PSA 6 or below to PSA 10.](grade-distribution.png)

| Method | Exact accuracy | Within one bin | Bin MAE | Evidence |
|---|---:|---:|---:|---|
| Always predict PSA 10 | 38.18% | 60.61% | 1.370 | Recomputed from manifest labels |
| Always predict PSA 9 | 22.42% | 73.94% | 1.133 | Recomputed from manifest labels |
| Centering forest | ≈27% | ≈60% | ≈1.43 | Historical rounded figures recorded in the [model notes](../../models/trained/README.md#grade-v3-results) |
| Corner ridge (`grade-v3`) | 22.97% | 70.48% | 1.138 | Extracted from the bundled checkpoint |

The modal bin is PSA 10. The mean grade-bin value, on a 6–10 scale, is 8.630
and rounds to PSA 9. Exact accuracy counts correct bins. Within-one-bin
accuracy counts predictions at a bin distance of zero or one. Bin MAE
averages absolute bin distance and treats the lowest grade bin as 6.

The ridge report uses stratified five-fold cross-validation grouped by
artwork, repeated over ten seeds. Standardization and PCA are fit inside
each training fold. The scoring code rounds and clips the continuous
predictions into the five bins. The constant baselines are descriptive
comparators calculated on all labels. The deployment centering adjustment
and raw-photo feature offset are applied during inference. The recorded
cross-validation describes the official scans before those adjustments.

![Exact and within-one-bin accuracy for the two constant baselines and corner ridge.](accuracy.png)

![Mean absolute error for the constant baselines and corner ridge.](mean-absolute-error.png)

The charts use independently recomputed or checkpoint-derived values.
The historical 165-card forest report, shuffled-label output and
prediction-level files were unavailable. The training code runs ten
independent label permutations with two grouped cross-validation seeds per
permutation. Without saved predictions or the original inputs, confusion
matrices and shuffled-label scores could not be verified. The PSA 10
constant led on exact accuracy and the PSA 9 constant led on within-one and
MAE. The ridge model provides localized evidence despite these accuracy
limits.

## Original pilot · 82 physical cards

The bundled `forest-v1` checkpoint records 23.29% exact accuracy, 57.68%
within a bin and 1.515 bin MAE in grouped cross-validation. These are
separate from the historical 165-card forest comparison.

The [paired ResNet-18 training log](../../models/trained/resnet18-pilot-v1/training.json)
records 58 training cards, 12 validation cards and 12 test cards. Epoch 1
had the lowest validation loss (1.685). Training loss fell from 1.968 to
0.023 by epoch 15 while validation loss rose to 2.200, indicating
overfitting. Held-out predictions and scores from this run were unavailable.

![Training and validation loss over 15 epochs for the paired ResNet-18 pilot.](paired-resnet18-loss.png)

## Raw phone photos

The [preprocessing review](../design/card-preprocessing.md#validation)
reports 14 of 16 raw tray pairs accepted after visual review, with two
pairs flagged for review. Local run summaries include multiple detector
iterations, so the 14/16 result describes the documented reviewed run.
This measures crop acceptance. The model notes describe a mean feature
offset on a 16-pair reference batch that shifted the raw grade score by
about +1.8 grades. The offset is present in the checkpoint. Its reported
grade shift and phone-photo accuracy could not be independently reproduced.
The bundled Riolu example is a functional test with no verified grade label.

## Regenerate the figures

The [plotting script](../../scripts/plot_submission_results.py) reads the
manifest, the checkpoints, and the paired training log. It writes the
figures and [machine-readable summary](verified-summary.json). Use the
locked application environment and install Matplotlib through a temporary
uv overlay.

```sh
UV_PROJECT_ENVIRONMENT=venv uv run --locked --extra cpu --with matplotlib \
  python scripts/plot_submission_results.py
```

The [training reproduction guide](../reproduction.md) describes the external
inputs needed to rerun the experiments.
