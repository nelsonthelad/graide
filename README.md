# GrAIde

<img src="src/graide/app/static/graide-logo.png" alt="GrAIde logo" width="256">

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

GrAIde is installable as a Python package. The smoke tests exercise the package
and its dependencies with synthetic inputs. The demo can pair a phone with a
laptop and accept front and back photos. Grading requires the shared
preprocessing and a trained checkpoint. Empty folders contain `.gitkeep` files to
preserve the structure in Git.

## Run the application

### macOS and Linux

On macOS, use an Apple Silicon Mac (`arm64`). On Linux, use an `x86_64`
distribution. Open a terminal in the repository root and follow
[Install and start GrAIde](#install-and-start-graide).

### Windows (WSL 2)

On x86-64 Windows, run the application in Ubuntu under WSL 2. If you need to
install it, run this command from PowerShell as Administrator, then restart
Windows. See [Microsoft's WSL installation guide](https://learn.microsoft.com/en-us/windows/wsl/install).

```powershell
wsl --install -d Ubuntu
```

Open Ubuntu from the Start menu and complete its first-run setup. Clone or
copy the repository into your Ubuntu home directory, then follow
[Install and start GrAIde](#install-and-start-graide) from the Ubuntu terminal.
Open the app in your Windows browser once the server is running.

### Install and start GrAIde

Install [uv 0.10.12](https://github.com/astral-sh/uv/releases/tag/0.10.12) if you
do not already have that version.

```sh
curl -LsSf https://astral.sh/uv/0.10.12/install.sh | sh
```

If `uv` is unavailable after installation, reopen the terminal. From the
repository root, build the locked development environment and start the demo.
The build installs CPU dependencies in `venv/` and downloads Python 3.12 if
needed. Use `./graide build --cuda` for an x86-64 Linux CUDA environment.

```sh
./graide build
./graide run
```

Open `http://localhost:8000`, select **Start a scan**, and use **Upload from
this device** to submit front and back photos. Press `Ctrl+C` in the terminal
to stop the server.

The demo uses the bundled `grade-v3` checkpoint by default. Pass `--checkpoint`
with a saved `.joblib` or `.pt` model to try a different model, or use
`./graide run --capture-only` to test uploads without grading. The corner model
may download pretrained ResNet-18 weights on first use.

### Use the development CLI

Run `./graide` in a terminal for the interactive menu. For repeat runs, use
the commands directly.

```sh
./graide grade --front front.jpg --back back.jpg
./graide grade --front front.jpg --back back.jpg --source phone_slab --checkpoint models/trained/forest-v1.joblib
./graide train grade-v3 --help
./graide train forest --help
./graide train paired-resnet18 --help
```

Terminal grading prints the estimate, class probabilities, and any explanations.
It saves evidence and other grading artifacts under `results/predictions/cli/`
unless you pass `--output-dir`. Training uses a manifest and preprocessing
summary. See the [model rebuild instructions](models/trained/README.md#rebuilding)
for dataset preparation. `./graide run --help` and `./graide grade --help` list
the other flags.

### Scan from a phone

Connect the computer and phone to the same trusted Wi-Fi and run `./graide run`.
On macOS and native Linux, the launcher detects the computer's LAN address at
startup and uses it in the scan QR code. On the computer, open
`http://localhost:8000` and select **Start a scan**. Scan the QR code with the
phone camera and submit the **Front** and **Back** photos. The computer updates
automatically. Scan the new QR code when starting another scan.

Restart GrAIde after switching networks so it picks up the new address. To run
the demo for desktop uploads only, use `./graide run --host 127.0.0.1`.

If the launcher cannot detect the right address, find it in macOS Wi-Fi
settings under **Details** and **TCP/IP**, with `ip -4 address` on Linux, or
with `ipconfig` in Windows PowerShell. Substitute that address here.

```sh
./graide run --host 0.0.0.0 --port 8000 --lan-url http://192.168.1.25:8000
```

On Windows, run the server command in Ubuntu and use the Windows Wi-Fi address
for `--lan-url`. WSL 2's default NAT setup can require port forwarding for the
phone to reach the server. See the [WSL phone access instructions](docs/design/demo.md#access-the-demo-from-a-phone-when-the-server-runs-in-wsl).

If the phone cannot open the QR link, try the phone access URL printed at
startup. See the [demo runbook](docs/design/demo.md) for connectivity checks
and rehearsal steps.

## Contributor commands

After installing the CPU dependencies, run these commands from the repository
root.

```sh
export UV_PROJECT_ENVIRONMENT=venv
uv run --no-sync python -c 'import graide; print(graide.__file__)'
uv run --no-sync ruff check .
uv run --no-sync pytest
```

The CPU setup installs GrAIde in editable mode along with the development
tools. Using `venv/` avoids an editable-import issue on some macOS setups.
Set `UV_PROJECT_ENVIRONMENT` again when opening a new shell. On Linux the CPU
extra uses PyTorch's CPU wheels. On macOS it uses the native PyPI wheels. OpenCV
uses the headless build (`import cv2`) so it can run without desktop GUI libraries.

`pyproject.toml` declares dependency constraints, and `uv.lock` records exact
versions and wheel hashes, including transitive dependencies. When changing a
dependency, run `uv lock`, review the result, and commit both files. GitHub
Actions runs the same locked CPU install, lint, and tests on pull requests and
pushes to `main`. The checks need no datasets, model weights, or credentials.

### NVIDIA GPU and Colab

On Linux x86-64 with a CUDA 12.8-compatible NVIDIA driver, use the `cuda` extra
for training. Choose one of `cpu` and `cuda` per environment.

```sh
uv sync --locked --extra cuda --no-dev
uv run --no-sync python -c 'import torch; assert torch.cuda.is_available(); print(torch.cuda.get_device_name())'
```

In [Google Colab](https://research.google.com/colaboratory/runtime-version-faq.html),
select a GPU runtime and switch to the repository root. Install the same uv
version with `%pip install uv==0.10.12` and set the environment directory with
`%env UV_PROJECT_ENVIRONMENT=venv`. Prefix the shell commands above with `!`.
Run project commands through `!uv run --no-sync` to use the locked Python 3.12
environment from notebook cells.

## Collect data

The CSV collectors write one row per image pair to `data/manifests/cards.csv`
(`graide.collection.manifest`), with paths relative to `data/`. `grade` holds
only grades PSA assigned; team estimates for raw cards go in `human_grade`.

```sh
# PSA 10 scans (needs PSA_API_TOKEN and REEF_API_KEY), then merge into cards.csv
uv run --script scripts/collect_psa10_pokemon.py
uv run --no-sync python -m graide.collection.manifest --import-psa10

# PSA scans for a list of certs with known grades (1 PSA call per cert)
uv run --no-sync python -m graide.collection.psa_certs   # reads data/manifests/psa_cert_list.csv

# Photos of PSA slabs from eBay listings, all grades (needs EBAY_CLIENT_ID and
# EBAY_CLIENT_SECRET from a Production keyset). Check the title filter first.
uv run --no-sync python -m graide.collection.ebay --dry-run --grades 9 --per-grade 20
uv run --no-sync python -m graide.collection.ebay
uv run --no-sync python -m graide.collection.ebay --grades 7 6 5 4 3 --per-grade 600

uv run --no-sync python -m graide.collection.manifest --summary
```

Copy `.env.example` to `.env` for the keys. eBay photos are saved under
`data/raw/ebay_slabs/`, which Git ignores; share the folder through the team
drive.

The [v1 manifest and annotation schema](docs/design/card-data-schema.md) defines
the JSONL exchange format and includes synthetic examples and validation commands.
Use the [PSA pilot runbook](docs/design/psa-pilot.md) to collect or import
official scan pairs directly into the v1 manifest.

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
│       ├── drawings/             # Dimensioned and assembly drawings
│       ├── exports/              # STEP solids and printable STLs
│       └── references/           # Component dimensions and design references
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
└── tests/                        # Package smoke tests and future pipeline tests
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
scikit-learn, and Google Colab GPUs. Data access methods and the demo interface
framework remain to be chosen during implementation.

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
`data/processed/`. The v1 manifest connects printed identities, physical cards,
captures, paired images, and known PSA grades. The annotation file holds
independent human ratings. Save future split assignments in `data/splits/`.

The `.gitignore` excludes image datasets, saved models, and generated results
from routine commits. Manifests, annotations, split definitions, notebooks, and
CAD files can be versioned. Do not use Git for bulk datasets or model weights;
document their storage location and retrieval process when those exist.

## Evaluation plan

See the [evaluation runbook](docs/design/evaluation.md) for freezing the
dataset splits and running the training-derived majority baseline.
See the [paired ResNet-18 runbook](docs/design/resnet18.md) for training and
comparing the neural baseline.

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

The holder is intended to support consistent camera position and card alignment
when photographing front and back images against a plain dark background with
even lighting. The [camera holder hardware README](hardware/camera_holder/README.md)
links to the STEP models, print-ready STLs, and drawings, and lists the
measurements still needed for physical validation.

## Proposal milestones

| Dates (2026) | Planned work |
| --- | --- |
| Nov 9–15 | Repository setup, scan collection pipeline, first 1,500 cards, card isolation, initial phone photos |
| Nov 16–22 | Reach 3,000–5,000 cards; centering, whitening, and fraying; 40 hand measurements; human study |
| Nov 23–29 | Fine-tune ResNet-18, train the random forest, evaluate on held-out PSA scans |
| Nov 30–Dec 6 | Phone-photo evaluation, visual explanations, 30 hand-marked cards, pricing, demo, draft report |
| Dec 7–11 | Live demo, final report, and repository documentation; submission by December 11 |

These are the proposal's planned milestones, not a record of completed work.
