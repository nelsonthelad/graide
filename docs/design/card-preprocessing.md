# Card preprocessing

Run the batch command on a v1 card manifest after validating it with the
[dataset validator](card-data-schema.md). The batch command checks the manifest
structure and paths. The dataset validator also checks image checksums and
annotations.

```sh
uv run --no-sync python -m graide.preprocessing \
  --manifest data/manifests/pilot.v1.jsonl \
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

Before closing issue #4, review at least 10 real front/back captures across
scans and phone photos. Include rotation, perspective, and glare. Check
that each accepted crop excludes the slab and any label, then record the
number of pairs accepted, the failures observed, and where teammates can
retrieve the contact sheet. Store originals and generated images outside Git.
