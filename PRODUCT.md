# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

GrAIde is for Pokémon card collectors and vendors considering which raw cards to submit for grading. The scan interface prioritizes first-time collectors.

## Product Purpose

Estimate a PSA grade from front and back photos, show the distribution of possible grades, and give users evidence they can inspect alongside market prices.

## Operating Context

The Flask demo supports desktop uploads and phone capture over a shared network. A desktop scan can request originals from a connected phone once both previews are ready. Phone capture also works from the phone's own submit control.

## Capabilities and Constraints

- Accept front and back JPEG or PNG photos, with separate modes for raw cards and PSA slabs.
- Keep scan progress, side-specific retakes, grading retries, evidence images, and the market-price lookup available.
- Keep the opt-in debug timeline, diagnostic images, and synthetic preset scan.
- Present grades as model predictions. Evidence and lookup coverage depend on the input and service availability.
