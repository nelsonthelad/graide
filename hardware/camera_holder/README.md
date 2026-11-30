# GrAIde camera enclosure and holder

Revision **v0.1** is a CAD-only prototype for repeatable front and back capture of raw Pokémon cards and PSA slabs. The fixture holds a phone rear-camera-down over a matte black staging surface. Two side baffles support the camera bridge and leave the front and rear open for loading and diffuse lighting. Two removable guides locate the card or slab on the same lens axis. Lift the guide before each exposure to leave every edge and corner visible. [Issue #11](https://github.com/nelsonthelad/graide/issues/11) · [Issue #5](https://github.com/nelsonthelad/graide/issues/5)

## Design dimensions and measurements needed

Dimensions are in millimetres. The origin in plan is the lens axis and target centre, with positive X toward the right and positive Y toward the rear as viewed from the loading edge. Z starts at the underside of the printed base. The dimensions below are the inputs for this revision. Pilot dimensions and the intended phone model are still pending.

- **Phone and case.** The starting envelope is 78 × 162 × 10, with the active rear lens 12 from the left edge and 15 from the rear edge in its installed, lens-down orientation. The modeled camera bump is 33 × 31, inset 2 from both edges, protruding 3 below the body, with the lens face 2.5 below the body. Record the manufacturer, model, case, body size and corner shape, selected lens and its XY and Z offsets, camera cluster extents, and any buttons that must clear the rim or straps. Check the strap positions with the actual device.
- **Raw card.** The nominal Pokémon card is 63.5 × 88.9 with an assumed thickness of 0.3. The guide opening is 64.7 × 90.1, with 0.6 nominal clearance per edge. Measure the width, length and thickness of representative cards in their actual capture condition. A sleeve changes the envelope and can add glare.
- **PSA slab.** The provisional envelope is 86 × 140 × 9. The guide opening is 87.6 × 141.6, with 0.8 nominal clearance per edge. Measure the largest pilot slab, including raised seams and feet. Measure the height of the visible card plane inside the slab and any front/back differences.
- **Capture geometry.** The lens face is 184 above the installed 1 mm mat. The modeled rectilinear field of view is 50° across the short image axis and 64° along the long axis. Photograph a grid at the intended raw-card and slab heights using the selected lens, aspect ratio and crop. Record the lens-to-grid distance and visible width and height to estimate the effective field of view. Record the photo app settings, focus behavior, lens switching, alignment, and usable card pixels in the pilot.
- **Fixture and lighting.** The base footprint is 230 × 246. The empty printed assembly is 230 × 277 × 197.5, including the 31 mm front bridge overhang. Allow extra space for the phone, feet, and lights. The model checks a 180 wide × 135 high clear lighting path through the bay, beginning 30 above the base underside. Measure the available bench space, lamp and diffuser sizes, placement and angle, and the installed matte liner and phone pad thicknesses.
- **Fabrication allowances.** The phone well has 0.6 clearance per side, the camera window has 1 per side around the bump, the locating guides have 0.5 diametral clearance on their pins, and M4 screw holes are Ø4.5. Measure the actual screw heads and heat-set insert specs. Check printed hole sizes, bridge flatness, and guide movement with test features from the chosen printer and material before reprinting the fixture. Adjust pilot sizes and clearances in the source as needed.

## Parts and materials

The [exports](exports/) are generated from the same v0.1 source. Each printed design has a STEP and STL. The assembly STEP places the base, two baffles and bridge. The guides are separate because they are temporary tooling. STEP uses millimetres. Import the unitless STL coordinates as millimetres.

- **1 base** · 230 × 246 × 6.
- **2 identical side baffles** · 16 × 88 × 178.5 each. Each has two 16 × 16 posts joined by a 4 mm web.
- **1 camera bridge** · 228 × 176 × 13 overall, with an 8 mm deck, 5 mm rim and 35 × 33 camera window.
- **1 raw guide and 1 slab guide** · Both 3 mm thick with finger reliefs and locating holes on 62 mm centres.
- **8 M4 heat-set inserts** · Select inserts compatible with the modeled Ø5.2 × 8 deep pilots, or update the pilots to the insert maker's specs.
- **4 M4 × 10 low-profile screws** for the base and **4 M4 × 14 screws** for the bridge. Base heads must fit within Ø8.5 × 3.2 deep underside recesses. Screw reach into the lower and upper pilots is 7.2 and 6 mm respectively. Check thread engagement and bottoming with the chosen inserts.
- **2 Ø3 × 8 smooth locating pins** with suitable adhesive, **4 rubber feet**, **4 low-profile non-marking phone seat pads** around 8 × 12 × 1, and **2 soft hook-and-loop straps** up to 15 mm wide and about 2 mm thick at the slots.
- **1 clean, smooth matte black liner** cut to 194 × 234 with a total installed thickness of 1. Use a liner that will support a raw card without scratching it. Secure it flat with adhesive underneath the liner.
- **2 external diffuse lights** with independent supports. Start from opposite open ends and alter the angle and distance during the pilot to reduce glare and shadows.

Print in matte black PETG by FDM. Starting slicer settings are a 0.4 mm nozzle, 0.20 mm layers, four walls, five top and bottom layers, and 20% infill. Increase wall count locally around posts as needed for the inserts. Lay the base underside, bridge underside, and each guide flat on the bed. Print the baffles upright on their post ends with a brim and inspect the blind-pilot roofs. Check the slicer preview for the base head recesses, fine holes, bed exclusions and brim fit. The base needs at least 230 × 246 of unobstructed bed area before any brim. Deburr the printed parts and round sharp edges on the guides before bringing them near cards.

## Assembly and capture

1. Install the eight inserts flush with the post ends. Fasten the baffles to the base from below, then secure the bridge from above. Add the four rubber feet near the outside corners, clear of the screw pockets. Set the fixture on a level bench with room for the front overhang.
2. Bond the two locating pins into the front pockets, set the matte liner centred between the baffles, and check that both guides can lower onto the pins and lift vertically. The pins project 3 above the base and 2 above the mat.
3. With the base front at negative Y, place the four phone support pads on the bridge deck at X = 0 and 54, and Y = −104 and −40 for the provisional phone. Keep pads clear of the camera window and strap slots. Thread two straps through the slot pairs. Lower the phone into the rim with the selected rear lens over the window. Tighten the straps across the screen side so the phone stays seated on the pads. Check button clearance and use the finger relief for removal after releasing both straps.
4. Lower the selected alignment guide over the pins. Place the clean raw card or slab on the matte liner using the opening. Lift the guide clear before shooting. Handle raw cards by their edges and lift them to flip front to back. Return each face to the same guide position with the same top orientation and remove the guide again. Keep the camera fixed.
5. Use the same phone, lens and settings for each pair. Keep both lights fixed with even illumination, use a timer or remote shutter if needed, and check the frame for clipped edges, blur, glare and shadows. Associate the two shots with the same physical-card ID. For the pilot, repeat the setup and capture on at least three cards and record the accepted dimensions and settings with the capture protocol in issue #5.

## Edit and regenerate

[CadQuery 2.6.1](https://pypi.org/project/cadquery/2.6.1/) with Python 3.11 was used for this revision. Open [cad/fixture.py](cad/fixture.py) in a text editor and edit the `Dimensions` defaults. The individual part functions, `parts()`, and `assembly()` are the native parametric CAD source. For a visual review, open the generated STEP in a STEP-capable CAD viewer. To iterate on the native model from an interactive Python session started in `cad/`, import `Dimensions`, `parts`, and `assembly` from `fixture`.

From this hardware directory, create a separate Python environment and regenerate all deliverables.

```powershell
python -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r cad/requirements.txt
& ./.venv/Scripts/python.exe cad/generate.py
```

On macOS or Linux, use `.venv/bin/python`. Pass `--output <directory>` to regenerate in a separate location for comparison. When publishing a changed geometry revision, update `REVISION` in `cad/fixture.py`, regenerate the files, and update the dimensions and validation record below. The three A4 SVG sheets cover [the base and baffles](drawings/v0.1-base-and-baffles.svg), [the bridge and both guides](drawings/v0.1-bridge-and-guides.svg), and [assembled and exploded views](drawings/v0.1-assembly.svg).

## Validation record

**CAD-only checks passed for the provisional inputs.** The generator checks solid validity, assembly interference, card and guide clearances, the phone/bump insertion path, the seat pads and strap paths, fastener reach and shank clearance, the nominal print envelope, lighting clearance and the lens field volume. The field clears the bridge and lies on the matte liner. The six STEP files were reimported and checked for validity, solid counts, volumes and bounds. The five STL files were checked for closed manifold edges.

The modeled field dimensions use `2 × distance × tan(FoV / 2)` independently along each image axis. The calculation uses the top of the sample envelope and requires at least 5 mm beyond every sample edge.

- **Raw card** · 183.7 mm working distance gives a 171.3 × 229.6 mm frame, with 53.9 mm horizontal and 70.3 mm vertical margins per edge.
- **PSA slab** · 175.0 mm working distance gives a 163.2 × 218.7 mm frame, with 38.6 mm horizontal and 39.4 mm vertical margins per edge.

**Physical fit, retention and capture validation are pending.** After measuring the actual gear and updating the source, check printed part flatness, insert engagement, insertion and retention on the bench, and access with the lights installed. Capture front/back pairs and repeats with both formats. Record full-edge visibility, alignment, usable pixels, blur, glare and shadows using the actual lens and lighting.
