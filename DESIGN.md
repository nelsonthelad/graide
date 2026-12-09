---
name: GrAIde
description: A Pokédex-inspired photo scanner and grading workspace for Pokémon card collectors.
colors:
  shell-red: "#c8102e"
  shell-edge: "#820c25"
  action: "#ffcb05"
  action-hover: "#ffe071"
  action-ink: "#28200b"
  focus: "#ffe156"
  screen-green: "#84f6a8"
  segment-on: "#73dd99"
  segment-available: "#1c392c"
  segment-off: "#355546"
  screen: "#102720"
  screen-deep: "#091c17"
  surface: "#142e25"
  wash: "#214337"
  photo-mat: "#0a1f19"
  upload-well: "#18382c"
  upload-dragging: "#26503a"
  ink: "#effcf2"
  muted: "#b5d4c0"
  screen-line: "#527764"
  field-edge: "#719381"
  bezel: "#a6b6a4"
  backdrop: "#d9d1c5"
  shell-ink: "#fff8ef"
  warning: "#ffe6a8"
  warning-surface: "#40301c"
  error: "#ffc2b8"
typography:
  display:
    fontFamily: 'Sora, "Segoe UI", system-ui, sans-serif'
    fontSize: "clamp(2.2rem, 4.3vw, 3.85rem)"
    fontWeight: 600
    lineHeight: 1.05
    letterSpacing: "-.04em"
  headline:
    fontFamily: 'Sora, "Segoe UI", system-ui, sans-serif'
    fontSize: "clamp(2rem, 4.4vw, 3.25rem)"
    fontWeight: 600
    lineHeight: 1.12
    letterSpacing: "-.04em"
  title:
    fontFamily: '"Segoe UI", system-ui, sans-serif'
    fontSize: "1.25rem"
    lineHeight: 1.25
    letterSpacing: "-.02em"
  body:
    fontFamily: '"Segoe UI", system-ui, sans-serif'
    fontSize: "1rem"
    lineHeight: 1.55
  button:
    fontFamily: '"Segoe UI", system-ui, sans-serif'
    fontSize: ".9375rem"
    fontWeight: 670
  label:
    fontFamily: '"Press Start 2P", ui-monospace, monospace'
    fontSize: ".57rem"
    fontWeight: 400
  grade:
    fontFamily: '"Press Start 2P", ui-monospace, monospace'
    fontSize: "clamp(1.15rem, 3.2vw, 2.55rem)"
    fontWeight: 400
    lineHeight: 1.6
    letterSpacing: "-.04em"
rounded:
  shell: "clamp(24px, 3.5vw, 48px)"
  display: "16px"
  panel: "14px"
  photo-well: "10px"
  readout: "9px"
  control: "8px"
  segment: "1px"
spacing:
  compact: "8px"
  inline: "12px"
  section: "16px"
  workspace: "20px"
  shell-inset: "clamp(14px, 2.3vw, 34px)"
components:
  button-primary:
    backgroundColor: "{colors.action}"
    textColor: "{colors.action-ink}"
    typography: "{typography.button}"
    rounded: "{rounded.control}"
    padding: "9px 18px"
  button-primary-hover:
    backgroundColor: "{colors.action-hover}"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.button}"
    rounded: "{rounded.control}"
    padding: "9px 18px"
  button-secondary-hover:
    backgroundColor: "{colors.wash}"
  text-field:
    backgroundColor: "{colors.screen-deep}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "8px 11px"
  site-header:
    backgroundColor: "{colors.shell-red}"
    textColor: "{colors.shell-ink}"
  capture-workspace:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.panel}"
  upload-well:
    backgroundColor: "{colors.upload-well}"
    textColor: "{colors.ink}"
    rounded: "{rounded.photo-well}"
  photo-preview:
    backgroundColor: "{colors.photo-mat}"
    textColor: "{colors.screen-green}"
    rounded: "{rounded.photo-well}"
  example-readout:
    backgroundColor: "{colors.screen-deep}"
    textColor: "{colors.screen-green}"
    typography: "{typography.label}"
    rounded: "{rounded.readout}"
  evidence-segment:
    backgroundColor: "{colors.segment-off}"
    rounded: "{rounded.segment}"
    height: "10px"
  evidence-segment-available:
    backgroundColor: "{colors.segment-available}"
  grade-summary:
    backgroundColor: "{colors.screen-deep}"
    textColor: "{colors.screen-green}"
    typography: "{typography.grade}"
    padding: "clamp(18px, 4vw, 36px)"
---

# Design System for GrAIde

## Overview

**Pokédex Scanner**

GrAIde presents the entire scan inside a red device shell. A blue lens and three LEDs frame the wordmark. Dark teal displays with light bezels give the collector a consistent view from the example photos through capture, processing, and results.

Collectors start with the yellow action and read grades and readouts in green. Front and Back keep the same order through capture and review.

**Key Characteristics**

- Beveled red enclosure with inset, scan-lined screens
- Real paired photos framed by green corner marks
- Pixel type for short screen labels and the grade
- Reported evidence in the evidence panel, separate from grade probabilities

## Colors

### Primary

- **Shell red** forms the outer case, with a darker red lower edge and a lighter inset highlight.
- **Yellow** fills primary actions and highlights the card category in the home heading. Brighter yellow distinguishes hover and keyboard focus.

### Secondary

- **Screen green** marks scan corners, grades, and readable availability states. Solid green segments fill the illustrative meters on the home screen.
- **Blue** belongs to the decorative optical lens. Red, amber, and green LEDs beside it are decorative.

### Neutral

- **Dark teal** carries the work surfaces. Deeper teal separates grade panels, fields, and readouts from the display around them. The light bezel defines the outer screen edge.
- **Pale green-white and muted green** carry primary and supporting text. Green-gray rules separate panels, outline controls, and mark unlit readout segments. The warm backdrop shows around the desktop enclosure.
- **Warm amber and coral** mark warnings and errors alongside status text. Keep the QR image on white.

## Typography

Use locally hosted Sora (600) for the wordmark and primary headings. Segoe UI and the system sans-serif fallback carry instructions, controls, evidence, and market prices. Align probability percentages and prices with tabular numerals.

Use locally hosted Press Start 2P for the grade, example captions, side labels, and short processing labels. Keep it to brief text with generous line height. The font ships under the SIL Open Font License 1.1, with the license beside the font file.

## Layout

The home enclosure is centered in the viewport and capped at 1120px. A fixed layer of falling Poké Balls sits behind the enclosure throughout the scan flow. The home intro and example sit side by side on wide screens. On shorter screens, the example readout folds away first, followed by the sample panel when space is tighter. Scan and report enclosures can expand to 1424px and scroll with their content. Desktop upload and phone pairing share a bordered workspace. The phone capture column is capped at 680px within the screen.

At 760px, the home shell keeps an outer gutter and the intro, example, upload, and pairing sections stack. Both card faces stay side by side. At 510px, per-side photo controls stack, upload reduces to the file controls, and the predicted grade moves above the readouts and probabilities.

## Elevation & Depth

Use an inner highlight, dark lower lip, and soft exterior shadow on the red shell. An inset teal keyline gives the display depth behind its light bezel. A subtle repeating scan line runs across the screen surfaces. The lens uses a radial gradient, inset shading, and a red rim. Interior panels rely on tone and borders to group content.

## Shapes

The outer shell has a broad, fluid radius. Interior screens have 16px corners, workspace panels 14px corners, and photo wells 10px corners. Buttons and fields use 8px corners. The round lens, three LEDs, cross-shaped directional pad, and round A/B buttons are enclosure details.

## Components

- **Actions and fields.** Yellow primary actions and outlined teal secondary actions use a 46px minimum height. A 3px yellow focus outline sits 3px from the control. Disabled actions use muted green. Text fields and selects sit on the deepest teal with a clear border.
- **Example scan.** Upright Front and Back panels show genuine bundled photos of Riolu 076/132, with green corner marks and visible card edges. JPEG comments record the original project captures under `data/interim/`. The PSA 9 Mint readout is labeled “Illustrative result,” and its filled segmented meters are decorative.
- **Capture workspace.** The upload picker and phone handoff sit together. Use labeled side-by-side previews for front and back, a high-contrast QR code, a copyable phone link, and side-specific retakes. Preserve full card edges in capture and evidence photos.
- **Scan status.** The connection LED has a Phone: off or Phone: on label. A spinning Poké Ball and stage-based progress bar accompany the current grading step. The example beam sweeps down and back up. A short fade and vertical movement introduce new screens and the report. Reduced motion makes the balls static and skips screen transitions and the example sweep.
- **Results.** The summary pairs the prediction with its model probability and the next most likely grade. All five probabilities count up once with their bars. Reduced motion displays the final values immediately. Give each reported criterion a tile, with separate front and back centering tiles showing the horizontal and vertical border ratios. Follow the tiles with model notes, then show annotated images with full-size links and the market price lookup. Show original photo previews during capture and retakes.
- **Diagnostics.** The home toggle appears at `/?debug=1`. The opt-in panel keeps the scan timeline, diagnostic images, and preset grading action inside the same device enclosure.

## Do's and Don'ts

- Do preserve the entire card and its corners in capture previews.
- Do retain source provenance with the bundled example photos.
- Do pair connection, evidence, and warning colors with readable status text.
- Do keep the home sample explicitly labeled as illustrative.
- Do reserve pixel type for grades and brief display labels.
