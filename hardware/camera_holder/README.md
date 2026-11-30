# GrAIde camera enclosure and holder

Revision **v0.5** is a compact phone fixture for one unsleeved 63.5 × 88.9 mm Pokémon card. The base is 164 × 176 mm. At centred adjustment the complete printed fixture occupies 180 × 245 mm, including the phone-plate overhang and rear USB-C panel. This reduces base area by 49% and assembled plan area by 32% from v0.3. The ESP32-S2 Mini lives in the lower shell and receives power from an external USB bank. [Hardware issue #11](https://github.com/nelsonthelad/graide/issues/11) · [Capture protocol issue #5](https://github.com/nelsonthelad/graide/issues/5)

The card sits in a lined registration pocket on the floor of a deep well. LED tape sticks directly to its four flat vertical faces and shines inward across the card. Lower each face against the same left and rear pocket edges. Use the end scallops to lift and flip the card. [Dimensioned plan and cross-section](drawings/v0.5-capture-pockets.svg)

## Dimensions and measurements

Dimensions are in millimetres. X is positive to the right as seen from the loading edge, Y is positive toward the rear USB-C panel, and Z starts at the underside of the lower shell. X and Y zero mark the capture target centre. The reference sketches informed the split base, bracing, lighting and plate arrangement. The plate uses the existing strap-retained phone concept to support the phone-photo protocol. [Local references](references/)

- **Phone and case.** Provisional body 78 × 162 × 10. The active rear lens is 12 from the left and 15 from the rear in the installed lens-down orientation. The modeled camera cluster is 33 × 31, inset 2 from both edges and 3 proud of the body, with the lens face 2.5 proud. Identify the phone, case and active lens. Measure their envelopes, button positions, lens offsets, bump extents, and seat pad thickness under compression. The phone pocket has 0.6 clearance per side. The 35 × 33 camera window has 1 per side around the assumed cluster.
- **Raw card.** The pocket measures 64.2 × 89.6, with 0.35 clearance per side for the nominal 63.5 × 88.9 card. Its bare seat is 15 below the wall rim and 1 below the surrounding floor. A 0.5 thick smooth liner leaves a 0.5 locating lip. The model assumes a 0.3 thick card. Check liner thickness, edge clearance and lift access on a spare card.
- **Capture geometry.** The nominal lens height is 115 above the well floor. The plate shifts ±6 in Y to align the lens over the target. The modeled field of view is 50° across the short image axis and 64° along the long axis. Photograph a grid at the intended target heights to measure the visible width and height using the selected lens, aspect ratio and crop. Record working distance, focus behavior, usable card pixels, and lens switching during the pilot.
- **S2 Mini.** The model uses the 25.5 × 34.3 envelope from the local photo. The PCB lands 7 above the shell underside and has a provisional 10 mm component/header height above that seat. The WEMOS V1.0.0 drawing specifies two Ø2.0 holes on 20.4 centres. The row is modeled 3.3 from the antenna end, estimated from the drawing. With the USB connector toward the rear, hole centres are X 15.8 and 36.2 at Y 26.15. Measure the row setback on the actual PCB and confirm screw-head clearance to pads and components. [WEMOS mechanical drawing](https://www.wemos.cc/en/latest/_static/files/dim_s2_mini_v1.0.0.pdf)
- **USB-C breakout.** The reference shows a 20 × 6.6 front flange and an 11.7-wide PCB. The detachable panel has a 12.2 × 5.6 cutout and two Ø2.2 breakout fastener holes on an assumed 16 pitch. The modeled rear body is 14 deep and 4.6 high. Measure flange thickness, screw-hole pitch and diameter, the full PCB and soldered-wire envelope, and the clearance between the chosen cable plug and the screw heads. Print just the panel to check the purchased breakout before printing the shell. [Breakout reference image](references/USB-C%20Breakout%20Dimensions.avif)
- **Lighting and fixture.** The well measures 91.5 × 116.9 inside. The walls provide 14 of flat mounting height. The design assumes adhesive tape 10 wide and up to 3 thick including LEDs. Set the bottom edge 2 above the floor, leaving 2 above the strip. Measure tape width, cut intervals, connector thickness and the assembled wire bundle before printing. The printed assembly is 180 × 245 × 150.5 at centre, with a maximum 251 depth at full forward travel. Allow additional rear space for the USB plug and bend radius.
- **Fabrication allowances.** Pocket clearance per side is 0.35 for the raw card. Main M4 holes are Ø4.5 and the tray M3 holes are Ø3.4. Check your screw heads, inserts, bridge flatness and printed feature sizes. Confirm the lower M4 heads sit flush or recessed with the underside of the tray.

## Printed parts and hardware

The [exports](exports/) include a STEP and STL for each printed design. The assembly STEP contains seven installed printed components, including two identical supports. STEP uses millimetres. Import STL coordinates as millimetres.

- **1 electronics base** · 164 × 176 × 23, with 3 mm walls and floor, four tray bosses, two Ø4.6 PCB screw standoffs, underside nut pockets and two USB-end support pads.
- **1 upper tray** · 164 × 176 × 20, with one fitted card seat, four LED mounting walls and a Ø5 lead hole in the rear corner of the well.
- **1 USB-C panel** · 44 × 18 × 3, secured on the rear wall with two holes 36 apart.
- **2 identical side supports** · 16 × 88 × 98.5 each, with two 16 × 16 posts and a 4 mm braced web.
- **1 top arm** · 171 × 102 × 10, with recessed support screw heads and a camera cutout.
- **1 adjustable phone plate** · 142 × 176 × 13 overall, with an 8 mm deck, a 5 mm retaining rim, four slide slots and a finger relief.
- **12 M4 heat-set inserts** · Four per support and four in the top arm. Use inserts suited to the Ø5.2 × 8 pilots or update the design to the insert maker’s specifications.
- **4 M4 × 10 low-profile screws** to fasten the supports from below the upper tray, **4 low-profile M4 × 14 screws** to fasten the arm to the supports, and **4 M4 × 14 screws with 1 mm washers** to lock the sliding plate. Tray and arm support screw heads must fit the Ø8.5 × 3.2 recesses. Nominal insert engagement is 7.2, 7.2, and 5 mm respectively.
- **4 M3 × 5.7 brass heat-set inserts** (Ø4.6 outside) for the shell’s Ø4 × 7 blind pilots with a 0.3-deep entry chamfer and **4 M3 × 10 screws** to close the tray. Use **2 M3 × 12 screws and nuts** for the rear panel. The breakout provision assumes **2 M2 × 8 screws and nuts**. Confirm the actual breakout’s hardware. [Tray insert design dimensions](https://cnckitchen.com/s/CNCKitchen_Heat-Set-Insert-Dimensions-and-Design-Guidelines.pdf)
- **4 rubber feet**, **4 non-marking phone seat pads** around 8 × 12 × 1, **2 soft hook-and-loop straps** up to 15 wide and around 2 thick where they enter the slots, and **2 M1.6 × 8 pan-head screws and 2 M1.6 hex nuts** (3.2 across flats, 1.3 thick) for the S2 Mini. Nylon fasteners provide electrical isolation.
- **1 USB-C panel breakout, 1 ESP32-S2 Mini, 1 external 5 V USB battery bank**, and a cable and strain relief suitable for the chosen breakout. Use a grommet or soft sleeve at the lighting-wire feed if used.
- **1 smooth matte liner** about 63.5 × 88.9 with a total installed thickness of 0.5. Trim the ends to leave the finger scallops open. Use four straight pieces of LED strip up to 10 wide, nominally two 80 long for the end walls and two 100 long for the side walls. Cut at the manufacturer's marked cut points and connect adjacent ends with short flexible jumpers. Measure strip height including adhesive and solder joints.

## Print preparation

Use the [individual STLs](exports/) in their exported orientations. Print one of each plus a second side support. Print the tray well-up, shell cavity-up, phone plate deck-down, USB panel flat, and supports upright with a brim. The arm STL is already flipped onto its broad upper face. Use matte black PETG. Starting settings are a 0.4 mm nozzle, 0.20 mm layers, four walls, five top and bottom layers, and 20% infill. The largest individual part dimension in plan is 176 mm.

CuraEngine 5.11.0 sliced all six STLs on a generic 220 × 220 × 250 mm machine with supports disabled. Each layer contained extrusion and all reported motion stayed inside the build volume. The v0.5 electronics base produced 115 layers, including the underside nut pockets and board standoffs. The other five STL files match the previously sliced meshes byte-for-byte. The upper tray produced 100 layers. Check printer-specific bed exclusions and deburr the card seat before use.

## Power and assembly

1. Heat-set the four M3 inserts from the open top of the empty shell, square and flush with the bosses. Allow them to cool. Fit the USB-C breakout on the outside face of the removable rear panel so the PCB enters the centre opening. Fasten the panel to the rear shell with the nuts accessible inside. Seat the M1.6 nuts in the underside hex pockets. Hold them in place while lowering the PCB onto the two standoffs and two support pads, native USB connector toward the rear. Install both M1.6 × 8 screws from the component side and snug them gently. Verify that the screw tips stay recessed and that solder joints clear the supports. Leave strain relief between the breakout and PCB, then fit the rubber feet.
2. Use a fixed 5 V USB-C sink breakout. Confirm the module presents the required CC pull-downs for a USB-C-to-USB-C power bank. Verify VBUS and ground with a meter before connecting them to the board’s confirmed 5 V input and ground. Disconnect the bank before using the S2 Mini’s own USB connector for programming. Confirm the bank stays on under the intended load. [WEMOS board documentation](https://www.wemos.cc/en/latest/s2/s2_mini.html) · [TI USB-C sink reference](https://www.ti.com/lit/eb/slyy228/slyy228.pdf#page=54)
3. Install the M4 inserts in the supports and arm. Fasten both supports to the tray from underneath. Clean the four inner wall faces. Cut the strip at its marked cut points to fit each straight wall. Adhere each piece with the backing against the vertical wall, its long edge parallel to the floor and emitters facing inward. Connect the ends with short flexible corner jumpers, preserve polarity and data direction as applicable, and pass the supply leads down the Ø5 corner hole. Leave service slack below the tray. Use a driver and power circuit rated for the measured LED load.
4. Fasten the tray to the shell through its Ø3.4 clearance holes with four M3 × 10 screws (4 mm thread engagement), the arm to the two supports, and the slotted phone plate to the arm with washers. Secure the thin liner flat in the inner pocket, with adhesive underneath. Fit phone pads on the plate at local X = 0 and 54, Y = −104 and −40 for the provisional phone. Run the straps through the plate, lower the phone lens-down, and close the straps over the screen. Centre the lens using a grid and tighten all four plate screws.
5. Lower the raw card into its seat. Register against the left and rear walls. Handle raw cards by their edges. Rotate the card to its reverse face and return it to the same orientation and position against the same two walls. Keep the phone and lights fixed between shots. Check for clipped edges, blur, glare and shadows, and associate both images with the same physical-card ID. Repeat captures on at least three cards in the issue #5 pilot.

## Edit and regenerate

Open [cad/fixture.py](cad/fixture.py) in a text editor and edit the `Dimensions` defaults. The individual part functions, `parts()` and `assembly()` are the native CadQuery 2.6.1 model. For visual review, open the generated assembly STEP in a STEP-capable viewer. The CAD environment is separate from the GrAIde application dependencies.

From this hardware directory, use Python 3.11 to regenerate the release.

```powershell
python -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r cad/requirements.txt
& ./.venv/Scripts/python.exe cad/generate.py
```

On macOS or Linux, use `.venv/bin/python`. Pass `--output <directory>` to regenerate elsewhere for comparison. When publishing changed geometry, bump `REVISION` in `cad/fixture.py` and update the dimensions and validation record. The A4 drawings cover the [upper tray and supports](drawings/v0.5-tray-and-supports.svg), [electronics base and USB-C panel](drawings/v0.5-shell-and-panel.svg), [top arm and plate](drawings/v0.5-arm-and-plate.svg), [card pockets and perimeter lighting](drawings/v0.5-capture-pockets.svg), and [assembled and exploded views](drawings/v0.5-assembly.svg).

## Validation record

**CAD and slicer checks passed with the provisional inputs.** The generator checks card, phone and board clearances, mounting screws, wiring access and LED strip envelopes. It checks unobstructed sightlines from each wall strip’s midpoint to the card centre and all four corners. The whole card clears the pocket lip, LED faces and rim at centred and extreme phone-plate positions. The assumed lens gives a 107.4 × 144.0 field at the 115.2 working distance. Check the phone can focus at this distance. The wider frame can include the well walls.

All seven STEP files round-trip as valid solids with matching counts, bounds and volumes. All six STL designs pass the closed-edge mesh check. To evaluate illumination, photograph a matte white target in the seat at fixed exposure and compare its centre, corners and edges. Check a glossy card for glare before recording pilot images.

**Physical fit, retention, wiring, power and capture validation are pending.** Measure the actual phone, board, breakout, plug, fasteners and lights before fabrication. Verify front/back capture, repeat alignment, glare and shadow control, and stable power under the intended load on the prototype.
