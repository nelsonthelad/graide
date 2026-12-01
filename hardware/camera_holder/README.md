# GrAIde camera enclosure and holder

Revision **v0.7** is a compact phone fixture for one unsleeved 63.5 × 88.9 mm Pokémon card. The base is 164 × 176 mm. At centred adjustment the complete printed fixture occupies 180 × 245 mm, including the phone-plate overhang and rear USB-C panel. This reduces base area by 49% and assembled plan area by 32% from v0.3. The ESP32-S2 Mini lives in the lower shell and receives power from an external USB bank. [Hardware issue #11](https://github.com/nelsonthelad/graide/issues/11) · [Capture protocol issue #5](https://github.com/nelsonthelad/graide/issues/5)

A hollow lid carries the camera uprights on four posts directly above the shell pads. A separate card-and-light cup drops into a 45° tapered opening in the lid. The cup rim sits flush with the lid and its floor extends 3 mm into the electronics shell. A lined pocket fixes the card position, and a separate translucent ring covers LED tape wrapped around the inside wall. Both the card and the light bar sit below the tray face. Register either face of the card against the left and rear pocket edges and lift at the end scallops. [Tray plan and cross-section](drawings/v0.7-capture-pockets.svg)

## Dimensions and measurements

Dimensions are in millimetres. X is positive to the right as seen from the loading edge, Y is positive toward the rear USB-C panel, and Z starts at the underside of the lower shell. X and Y zero mark the capture target centre. The reference sketches informed the split base, bracing, lighting and plate arrangement. The plate uses the existing strap-retained phone concept to support the phone-photo protocol. [Local references](references/)

- **Phone and case.** Provisional body 78 × 162 × 10. The active rear lens is 12 from the left and 15 from the rear in the installed lens-down orientation. The modeled camera cluster is 33 × 31, inset 2 from both edges and 3 proud of the body, with the lens face 2.5 proud. Identify the phone, case and active lens. Measure their envelopes, button positions, lens offsets, bump extents, and seat pad thickness under compression. The phone pocket has 0.6 clearance per side. The 35 × 33 camera window has 1 per side around the assumed cluster.
- **Raw card.** The pocket measures 64.2 × 89.6, with 0.35 clearance per side for the nominal 63.5 × 88.9 card. Its bare seat is 15 below the top tray face and 1 below the surrounding floor. A 0.8 thick smooth liner leaves a 0.2 locating lip. The model assumes a 0.3 thick card. Check liner thickness, edge clearance and lift access on a spare card.
- **Capture geometry.** The nominal lens height is 115 above the well floor. The plate shifts ±6 in Y to align the lens over the target. The modeled field of view is 50° across the short image axis and 64° along the long axis. Photograph a grid at the intended target heights to measure the visible width and height using the selected lens, aspect ratio and crop. Record working distance, focus behavior, usable card pixels, and lens switching during the pilot.
- **S2 Mini.** The model uses the 25.5 × 34.3 envelope from the local photo. The PCB lands 7 above the shell underside and has a provisional 10 mm component/header height above that seat. The WEMOS V1.0.0 drawing specifies two Ø2.0 holes on 20.4 centres. The row is modeled 3.3 from the antenna end, estimated from the drawing. With the USB connector toward the rear, hole centres are X 15.8 and 36.2 at Y 26.15. Measure the row setback on the actual PCB and confirm screw-head clearance to pads and components. [WEMOS mechanical drawing](https://www.wemos.cc/en/latest/_static/files/dim_s2_mini_v1.0.0.pdf)
- **USB-C breakout.** The reference shows a 20 × 6.6 front flange and an 11.7-wide PCB. The detachable panel has a 12.2 × 5.6 cutout and two Ø2.2 breakout fastener holes on an assumed 16 pitch. The modeled rear body is 14 deep and 4.6 high. Measure flange thickness, screw-hole pitch and diameter, the full PCB and soldered-wire envelope, and the clearance between the chosen cable plug and the screw heads. Print just the panel to check the purchased breakout before printing the shell. [Breakout reference image](references/USB-C%20Breakout%20Dimensions.avif)
- **Lighting.** The backing follows a 91.5 × 116.9 rounded rectangle with 12 mm corner radii, about 396 mm around the wall. The model reserves an 8 mm seam at rear centre for the leads. Measure tape width, mounted thickness, minimum bend radius, solder joints, lead bundle and cut interval. The assumed 10 × 3 tape sits 1 above the well floor. The removable diffuser has a 1.2 thick crown and skirt, a 0.25 clearance per side on the ledge, and a 1 mm setback from the tray face. Check slip fit and transmission with the chosen translucent material.
- **Rocker switch.** The front-wall cutout is provisionally 19.2 × 13, centred 24 right of the capture centreline and 12.5 above the base underside. The relieved clip land is 2 thick. The CAD reserves 26 from the outer face for the body, terminals and bent wires. Measure the switch maker’s cutout, corner radii, bezel, clip width and travel, panel thickness range and wired depth before printing the shell. [Switch drawing](drawings/v0.7-front-switch.svg)
- **Installed envelope.** The printed assembly is 180 × 245 × 144.5 at centre, with a maximum depth of 251 at full forward travel. Allow extra room for the USB plug, cable bend and switch bezel.
- **Fabrication allowances.** Pocket clearance per side is 0.35 for the raw card. Main M4 holes are Ø4.5 and the tray M3 holes are Ø3.4. Check your screw heads, inserts, bridge flatness and printed feature sizes. Confirm the lower M4 heads sit flush or recessed with the underside of the tray.

## Printed parts and hardware

The [exports](exports/) include a STEP and STL for each printed design. The assembly STEP contains nine installed printed components, including two identical supports. STEP uses millimetres. Import STL coordinates as millimetres.

- **1 electronics base** · 164 × 176 × 23, with 3 mm walls and floor, four tray bosses, two Ø4.6 PCB screw standoffs, underside nut pockets and two USB-end support pads and a front rocker cutout.
- **1 hollow upper lid** · 164 × 176 × 14. The 1.6 mm face and perimeter skirt close the shell. Two longitudinal ribs stiffen the face. Four Ø14 columns carry the upright loads, and four Ø10 spacers seat the M3 shell screws.
- **1 removable card-and-light cup** · 102.7 × 128.1 × 17 overall. Its 3 mm floor carries the raw-card recess. The 1.6 mm sidewall flares into a 4 mm high tapered rim. The taper supports the cup around the opening without additional fasteners. Route the leads through the Ø4 feed at the rear seam.
- **1 translucent light diffuser** · 95 × 120.4 × 12.6. The continuous skirt faces the card and the crown seats on the cup ledge.
- **1 USB-C panel** · 44 × 18 × 3, secured on the rear wall with two holes 36 apart.
- **2 identical side supports** · 16 × 88 × 84.5 each, with two 16 × 16 posts and a 4 mm braced web.
- **1 top arm** · 171 × 102 × 10, with recessed support screw heads and a camera cutout.
- **1 adjustable phone plate** · 142 × 176 × 13 overall, with an 8 mm deck, a 5 mm retaining rim, four slide slots and a finger relief.
- **12 M4 heat-set inserts** · Four per support and four in the top arm. Use inserts suited to the Ø5.2 × 8 pilots or update the design to the insert maker’s specifications.
- **4 M4 × 16 low-profile screws** to fasten the supports from below the upper tray, **4 low-profile M4 × 14 screws** to fasten the arm to the supports, and **4 M4 × 14 screws with 1 mm washers** to lock the sliding plate. Support screw heads fit Ø8.5 recesses, 3.2 deep in both the lid posts and the arm. Nominal insert engagement is 5.2, 7.2 and 5 respectively.
- **4 M3 × 5.7 brass heat-set inserts** (Ø4.6 outside) for the shell’s Ø4 × 7 blind pilots with a 0.3-deep entry chamfer and **4 M3 × 18 screws** to close the tray. Use **2 M3 × 12 screws and nuts** for the rear panel. The breakout provision assumes **2 M2 × 8 screws and nuts**. Confirm the actual breakout’s hardware. [Tray insert design dimensions](https://cnckitchen.com/s/CNCKitchen_Heat-Set-Insert-Dimensions-and-Design-Guidelines.pdf)
- **4 rubber feet**, **4 non-marking phone seat pads** around 8 × 12 × 1, **2 soft hook-and-loop straps** up to 15 wide and around 2 thick where they enter the slots, and **2 M1.6 × 8 pan-head screws and 2 M1.6 hex nuts** (3.2 across flats, 1.3 thick) for the S2 Mini. Nylon fasteners provide electrical isolation.
- **1 USB-C panel breakout, 1 ESP32-S2 Mini, 1 external 5 V USB battery bank**, and a cable and strain relief suitable for the chosen breakout. Use a grommet or soft sleeve at the lighting-wire feed if used.
- **1 smooth matte black liner** about 63.5 × 88.9, 0.8 installed thickness including adhesive. Leave the finger scallops open.
- **1 flexible 5 V LED strip** with inward-facing emitters and adhesive backing. Select a strip that bends around R12 in the installed orientation and has marked cut points compatible with the perimeter and wire seam.
- **1 snap-in on/off rocker** rated for the DC voltage and combined controller and lighting current. Confirm the purchased switch dimensions before printing.

## Print preparation

Use the [individual STLs](exports/) in their exported orientations. Print one of each plus a second side support. Print the upper lid face-down so the ribs and posts grow upward. Print the cup floor-down and well-up so its flared rim grows at 45°. Print the shell cavity-up, phone plate deck-down, USB panel flat, and supports upright with a brim. The arm STL lies on its broad upper face. The diffuser STL lies crown-down with its skirt growing vertically, so the thin lip needs no support. Use translucent filament for the diffuser and matte black PETG for the other parts. Starting settings are a 0.4 mm nozzle, 0.20 mm layers, four walls, five top and bottom layers, and 20% infill. The largest individual part dimension in plan is 176 mm.

CuraEngine 5.11.0 sliced all eight v0.7 STL designs on a generic 220 × 220 × 250 mm machine with supports disabled. Each layer contained extrusion and all reported motion stayed inside the build volume. The lid produced 70 layers, the cup 85, the diffuser 63, and the lower shell 115. Check the rocker opening’s 19.2 mm bridge against your printer’s bridging capability and remove any sag before fitting the switch. Deburr the card pocket and check the seating lip with the liner installed.

### Tray material and print time

The same CuraEngine profile and exported orientations gave these estimates. The comparison includes both pieces needed to replace the v0.6 tray. The diffuser is common to both revisions and excluded from both totals.

| Tray parts | Sliced filament volume | Estimated print time |
| --- | ---: | ---: |
| v0.6 one-piece tray | 160.6 cm³ | 14 h 00 min |
| v0.7 hollow lid | 53.6 cm³ | 5 h 36 min |
| v0.7 removable cup | 35.1 cm³ | 3 h 38 min |
| **v0.7 combined** | **88.7 cm³** | **9 h 14 min** |

The combined estimate saves 45% of the filament and 34% of the print time for this part of the fixture. For a v0.6 build, print only the lid and cup and switch the four lower upright screws to M4 × 16 and the four lid screws to M3 × 18. All other v0.6 printed parts can be reused.

## Power and assembly

1. Heat-set the four M3 inserts from the open top of the empty shell, square and flush with the bosses. Allow them to cool. Fit the USB-C breakout on the outside face of the removable rear panel so the PCB enters the centre opening. Fasten the panel to the rear shell with the nuts accessible inside. Seat the M1.6 nuts in the underside hex pockets. Hold them in place while lowering the PCB onto the two standoffs and two support pads, native USB connector toward the rear. Install both M1.6 × 8 screws from the component side and snug them gently. Verify that the screw tips stay recessed and that solder joints clear the supports. Leave strain relief between the breakout and PCB, then fit the rubber feet.
2. With the bank disconnected, snap the rocker into the front opening from outside and confirm both clips engage. Route the positive supply from the breakout through the rocker to the board and lighting supply. Keep ground continuous and allow service slack at the terminals. Use a fixed 5 V USB-C sink breakout. Confirm the module presents the required CC pull-downs for a USB-C-to-USB-C power bank. Verify VBUS and ground with a meter before connecting them to the board’s confirmed 5 V input and ground. Disconnect the bank before using the S2 Mini’s own USB connector for programming. Confirm the bank stays on under the intended load. [WEMOS board documentation](https://www.wemos.cc/en/latest/s2/s2_mini.html) · [TI USB-C sink reference](https://www.ti.com/lit/eb/slyy228/slyy228.pdf#page=54)
3. Install the M4 inserts in the supports and arm. Fasten both supports to the tray from underneath. With the cup on the bench, dry-wrap the LED tape around all four rounded inner walls with the emitters facing the card. Locate the ends at the rear-centre feed and trim at a permitted cut mark. Check that the leads and solder joints clear the skirt, then clean the backing wall and bond the tape 1 mm above the well floor. Route the leads through the Ø4 hole. Lower the diffuser skirt-first until the crown rests on the ledge. The ring lifts out for service. Use a driver and power circuit rated for the measured LED load.
4. Feed the cup leads into the shell and leave enough slack to lift the cup for service. Fasten the lid to the shell with four M3 × 18 screws (4 mm thread engagement). Lower the cup straight into the taper, wire feed toward the rear USB panel. Check that the cup rim sits flush and does not rock. The modeled clearance between the cup underside and the provisional S2 component envelope is 3 mm. Keep wires beside the board and measure the actual header and solder height before closing. Fit the arm to the supports and the slotted phone plate to the arm with washers. Secure the thin liner flat in the inner pocket, with adhesive underneath. Fit phone pads on the plate at local X = 0 and 54, Y = −104 and −40 for the provisional phone. Run the straps through the plate, lower the phone lens-down, and close the straps over the screen. Centre the lens using a grid and tighten all four plate screws.
5. Lower the raw card into its seat. Register against the left and rear walls. Handle raw cards by their edges. Rotate the card to its reverse face and return it to the same orientation and position against the same two walls. Keep the phone and lights fixed between shots. Check for clipped edges, blur, glare and shadows, and associate both images with the same physical-card ID. Repeat captures on at least three cards in the issue #5 pilot.

## Edit and regenerate

Open [cad/fixture.py](cad/fixture.py) in a text editor and edit the `Dimensions` defaults. The individual part functions, `parts()` and `assembly()` are the native CadQuery 2.6.1 model. For visual review, open the generated assembly STEP in a STEP-capable viewer. The CAD environment is separate from the GrAIde application dependencies.

From this hardware directory, use Python 3.11 to regenerate the release.

```powershell
python -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r cad/requirements.txt
& ./.venv/Scripts/python.exe cad/generate.py
```

On macOS or Linux, use `.venv/bin/python`. Pass `--output <directory>` to regenerate elsewhere for comparison. When publishing changed geometry, bump `REVISION` in `cad/fixture.py` and update the dimensions and validation record. The A4 drawings cover the [upper tray and supports](drawings/v0.7-tray-and-supports.svg), [electronics base and USB-C panel](drawings/v0.7-shell-and-panel.svg), [top arm and plate](drawings/v0.7-arm-and-plate.svg), [card pockets and perimeter lighting](drawings/v0.7-capture-pockets.svg), [assembled and exploded views](drawings/v0.7-assembly.svg), and [rocker switch mount](drawings/v0.7-front-switch.svg).

## Validation record

**CAD and slicer checks passed with the provisional inputs.** The generator checks card, phone and board clearances, mounting screws, wiring access and LED strip envelopes. It checks unobstructed sightlines from representative points on all four walls to the card centre and all four corners. The whole card clears the pocket lip, LED faces and rim at centred and extreme phone-plate positions. The assumed lens gives a 107.2 × 143.6 field at the 114.9 working distance. Check the phone can focus at this distance. The wider frame can include the well walls.

All nine STEP files round-trip as valid solids with matching counts, bounds and volumes. All eight STL designs pass the closed-edge mesh check. To evaluate illumination, photograph a matte white target in the seat at fixed exposure and compare its centre, corners and edges. Check a glossy card for glare before recording pilot images.

**Physical fit, retention, wiring, power and capture validation are pending.** Measure the actual phone, board, breakout, plug, rocker, fasteners and lights before fabrication. On the prototype, check cup seating after removal, lid deflection with the phone installed, front/back capture, repeat alignment, glare and shadow control, and stable power under the intended load.
