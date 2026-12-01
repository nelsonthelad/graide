"""Generate dimensioned drawings from the installed CadQuery geometry."""

from html import escape
from re import sub

import cadquery as cq
from cadquery.occ_impl.exporters.svg import getSVG
from fixture import REVISION, placements


def label(x, y, value, style="", anchor="start"):
    return f'<text x="{x}" y="{y}" class="{style}" text-anchor="{anchor}">{escape(str(value))}</text>'


def line(x1, y1, x2, y2, style):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" class="{style}"/>'


def hdim(x1, x2, y_feature, y, value):
    return (line(x1, y_feature, x1, y, "extension") + line(x2, y_feature, x2, y, "extension")
            + line(x1, y, x2, y, "dimension") + label((x1 + x2) / 2, y - 6, value, "value", "middle"))


def vdim(y1, y2, x_feature, x, value):
    return (line(x_feature, y1, x, y1, "extension") + line(x_feature, y2, x, y2, "extension")
            + line(x, y1, x, y2, "dimension") + label(x + 7, (y1 + y2) / 2 + 4, value, "value"))


def notes(x, y, heading, *rows):
    return label(x, y, heading, "subhead") + "".join(
        label(x, y + 27 + 21 * index, row) for index, row in enumerate(rows))


def cad_lines(solid, projection, **options):
    svg = getSVG(solid, {"projectionDir": projection, "showAxes": False, "showHidden": False,
                         "strokeColor": (28, 45, 54), **options})
    return svg[svg.index("<g "):svg.rindex("</svg>")]


def top(solid, x, y, scale):
    art = cad_lines(solid, (0, 0, 1), strokeWidth=0.8 / scale)
    return sub(r'transform="[^"]+"', f'transform="translate({x},{y}) scale({scale},-{scale})"', art, count=1)


def iso(solid, x, y, direction=(1, -1, 0.9)):
    # Choose the image horizontal explicitly so world Z projects upward in both views.
    camera = cq.Plane((0, 0, 0), xDir=(-direction[1], direction[0], 0), normal=direction)
    art = cad_lines(camera.toLocalCoords(solid), (0, 0, 1), width=555, height=550,
                    marginLeft=24, marginTop=30)
    return f'<g transform="translate({x},{y})">{art}</g>'


def sheet(number, title, views):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="297mm" height="210mm" viewBox="0 0 1080 764">
<title>GrAIde camera holder {REVISION} | {escape(title)}</title>
<style>
  text {{ font: 14px Arial, sans-serif; fill: #243642; }}
  .kicker, .subhead {{ font-size: 13px; font-weight: 700; letter-spacing: 1px; fill: #225c61; }}
  .title {{ font-size: 28px; font-weight: 700; fill: #172932; }}
  .value {{ font-size: 13px; font-weight: 700; paint-order: stroke; stroke: white; stroke-width: 4px; }}
  .rule {{ stroke: #a9b9bd; }}
  .extension, .dimension {{ stroke: #43767b; stroke-width: 0.9px; }}
  .dimension {{ marker-start: url(#arrow); marker-end: url(#arrow); }}
  .datum {{ fill: none; stroke: #43767b; opacity: 0.8; stroke-width: 0.9px; stroke-dasharray: 6 3; }}
</style>
<defs><marker id="arrow" viewBox="0 0 8 6" refX="8" refY="3" markerWidth="7" markerHeight="6"
          orient="auto-start-reverse"><path d="M0,0 L8,3 L0,6 Z" fill="#43767b"/></marker></defs>
<rect width="1080" height="764" fill="white"/>
{label(36, 31, "GRAIDE / HARDWARE", "kicker")}
{label(36, 64, title, "title")}
{label(1044, 60, f"{REVISION}  /  PROVISIONAL", "kicker", "end")}
{line(36, 78, 1044, 78, "rule")}
{views}
{line(36, 718, 1044, 718, "rule")}
{label(36, 743, "Millimetres  /  Do not scale drawing  /  Physical fit and capture pending")}
{label(1044, 743, f"{number} / 06", "kicker", "end")}
</svg>
'''


def tray_and_supports(d, models):
    s, x, y = 1.6, 255, 366
    left, right = x - d.base_width * s / 2, x + d.base_width * s / 2
    rear, front = y - d.base_depth * s / 2, y + d.base_depth * s / 2
    underside = models["upper-tray"].rotate((0, 0, 0), (0, 1, 0), 180)
    views = label(38, 103, "HOLLOW LID / UNDERSIDE", "subhead") + top(underside, x, y, s)
    views += hdim(left, right, rear, 143, f"{d.base_width:g}")
    views += vdim(rear, front, left, 38, f"{d.base_depth:g}")
    views += label(x, 631, "Front / card loading edge", "", "middle")
    views += notes(38, 634, "LID AND LOAD POSTS",
                   f"Height {d.tray_thickness:g}, skin {d.lid_skin:g}, ribs {d.rib_depth:g} deep from top.",
                   f"Four Ø{d.screw_clearance:g} through, Ø{d.head_clearance:g} × {d.tray_head_recess:g} underside recess.",
                   "Posts land on shell pads. The centre taper carries the cup.")

    side = cq.Plane((0, 0, 0), xDir=(0, 1, 0), normal=(1, 0, 0)).toLocalCoords(models["side-support"])
    x, y = 665, 563
    left = x + (d.rail_y[0] - d.post_size / 2) * s
    right = x + (d.rail_y[1] + d.post_size / 2) * s
    upper = y - d.upright_height * s
    views += label(498, 103, "SIDE SUPPORT / OUTSIDE", "subhead") + top(side, x, y, s)
    views += vdim(upper, y, right, right + 28, f"{d.upright_height:g}")
    views += hdim(left, right, upper, upper - 25, f"{d.rail_y[1] - d.rail_y[0] + d.post_size:g}")
    views += notes(806, 179, "MOUNTING DATUMS",
                   f"Post centres X ±{d.upright_x:g}",
                   f"Post centres Y {d.rail_y[0]:g} and {d.rail_y[1]:g}",
                   "Y is positive toward rear.",
                   f"Post pitch X {2 * d.upright_x:g}",
                   f"Post pitch Y {d.rail_y[1] - d.rail_y[0]:g}",
                   f"Tray screw centres X ±{d.tray_mount_x:g}, Y ±{d.tray_mount_y:g}")
    views += notes(806, 372, "SIDE SUPPORT × 2",
                   f"Posts {d.post_size:g} × {d.post_size:g}",
                   f"Web {d.web_thickness:g} thick",
                   f"Four Ø{d.insert_pilot:g} × {d.insert_depth:g} pilot holes",
                   "Two per end, centred on posts.")
    return sheet("01", "Upper tray and side supports", views)


def shell_and_panel(d, models):
    s, x, y = 1.6, 255, 371
    left, right = x - d.base_width * s / 2, x + d.base_width * s / 2
    rear, front = y - d.base_depth * s / 2, y + d.base_depth * s / 2
    views = label(38, 103, "ELECTRONICS BASE / TOP", "subhead") + top(models["electronics-base"], x, y, s)
    views += hdim(left, right, rear, 143, f"{d.base_width:g}")
    views += vdim(rear, front, left, 38, f"{d.base_depth:g}")
    sx, sy = d.s2_xy
    tx, ty = x + sx * s, y - sy * s
    w, h = d.s2_width * s, d.s2_length * s
    views += f'<rect x="{tx - w / 2}" y="{ty - h / 2}" width="{w}" height="{h}" class="datum"/>'
    views += line(tx, ty + h / 2, tx, ty + h / 2 + 15, "extension")
    views += label(tx, ty + h / 2 + 32, "S2 Mini outline", "value", "middle")
    views += notes(38, 550, "LOWER SHELL", f"{d.shell_height:g} high with {d.shell_wall:g} walls and "
                   f"{d.shell_floor:g} floor. Upper tray closes the shell.",
                   f"PCB outline {d.s2_width:g} × {d.s2_length:g} at X {sx:g}, Y {sy:g}.",
                   f"4 × M3 inserts, Ø{d.tray_insert_pilot:g} × {d.tray_insert_depth:g} blind, Ø{d.tray_insert_od:g} entry.",
                   f"2 × Ø{d.s2_bore:g} through standoffs on {d.s2_mount_pitch:g} centres.",
                   f"Hole row {d.s2_mount_setback:g} from antenna end. USB faces rear.",
                   f"Underside hex pockets {d.s2_nut_flats:g} across flats × {d.s2_nut_depth:g} deep.")

    s, x, y = 8.5, 798, 296
    w, h = d.panel_width * s / 2, d.panel_height * s / 2
    views += label(572, 103, "REMOVABLE USB-C PANEL / REAR", "subhead")
    views += top(models["usb-c-panel"], x, y, s)
    views += hdim(x - w, x + w, y - h, 172, f"{d.panel_width:g}")
    views += vdim(y - h, y + h, x + w, x + w + 29, f"{d.panel_height:g}")
    a = d.breakout_hole_pitch * s / 2
    b = d.panel_pitch * s / 2
    views += hdim(x - a, x + a, y, 405, f"{d.breakout_hole_pitch:g} breakout pitch")
    views += hdim(x - b, x + b, y, 447, f"{d.panel_pitch:g} panel pitch")
    views += notes(572, 500, "CONNECTOR OPENING",
                   f"{d.breakout_window_width:g} × {d.breakout_window_height:g} through, centred.",
                   f"Inner pair Ø{d.breakout_screw_clearance:g} for the breakout.",
                   f"Outer pair Ø{d.tray_screw_clearance:g} for fastening to shell.",
                   f"Panel {d.panel_thickness:g} thick. Shell service notch {d.panel_cut_width:g} wide.",
                   "Measure the connector body and inner pitch before printing.")
    return sheet("02", "Electronics base and USB-C panel", views)


def arm_and_plate(d, models):
    plate = models["camera-plate"]
    bb = plate.BoundingBox()
    window_x, window_y = d.bump_xy
    slot_x = d.phone_width / 2 + d.strap_slot_offset
    slot_left, slot_right = d.phone_xy[0] - slot_x, d.phone_xy[0] + slot_x
    s, x, y = 1.6, 234, 207
    views = label(38, 103, "ADJUSTABLE PHONE PLATE / TOP", "subhead") + top(plate, x, y, s)
    views += hdim(x + bb.xmin * s, x + bb.xmax * s, y - bb.ymax * s,
                  143, f"{bb.xlen:g}")
    views += vdim(y - bb.ymax * s, y - bb.ymin * s, x + d.phone_xy[0] * s, 34, f"{bb.ylen:g}")
    views += line(x - 10, y, x + 10, y, "datum") + line(x, y - 10, x, y + 10, "datum")
    views += notes(38, 511, "PHONE PLATE",
                   f"{d.deck_height:g} deck with {d.rim_height:g} high retention rim and front finger relief.",
                   f"Phone pocket {d.phone_width + 2 * d.phone_gap:g} × {d.phone_length + 2 * d.phone_gap:g}; "
                   f"{d.phone_gap:g} clearance per side.",
                   f"Camera window {d.bump_width + 2 * d.bump_gap:g} × {d.bump_length + 2 * d.bump_gap:g}.",
                   f"Window centre X {window_x:g}, Y {window_y:g} from lens datum.",
                   f"Four {d.strap_slot_width:g} × {d.strap_slot_length:g} slots on X {slot_left:g} and {slot_right:g}.",
                   f"Slot rows Y {d.strap_y[0]:g} and {d.strap_y[1]:g} from lens datum.",
                   f"Four {d.screw_clearance:g} × {d.screw_clearance + 2 * d.slide_travel:g} slide slots.")

    arm = models["top-arm"].rotate((0, 0, 0), (0, 1, 0), 180)
    bb = arm.BoundingBox()
    s, x, y = 1.75, 787, 258
    views += label(553, 103, "TOP ARM / UNDERSIDE", "subhead") + top(arm, x, y, s)
    views += hdim(x + bb.xmin * s, x + bb.xmax * s, y - bb.ymax * s, 178, f"{bb.xlen:g}")
    views += vdim(y - bb.ymax * s, y - bb.ymin * s, x + bb.xmax * s, 1010, f"{bb.ylen:g}")
    views += notes(553, 511, "TOP ARM",
                   f"{d.arm_height:g} thick, mount the low-profile screw heads flush.",
                   f"Four through holes Ø{d.screw_clearance:g} with Ø8.5 × 3.2 head recesses on top.",
                   f"Four insert pilots Ø{d.insert_pilot:g} × {d.insert_depth:g} deep, drill side from top.",
                   f"Pilot centres X {d.plate_mount_x[0]:g}, {d.plate_mount_x[1]:g} and Y {d.rail_y[0]:g}, {d.rail_y[1]:g}.",
                   f"Phone plate adjusts ±{d.slide_travel:g} in Y before locking screws.")
    return sheet("03", "Top arm and adjustable phone plate", views)


def capture_pockets(d, models):
    width, length = d.well_size
    # Use the bottom of the removable cup as the local section datum.
    lid = models["upper-tray"].translate((0, 0, d.shell_height - d.cup_bottom_z))
    ring = models["light-diffuser"].translate((0, 0, d.cup_floor + d.skirt_floor_gap))
    lit_tray = cq.Compound.makeCompound([lid, models["card-cup"], ring])
    views = label(38, 118, "TRAY WITH DIFFUSER / TOP", "subhead") + top(lit_tray, 240, 348, 2.1)
    views += notes(507, 135, "RAW-CARD SEAT",
                   f"Nominal card {d.raw_width:g} × {d.raw_length:g}. Allow {d.raw_gap:g} per side.",
                   f"Pocket {d.raw_width+2*d.raw_gap:g} × {d.raw_length+2*d.raw_gap:g}.",
                   f"Bare seat {d.well_height+d.raw_recess:g} below tray face.",
                   f"Liner {d.liner_height:g} thick. Register card against left and rear edges.")
    views += notes(507, 290, "WRAPAROUND LIGHT",
                   f"Backing path {width:g} × {length:g} with R{d.bend_radius:g} corners.",
                   f"Mount tape vertically, lower edge {d.strip_bottom:g} above the well floor.",
                   "Leave a seam at rear centre. Pass leads through the Ø4 hole.",
                   f"Separate translucent ring rests {d.diffuser_setback:g} below tray face.",
                   f"Crown and inward-facing skirt are {d.diffuser_skin:g} thick.",
                   f"Allow {d.diffuser_fit:g} per side at the crown.")
    # Thin section through the card centre shows the wall, shelf and diffuser skirt.
    section = lit_tray.intersect(cq.Workplane("XY").box(width+28, 0.2, 60).val())
    front = cq.Plane((0,0,0), xDir=(1,0,0), normal=(0,-1,0)).toLocalCoords(section)
    x, y, scale = 245, 673, 3.5
    views += label(38, 575, "SECTION THROUGH CARD CENTRE", "subhead") + top(front, x, y, scale)
    for side in (-1, 1):
        edge = side*(width-d.strip_thickness)/2 - d.strip_thickness/2
        views += (f'<rect x="{x+edge*scale}" y="{y-(d.cup_floor+d.strip_bottom+d.strip_width)*scale}" '
                  f'width="{d.strip_thickness*scale}" height="{d.strip_width*scale}" fill="#438383"/>')
    views += notes(507, 569, "SECTION",
                   f"A {d.lid_skin:g} lid skin surrounds the cup on a 45° gravity seat.",
                   f"Teal: {d.strip_width:g} × {d.strip_thickness:g} LED tape. Cup floor {d.cup_floor:g} before recess.",
                   "The skirt between tape and card transmits light inward.")
    return sheet("04", "Recessed card well and inward-facing LEDs", views)


def assembly_views(d, models):
    locations = placements(d)
    assembled = cq.Compound.makeCompound(
        [models[part].moved(location) for part, location in locations.values()])
    lift = (0, 0, 20, 46, 70, 87, 87, 115, 148)
    rear_offset = 36
    exploded = cq.Compound.makeCompound([
        models[part].moved(location).translate((0, rear_offset if name == "usb-c-panel" else 0, z))
        for (name, (part, location)), z in zip(locations.items(), lift, strict=True)
    ])
    views = label(38, 110, "ASSEMBLED / FROM FRONT RIGHT", "subhead")
    views += label(564, 110, "EXPLODED / FROM REAR RIGHT", "subhead")
    views += iso(assembled, 16, 131, (1.06, -1.21, 1.17))
    views += iso(exploded, 543, 131, (1.06, 1.21, 1.17))
    a = assembled.BoundingBox()
    views += notes(38, 609, "CAPTURE POSITION",
                   f"Base footprint {d.base_width:g} × {d.base_depth:g}, "
                   f"printed assembly envelope {a.xlen:g} × {a.ylen:g} × {a.zlen:g}.",
                   f"Lens axis through base centre, {d.lens_to_tray:g} above well floor.",
                   "The battery bank plugs into the rear USB-C panel.")
    views += notes(564, 609, "INSTALLATION ORDER",
                   "Fasten both supports to the tray before closing the shell.",
                   "Mount the top arm, then the phone plate and straps.",
                   "Seat the wired cup in the lid taper. Drop the diffuser into its ledge.")
    return sheet("05", "Camera enclosure assembly", views)


def rocker_mount(d, models):
    plane = cq.Plane((0, 0, 0), xDir=(1, 0, 0), normal=(0, -1, 0))
    elevation = plane.toLocalCoords(models["electronics-base"])
    scale, x, y = 4.3, 525, 355
    cx, cy = x + d.rocker_x * scale, y - d.rocker_z * scale
    w, h = d.rocker_width * scale / 2, d.rocker_height * scale / 2
    views = label(38, 119, "LOWER SHELL / FROM CARD LOADING EDGE", "subhead")
    views += top(elevation, x, y, scale)
    views += line(x, y+10, x, y-140, "datum")
    views += hdim(cx-w, cx+w, cy-h, 197, f"{d.rocker_width:g}")
    views += vdim(cy-h, cy+h, cx+w, cx+w+32, f"{d.rocker_height:g}")
    views += hdim(x, cx, cy, 415, f"{d.rocker_x:g} from centre")
    views += vdim(cy, y, cx+w, cx+w+112, f"{d.rocker_z:g}")
    views += notes(38, 500, "SNAP-IN CUTOUT",
                   f"Opening {d.rocker_width:g} × {d.rocker_height:g} through the front wall.",
                   f"Clip land {d.rocker_panel:g} thick. Insert the rocker from outside.",
                   f"Reserve {d.rocker_depth:g} behind the outer face for terminals and wires.")
    views += notes(550, 500, "MEASURE THE PURCHASED SWITCH",
                   "Confirm cutout, corner radius, bezel and panel thickness range.",
                   "Check clip travel, terminal depth and wire bend with the tray fitted.",
                   "Update the rocker dimensions before printing the shell.")
    return sheet("06", "Front rocker-switch mount", views)


def write_drawings(output, d, models):
    for name, draw in (
        ("tray-and-supports", tray_and_supports),
        ("shell-and-panel", shell_and_panel),
        ("arm-and-plate", arm_and_plate),
        ("capture-pockets", capture_pockets),
        ("assembly", assembly_views),
        ("front-switch", rocker_mount),
    ):
        (output / f"{REVISION}-{name}.svg").write_text(draw(d, models), encoding="utf-8", newline="\n")
