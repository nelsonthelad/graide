"""Generate the three drawing sheets from the installed CadQuery geometry."""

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


def iso(solid, x, y):
    direction = (1, -1, 0.9)
    # OCCT's default isometric axes put positive Z down on the SVG page.
    upright = solid.rotate((0, 0, 0), direction, 180)
    art = cad_lines(upright, direction, width=555, height=550, marginLeft=24, marginTop=30)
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
{label(1044, 743, f"{number} / 03", "kicker", "end")}
</svg>
'''


def base_and_baffles(d, models):
    s, x, y = 1.6, 255, 366
    left, right = x - d.base_width * s / 2, x + d.base_width * s / 2
    rear, front = y - d.base_depth * s / 2, y + d.base_depth * s / 2
    views = label(38, 103, "BASE / TOP", "subhead") + top(models["base"], x, y, s)
    views += hdim(left, right, rear, 143, f"{d.base_width:g}")
    views += vdim(rear, front, left, 38, f"{d.base_depth:g}")
    views += hdim(x - d.pin_pitch * s / 2, x + d.pin_pitch * s / 2,
                  y - d.pin_y * s, 599, f"{d.pin_pitch:g} pin pitch")
    mat_w, mat_h = d.mat_width * s, d.mat_depth * s
    views += (f'<rect x="{x - mat_w / 2}" y="{y - mat_h / 2}" '
              f'width="{mat_w}" height="{mat_h}" class="datum"/>')
    views += line(x - 14, y, x + 14, y, "datum") + line(x, y - 14, x, y + 14, "datum")
    views += label(x + 17, y - 7, "Lens / card centre", "value")
    views += label(x, y + 144, f"Matte insert {d.mat_width:g} × {d.mat_depth:g}", "value", "middle")
    views += label(x, 631, "Front / card loading edge", "", "middle")
    views += notes(38, 662, "BASE", f"{d.base_height:g} thick. Four Ø{d.screw_clearance:g} through, "
                   f"Ø{d.head_clearance:g} × {d.head_recess:g} deep recesses from underside.",
                   f"Two Ø{d.pin_pocket:g} × {d.pin_depth:g} locating pockets, {d.pin_setback:g} from front edge.")

    side = cq.Plane((0, 0, 0), xDir=(0, 1, 0), normal=(1, 0, 0)).toLocalCoords(models["side-baffle"])
    x, y = 665, 563
    left = x + (d.rail_y[0] - d.post_size / 2) * s
    right = x + (d.rail_y[1] + d.post_size / 2) * s
    upper = y - d.upright_height * s
    views += label(498, 103, "SIDE BAFFLE / OUTSIDE", "subhead") + top(side, x, y, s)
    views += vdim(upper, y, right, right + 28, f"{d.upright_height:g}")
    views += hdim(left, right, upper, upper - 25, f"{d.rail_y[1] - d.rail_y[0] + d.post_size:g}")
    views += notes(806, 179, "MOUNTING DATUMS",
                   f"Post centres X ±{d.upright_x:g}",
                   f"Post centres Y {d.rail_y[0]:g} and {d.rail_y[1]:g}",
                   "Y is positive toward rear.",
                   f"Post pitch X {2 * d.upright_x:g}",
                   f"Post pitch Y {d.rail_y[1] - d.rail_y[0]:g}")
    views += notes(806, 354, "SIDE BAFFLE × 2",
                   f"Posts {d.post_size:g} × {d.post_size:g}",
                   f"Web {d.web_thickness:g} thick",
                   f"Four Ø{d.insert_pilot:g} × {d.insert_depth:g} pilot holes",
                   "Two per end, centred on posts.")
    return sheet("01", "Base and side baffles", views)


def bridge_and_guides(d, models):
    bridge = models["camera-bridge"]
    bb = bridge.BoundingBox()
    window_x, window_y = d.bump_xy
    slot_x = d.phone_width / 2 + d.strap_slot_offset
    slot_left, slot_right = d.phone_xy[0] - slot_x, d.phone_xy[0] + slot_x
    s, x, y = 1.6, 251, 211
    views = label(38, 103, "CAMERA BRIDGE / TOP", "subhead") + top(bridge, x, y, s)
    views += hdim(x + bb.xmin * s, x + bb.xmax * s, y - max(d.rail_y) * s - d.rail_depth * s / 2,
                  143, f"{bb.xlen:g}")
    views += vdim(y - bb.ymax * s, y - bb.ymin * s, x + d.phone_xy[0] * s, 34, f"{bb.ylen:g}")
    views += line(x - 10, y, x + 10, y, "datum") + line(x, y - 10, x, y + 10, "datum")
    views += notes(38, 529, "BRIDGE",
                   f"{d.deck_height:g} deck with {d.rim_height:g} high retention rim and front finger relief.",
                   f"Phone pocket {d.phone_width + 2 * d.phone_gap:g} × {d.phone_length + 2 * d.phone_gap:g}; "
                   f"{d.phone_gap:g} clearance per side.",
                   f"Camera window {d.bump_width + 2 * d.bump_gap:g} × {d.bump_length + 2 * d.bump_gap:g}.",
                   f"Window centre X {window_x:g}, Y {window_y:g} from lens datum.",
                   f"Four {d.strap_slot_width:g} × {d.strap_slot_length:g} slots on X {slot_left:g} and {slot_right:g}.",
                   f"Slot rows Y {d.strap_y[0]:g} and {d.strap_y[1]:g} from lens datum.",
                   f"Four Ø{d.screw_clearance:g} mounting holes on base post pattern.")

    s, y = 1.45, 274
    for name, x, width, depth, gap in (
        ("raw", 613, d.raw_width, d.raw_length, d.raw_gap),
        ("slab", 910, d.slab_width, d.slab_length, d.slab_gap),
    ):
        half_x, half_y = width / 2 + gap, depth / 2 + gap
        bottom = y - d.pin_y * s
        views += label(x, 103, f"{name.upper()} GUIDE / TOP", "subhead", "middle")
        views += top(models[f"{name}-guide"], x, y, s)
        views += hdim(x - half_x * s, x + half_x * s, y, y, f"{2 * half_x:g}")
        right = x + (half_x + d.guide_wall) * s
        views += vdim(y - half_y * s, y + half_y * s, x + half_x * s, right + 19, f"{2 * half_y:g}")
        views += hdim(x - d.pin_pitch * s / 2, x + d.pin_pitch * s / 2, bottom, bottom + 29,
                      f"{d.pin_pitch:g}")
    views += notes(547, 529, "REMOVABLE GUIDES",
                   f"{d.guide_height:g} thick, two Ø{d.guide_hole:g} holes per guide.",
                   f"Edge clearance per side is {d.raw_gap:g} raw and {d.slab_gap:g} slab.",
                   "Thumb reliefs at both ends. Lift guide before exposure.")
    return sheet("02", "Camera bridge and alignment guides", views)


def assembly_views(d, models):
    locations = placements(d)
    assembled = cq.Compound.makeCompound(
        [models[part].translate(offset) for part, offset in locations.values()])
    exploded = cq.Compound.makeCompound([
        models[part].translate((x, y, z + lift))
        for (part, (x, y, z)), lift in zip(locations.values(), (0, 28, 28, 65), strict=True)
    ])
    views = label(38, 110, "ASSEMBLED / FROM FRONT RIGHT", "subhead")
    views += label(564, 110, "EXPLODED / INSTALL FROM BASE UP", "subhead")
    views += iso(assembled, 16, 131) + iso(exploded, 543, 131)
    a = assembled.BoundingBox()
    views += notes(38, 609, "CAPTURE POSITION",
                   f"Base footprint {d.base_width:g} × {d.base_depth:g}; "
                   f"printed assembly envelope {a.xlen:g} × {a.ylen:g} × {a.zlen:g}.",
                   f"Lens axis through base centre, {d.lens_to_mat:g} above mat.",
                   "Open ends admit diffuse lights and allow card access.")
    views += notes(564, 609, "INSTALLATION ORDER",
                   "Bottom: base. Middle: two identical side baffles.",
                   "Top: camera bridge with seat pads and two straps.",
                   "Mat, fasteners, pins and removable guides omitted here.")
    return sheet("03", "Camera enclosure assembly", views)


def write_drawings(output, d, models):
    for name, draw in (
        ("base-and-baffles", base_and_baffles),
        ("bridge-and-guides", bridge_and_guides),
        ("assembly", assembly_views),
    ):
        (output / f"{REVISION}-{name}.svg").write_text(draw(d, models), encoding="utf-8", newline="\n")
