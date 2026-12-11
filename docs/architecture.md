# GrAIde technical overview

```mermaid
flowchart TD
    Desktop[Desktop browser] --> Upload[Flask scan upload]
    Phone[Paired phone via QR code] --> Upload
    Upload --> Validate[Validate both images and save originals]
    CLI[Local grade command] --> Validate
    Validate --> Detect[OpenCV card boundary detection]
    Detect --> Rectify[Perspective correction for each side]
    Rectify --> Features[Corner embeddings and condition measurements]
    Features --> Ridge[Ridge grade score with photo feature offset]
    Ridge --> Center[Convert to class weights and apply centering adjustment]
    Center --> Results[Grade estimate and probabilities]
    Features --> Evidence[Corner scores and centering and whitening overlays]
    Ridge --> Evidence
    Evidence --> Results
    Results --> PDF[Downloadable PDF]
    Rectify --> OCR[OCR on rectified front]
    Results --> OCR
    OCR --> Lookup[Editable card identity and price lookup]
    Lookup --> Prices[Saved or cached prices and PokeInvest]
```

The diagram shows the default scanner. A desktop or its paired phone submits
a distinct front and back pair. Flask queues preprocessing and grading in the
background and the clients poll for status. The terminal command uses the same
grading adapter. OCR and pricing run after a successful web scan. The PDF
contains the grade, probabilities, measurements and available evidence.

## Where to look

| Location | Responsibility |
|---|---|
| [Application](../src/graide/app/web.py) and [upload validation](../src/graide/app/capture.py) | Scan sessions, QR pairing, image validation, background work and results |
| [CLI](../src/graide/cli.py) and [grading adapter](../src/graide/app/grading.py) | Launch the app or grade a local pair and verify the model result |
| [Preprocessing](../src/graide/preprocessing/__init__.py), [tray detector](../src/graide/preprocessing/tray.py) and [PSA detector](../src/graide/preprocessing/psa_scan.py) | Find the card and rectify each side. The specialized PSA detector is used to generate offline scan overrides |
| [Features](../src/graide/features/__init__.py) and [evidence](../src/graide/explainability/__init__.py) | Measure centering and whitening and render the grading overlay |
| [Models and evaluation](#machine-learning-methods) | Implement the three estimators, split the data and score predictions |
| [OCR](../src/graide/identify.py), [pricing](../src/graide/pricing/__init__.py) and [PDF](../src/graide/app/report.py) | Suggest an identity, retrieve prices and export results |
| [Data](../data/manifests), [checkpoints](../models/trained) and [camera holder](../hardware/camera_holder/README.md) | Versioned manifests, evaluation fixtures, inference artifacts and capture hardware |

## Machine learning methods

All three methods train on card images or measurements from rectified pairs
and use five classes, ordered from `6_or_below` to `10`.

### Paired ResNet-18

A shared [ResNet-18 backbone](../src/graide/models/paired.py) initialized with
ImageNet weights embeds the front and back separately. A linear five-class
head consumes the concatenated 512-element embeddings. The pilot used
160 × 224 RGB inputs, ImageNet normalization, no random augmentation,
seed 42, AdamW at 0.0001 with weight decay 0.01, batch size 8, and 15 epochs.
Training uses class-weighted cross-entropy. Checkpoint selection minimizes
unweighted validation cross-entropy. Epoch 1 won. Training loss fell to
0.023 while validation loss ended at 2.200, consistent with overfitting.
[Training and evaluation details](design/resnet18.md).

### Centering random forest

The [random forest](../src/graide/features/forest.py) compares the four
left/right and top/bottom centering offsets from both sides with a larger
set that also measures whitening. The saved classifier uses the four
centering offsets, 300 trees, a minimum leaf size of three and balanced
class weights. Its class probabilities come from the forest and the
deployment adapter applies the centering adjustment before normalizing.
It serves as a comparison for how much can be predicted from centering alone.

### Corner-based ridge regression

[Corner extraction](../src/graide/features/corners.py) rotates the four
100-pixel patches from each side to a common orientation. It converts them to
grayscale, stretches intensities between their 1st and 99th percentiles,
masks pixels outside the rounded corner, and resizes to 224 × 224 with
ImageNet channel normalization. A frozen ImageNet ResNet-18 provides 512
features per patch. Concatenating per-feature means and maxima for each side
produces 2,048 input features.

The [grade model](../src/graide/features/model.py) standardizes these features,
keeps 20 PCA components and fits ridge regression with alpha 10 to ordered
grade bins 0 through 4. Deployment adds the mean PSA-scan vector minus the
mean raw tray-photo reference vector. The continuous prediction becomes
five normalized Gaussian weights using the cross-validation residual spread
(with a minimum standard deviation of 0.6 bins). Grades above the measured
centering cap retain one quarter of their weight before renormalization.
The overlay also evaluates each corner by repeating its embedding on its side.

The corner model was chosen for its localized evidence and because it had
lower bin MAE than the centering forest in the recorded 165-card comparison.
The constant PSA 9 baseline still scored slightly better on bin MAE and
within-one-bin accuracy. The corner model has no dedicated surface-defect
classifier, and the photo offset assumes similar average condition in the
reference and PSA samples. Lighting, glare, sleeves and full-art borders can
affect measured evidence. The model has no labelled phone-photo accuracy
estimate. [Results and provenance](results/README.md).
