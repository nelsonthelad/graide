# GrAIde

Explainable PSA grade prediction for Pokémon cards.

COMP3106A · Fall 2026

Eric Heynings · Nelson Daniels · Zach Duaibes

GrAIde aims to help collectors and vendors decide which raw Pokémon cards to
submit for grading. Given front and back photos, the planned system will estimate
grade probabilities, explain which aspects of the card limit its grade, annotate
areas of concern, and show prices for the raw card and its most likely grades.

The project is based on the
[project proposal](Proposal/GrAIde_COMP3106_Project_Proposal.pdf).

## Current status

This repository contains the project structure and documentation only. Data
collection, models, application code, dependencies, and tests have not been
implemented. There are no installation or run commands yet. Empty folders contain
`.gitkeep` files so Git can preserve the structure.

## Planned scope

- Predict probabilities for five classes: **6 or below, 7, 8, 9, and 10**.
- Assess centering, corners, edges, and surface separately.
- Produce a written explanation and an annotated card image.
- Compare predictions with known PSA grades and human assessments.
- Look up raw and graded card prices.
- Build a demo application for front and back image input and results.
- Design a camera holder to support repeatable photo capture.

## Repository structure

```text
.
├── Proposal/
│   └── GrAIde_COMP3106_Project_Proposal.pdf
├── configs/                      # Future collection, training, and evaluation settings
├── data/
│   ├── raw/
│   │   ├── psa_scans/             # Original front/back PSA scans
│   │   └── phone_photos/          # Original raw-card and slabbed-card photos
│   ├── interim/                  # Isolated cards, normalized images, and crops
│   ├── processed/                # Model-ready inputs and extracted features
│   ├── manifests/                # Card identities, grades, image pairs, and provenance
│   ├── annotations/              # Centering measurements, defect labels, human ratings
│   └── splits/                   # Card-grouped train/validation/test assignments
├── docs/
│   ├── design/                   # Architecture, data schema, and capture protocol
│   └── reports/                  # Course report drafts and final documentation
├── hardware/
│   └── camera_holder/
│       ├── cad/                  # Editable CAD source files
│       ├── exports/              # STEP, STL, 3MF, or other fabrication exports
│       └── drawings/             # Dimensions, assembly drawings, and reference images
├── models/
│   ├── checkpoints/              # ResNet training checkpoints
│   └── trained/                  # Final networks, random forests, and fitted transforms
├── notebooks/                    # Exploration, experiments, and Colab training
├── results/
│   ├── metrics/                  # Evaluation tables and confusion matrices
│   ├── predictions/              # Predicted probabilities and written explanations
│   └── visualizations/           # Overlays, Grad-CAM heatmaps, and example figures
├── scripts/                      # Future collection and experiment entry points
├── src/
│   └── graide/
│       ├── collection/           # Certificate metadata, scans, and photo ingestion
│       ├── preprocessing/        # Card isolation, perspective correction, and crops
│       ├── features/             # Centering, edge whitening, and corner fraying
│       ├── models/               # ResNet-18 and random forest training/inference
│       ├── explainability/       # Feature explanations, Grad-CAM, and annotations
│       ├── pricing/              # Raw and graded price lookup
│       ├── evaluation/           # Baselines, ablations, and human/photo comparisons
│       └── app/                  # Demo interface and prediction workflow
└── tests/                        # Future tests for the implemented pipeline
```

`src/graide/models/` is for model code; the top-level `models/` directory is for
saved model artifacts. `scripts/` will provide entry points that use the shared
code under `src/graide/`.

## Planned approach

1. **Collect paired images and labels.** Collect public certificate numbers and
   retrieve known grades and official front/back scans, with request rate limits
   and attention to the source's terms of use. Photograph personal raw and
   PSA-graded cards for evaluation under everyday capture conditions.
2. **Isolate each card.** Use OpenCV contour detection and a perspective transform
   to produce fixed-size card images. Remove slab labels before model input to
   prevent the printed grade from leaking into predictions.
3. **Measure visible condition.** Measure front/back centering ratios, whitening
   along the blue back edges, and corner deviations from an ideal rounded shape.
4. **Learn surface features.** Fine-tune an ImageNet-pretrained ResNet-18 for
   surface condition and run it on corner and edge crops as well. Retain the
   worst crop scores so a single damaged area is not averaged away.
5. **Predict grades.** Combine measurements, network outputs, and PSA centering
   limits in a random forest that returns probabilities for the five classes.
6. **Explain the result.** Generate a short summary and image overlays for
   centering, whitening, and fraying. Use Grad-CAM to highlight surface regions
   of concern; these indicate model attention rather than confirmed defects.
7. **Add price context.** Look up raw prices from TCGplayer and graded prices
   from PSA Auction Prices or PriceCharting.

The intended stack includes Python, OpenCV, a PyTorch-based ResNet-18 workflow,
scikit-learn, and Google Colab GPUs. Package versions, data access methods, and
the demo interface framework remain to be chosen during implementation.

## Data organization

The proposal targets **3,000–5,000 English Pokémon cards** with known PSA grades.
Train, validation, and test sets will use a **70/15/15 split grouped by printed
card identity**, keeping the same card artwork out of multiple sets. Front/back
pairs, repeated captures, and associated crops must stay in the same split.
Lower grades will be sought explicitly, with class weighting used during training.

Additional evaluation data is planned as follows:

| Data | Target | Purpose |
| --- | --- | --- |
| Raw-card phone photos | About 300 cards | Human comparison and repeat-capture consistency |
| Phone photos of personally owned PSA-graded cards | Available collection | Compare scan and phone-photo performance against known grades |
| Hand-measured centering | 40 cards | Check border measurements and centering cutoffs |
| Hand-marked visible flaws | 30 cards | Check defect annotations and false alarms |
| Human assessment study | 3 participants, 30 cards | Compare grade and criterion assessments |

Keep original images in `data/raw/` and derived images in `data/interim/` or
`data/processed/`. Future manifests should connect each card's identity, image
pair, capture source, known grade where available, and split assignment.
Human estimates for raw cards must be distinguished from known PSA grades.

The `.gitignore` excludes image datasets, saved models, and generated results
from routine commits. Manifests, annotations, split definitions, notebooks, and
CAD files can be versioned. Do not use Git for bulk datasets or model weights;
document their storage location and retrieval process when those exist.

## Evaluation plan

- Report exact class accuracy, accuracy within one grade, mean absolute error,
  and a confusion matrix on held-out PSA scans. Document how the grouped
  “6 or below” class is handled for distance-based metrics.
- Compare against the majority-class baseline and a whole-card ResNet-18.
- Compare classical measurements alone, the network alone, and the combined model.
- Validate centering against hand measurements and grade cutoffs, and compare
  corner/edge scores with human labels.
- Inspect random forest feature importances to understand each criterion's influence.
- Evaluate annotation detection and false alarms against hand-marked flaws,
  reporting glare-related false alarms separately.
- Compare PSA scans with phone photos of graded cards; use human consensus and
  repeated captures to assess raw cards without treating estimates as ground truth.

## Camera holder

Store editable designs in `hardware/camera_holder/cad/`, fabrication/interchange
files in `hardware/camera_holder/exports/`, and dimensioned drawings or assembly
references in `hardware/camera_holder/drawings/`.

The holder is intended to support consistent camera position and card alignment
when photographing front and back images against a plain dark background with
even lighting. Dimensions, CAD software, materials, and fabrication settings will
be documented once the design is made.

## Proposal milestones

| Dates (2026) | Planned work |
| --- | --- |
| Nov 9–15 | Repository setup, scan collection pipeline, first 1,500 cards, card isolation, initial phone photos |
| Nov 16–22 | Reach 3,000–5,000 cards; centering, whitening, and fraying; 40 hand measurements; human study |
| Nov 23–29 | Fine-tune ResNet-18, train the random forest, evaluate on held-out PSA scans |
| Nov 30–Dec 6 | Phone-photo evaluation, visual explanations, 30 hand-marked cards, pricing, demo, draft report |
| Dec 7–11 | Live demo, final report, and repository documentation; submission by December 11 |

These are the proposal's planned milestones, not a record of completed work.
