# Card preprocessing

Run the batch command on a v1 card manifest after validating it with the
[dataset validator](card-data-schema.md). The batch command checks the manifest
structure and paths. The dataset validator also checks image checksums and
annotations.

```sh
uv run --no-sync python -m graide.preprocessing \
  --manifest data/manifests/psa_pilot.v1.jsonl \
  --data-root data \
  --output-dir data/interim
```

Each run writes a new directory with `summary.json`, a contact sheet of up
to 10 pairs, and per-capture `preprocessing.json` files. The contact sheet
samples across sources and outcomes. It shows the outlines on the original
images, which may include PSA grades. Use it for local review. Model inputs
come only from pairs marked `ready` and use the rectified paths in their
metadata. Quarantined captures are counted and skipped. For a `review` pair,
the side metadata explains which image needs attention.

The run summary records the source manifest SHA-256. Ready side metadata
records the hashes of the original and rectified images for training input
verification.

## Geometry and review

Submit upright cards with four visible corners, a plain contrasting
background, and even light. Phone EXIF orientation is applied for detection.
Automatic detection uses the visible outline and cannot infer whether the
artwork itself is upside down. For known slab sources, keep the entire slab
in frame so its outline can help distinguish the card from the label. Glare,
low contrast, tight framing, and more than one plausible outline can require
a retake or manual review.

For the illuminated camera rig, keep the entire light ring and both finger
cutouts in view. Preprocessing uses the rim to narrow the search to where
the card sits, then fits four lines to the visible card edges. The rim is
never used as the card boundary once the rig is recognized. If the edge
fits disagree or a side is obscured, the capture needs review. For accepted
tray photos, the crop moves each edge slightly outward based on the spread of
the nearby edge samples. This protects the border against small fitting errors.

Each ready side also includes a padded `review-<side>.png` and an annotated
`review-<side>-outline.png`. Cyan marks the estimated physical edge and
orange marks the crop boundary. Use the plain review image to inspect pixels
under the lines. The review images are separate from the grading inputs.

Rectified images are 630 by 880 pixels, matching the nominal 63 by 88 mm
card ratio. Metadata stores `source_polygon` for the rectified crop,
`estimated_card_polygon` for the detected physical edge, and
`card_polygon_rectified` for the same estimate in the rectified raster.
Use the estimated physical edge when measuring borders. The stored
perspective transforms let you map between the source, crop, and padded review
images. Source coordinates refer to the stored raster before EXIF rotation.
Crop boxes use rectified pixel coordinates as
`[x, y, width, height]` with exclusive right and bottom boundaries.
The corner patches and edge strips use the outer 15 percent on each axis.

After verifying a card's true boundary, pass `--overrides overrides.json`.
The JSON maps capture IDs to sides and ordered corner coordinates in the
stored raster. Every override is marked `manual` in the output metadata.

```json
{
  "pilot-1": {
    "front": [[121, 92], [430, 80], [449, 516], [113, 524]]
  }
}
```

### Official PSA scans

In the original 82-card pilot, the general detector often locked onto the label, the slab's outer edge or the
walls of the recess in official PSA scans, so only 15 of the first 82 pairs
came out ready. `graide.preprocessing.psa_scan` handles these scans instead.
The recess sits in nearly the same place in every slab-cropped scan, so each
side of the card is searched for in a narrow window there. The card's edge is
the step from the recess wall's bright stripes, or the dark band above and
below the card, into the card's smooth border. Each side is then refit as a
line to absorb a slight tilt.

```bash
uv run --no-sync python scripts/psa_scan_overrides.py \
  --manifest data/manifests/psa_pilot.v1.jsonl --data-root data \
  --fixes data/annotations/psa-scan-edge-fixes.v1.json \
  --output data/annotations/psa-scan-overrides.v1.json
```

The command above illustrates the pilot's v1 corrections. For the expanded
manifest, use the v2 fixes and overrides.

The script writes the corners in the overrides format above and a review
sheet in `data/interim/` with each side's four edge midpoints zoomed in. The
red line should sit exactly where the card meets the slab. We reviewed all
164 sides of the pilot this way; the finder got 149 sides right, and 18
edges on the other 15 sides (mostly the top of a front, where it stopped on the slab
above the dark band) are corrected by hand in
`psa-scan-edge-fixes.v1.json` as pixel shifts. Pass the resulting overrides
with `--overrides`; all 82 pilot pairs are then ready.

The scans are not always scaled evenly, so a correct outline's width-to-height
ratio ranges from about 0.70 to 0.735 rather than the card's 0.716. Card shape
is therefore not used as a check.

## What we changed after testing the photos

The first detector passed all 16 pairs from the shared Initial-Photo-Batch,
but the contact sheet showed it had traced the illuminated tray on 31 of
32 sides. Aegislash's back had two plausible rectangles and the larger one
won. Riolu's back was the exception because the tray outline didn't qualify
on that photo. Tightening the aspect ratio alone would still have missed
fronts where glare or artwork broke the card outline.

We now look for the light ring and finger cutouts when the tray is in view.
Once we find the tray, we search inward for the first supported edge on each
side. This lets the detector follow a weak card edge even when an artwork
border has more contrast. We require support on both halves of each edge
and ask for a retake if the fit is uncertain. For photos without the tray,
we check candidate outlines against the image edges before accepting them.

Drapion VSTAR's front showed why getting the general outline right still
wasn't enough. The old right crop ran close to the silver edge. We kept the
estimated edge in the metadata and moved the saved crop slightly outward,
using the spread of the edge samples to decide how far. On Drapion that
added about three pixels on the right at the 630 by 880 output size. A
narrow strip of tray can remain, so use the estimated edge for centering
and edge measurements. Each accepted side has a padded review image and an
overlay that show both boundaries.

## Validation

The final run used the same 16 raw-card pairs. Fourteen pairs passed visual
review with no visible clipping. The front of Ethan's Typhlosion and both
sides of Lumiose Galette were flagged for review. We checked the edge
overlays and compared Drapion's old and new right crop directly. The photos
and review images stay outside Git. The batch command above recreates the
contact sheet and per-side overlays from a manifest.

Synthetic tests cover perspective transforms, crop coordinates, preserving
the full card in a tray, and rejecting an empty tray, an obscured edge, or a
photo that cuts off the card. The slab-label rejection test uses a synthetic
image. Real PSA scans still need a separate visual check before relying on
those crops for training or evaluation.
