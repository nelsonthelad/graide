# Card manifest and annotation schema v1

The manifest and annotations are UTF-8 JSONL files with one object per line.
Every record includes integer `schema_version` set to `1`. Row order is
arbitrary. Blank lines are allowed. Omit optional fields without a value.
IDs are assigned once, stored with the records, and reused across exports.
IDs and code fields use lowercase ASCII letters, digits, underscores, and
hyphens and start with a letter or digit. Each kind of ID has its own namespace.

## Manifest records

| `record_type` | Primary key | Other fields |
| --- | --- | --- |
| `printed_identity` | `printed_identity_id` | `set_code`, `card_number`, `language`, `variant_code`, `artwork_group_id` |
| `physical_card` | `physical_card_id` | `printed_identity_id`, optional `psa_certificate`, optional `psa_grade` and `psa_class` together |
| `capture` | `capture_id` | `physical_card_id`, `source`, `provenance`, `date`, `date_kind`, `status`, `images`, `quarantine_reason` when quarantined |

**Printed identity.** Reuse the ID for the same canonical set, collector
number, language, and variant tuple. Use one agreed set code per set and one
agreed collector number per printing. Collector numbers are strings with
lowercase letters, digits, underscores, hyphens, and optional slashes for
numbers such as `001/020`. Preserve leading zeros. Use lowercase two- or
three-letter language codes such as `en` and `ja`. Use `standard` for the
base printing and separate variant codes for alternate artwork, distinct
finishes, or stamps. Use the same curated `artwork_group_id` for printings
that reuse artwork, including across sets, languages, or finishes. Assign a
new group for different artwork. The validator checks tuple uniqueness and
code syntax. Producers curate canonical codes and artwork groups.

**Physical card.** Assign one ID per individual copy. All captures of a copy
reference that ID, including an official PSA scan and a phone photo of the
same slab. Each PSA certificate is a digit string and belongs to one physical
card. A PSA grade requires a certificate and is a JSON number from 1 to 10 in
half-point steps. Store its mapped class as a string using the project's shared
mapping. Grades below 7 map to `6_or_below`, 7 and 7.5 to `7`, 8 and 8.5 to
`8`, 9 and 9.5 to `9`, and 10 to `10`. Human ratings live in annotations.

**Capture.** Assign a new ID each time a pair is acquired. Retain it when
finishing the same acquisition by adding a missing side. Sources are
`psa_scan`, `ebay`, `box_raw`, `phone_raw`, and `phone_slab`.
`provenance` is a source URL or a stable reference to a retrieval or capture
log. Use a calendar date in `YYYY-MM-DD` and set `date_kind` to `captured` or
`retrieved` according to what the date represents.

**Image pairing.** `images` is an object with `front` and `back` slots.
Each slot has `path` and `sha256`. Use a POSIX path relative to the data
root and the lowercase SHA-256 hex digest of the stored file bytes. Every
present slot must point to a readable image inside the root and match its
checksum. A `complete` capture needs both sides at distinct paths. For an
incomplete or unusable acquisition, set `status` to `quarantined` and provide
a `quarantine_reason`. Omit missing slots. Quarantined captures are excluded
from the usable set.

## Annotation records

Each record has `annotation_id`, `capture_id`, `annotator_id`, `kind`, and
`payload`, in addition to `schema_version`. Use a stable pseudonymous
annotator ID. Image annotations also require `side` and `coordinate_system`
set to `image_px`. Measurements use the stored image raster with origin at
its top left, x increasing rightward, and y increasing downward. Positions
such as left and top are as seen when viewing that raster. Boxes use integer
`x`, `y`, `width`, and `height` with exclusive right and bottom boundaries.

| `kind` | `payload` |
| --- | --- |
| `centering` | `left`, `right`, `top`, and `bottom` border widths in pixels, measured from the outer card edge to the inner frame. Fractions are allowed. Opposite borders must sum to a positive width and leave room for the inner frame. |
| `edge` | `position` is `left`, `right`, `top`, or `bottom`. Include a defect `label` such as `whitening` and a `severity`. |
| `corner` | `position` is `top_left`, `top_right`, `bottom_left`, or `bottom_right`. Include a defect `label` such as `fraying` and a `severity`. |
| `flaw` | Defect `label` such as `scratch` and a `box` inside the image. |
| `glare` | `box` inside the image marking glare. |
| `human_rating` | Independent `overall_grade`, `centering`, `edges`, `corners`, and `surface` ratings from 1 to 10 in half-point steps. One record per capture and annotator. Omit `side` and `coordinate_system` for this capture-level record. |

Severity values are `none`, `mild`, `moderate`, `severe`, and
`unassessable`. Image annotations may refer to a present side of a
quarantined capture for review.

## Validate the synthetic examples

Run from the repository root after the [project setup](../../README.md).
The certificates, images, and ratings below are synthetic fixtures.

```sh
uv run --no-sync python -m graide.collection.validate \
  --manifest data/manifests/synthetic.v1.jsonl \
  --annotations data/annotations/synthetic.v1.jsonl \
  --data-root data
```

Expect three usable captures and one quarantined capture, with exit status
`0`. The PSA scan and phone photo share a physical card. The raw card has
two independent human assessments and no PSA label.

To exercise the rejection path, run the same command with
`--manifest tests/fixtures/invalid_manifest.v1.jsonl`. Expect exit status
`1` and line-specific errors for grade, pairing, and reference failures.
The validator leaves both inputs and the images untouched.

## Downstream use

Preprocessing and annotations can join on `(capture_id, side)`. Retain that
reference on derived assets. For split generation, carry the printed identity,
artwork group, physical card, and image hashes so copies, repeats, and shared
artwork can be grouped and exact duplicate images can be checked across
partitions. For PSA-supervised evaluation use `psa_grade` and `psa_class` from
the physical-card record. Use human ratings for the separate comparison study.
`validate_dataset` returns usable and quarantined capture IDs and diagnostics.
An input with any validation errors yields an empty usable set.

The existing collection commands still write `data/manifests/cards.csv`.
Collector exports can adopt the JSONL contract through a follow-up migration.
