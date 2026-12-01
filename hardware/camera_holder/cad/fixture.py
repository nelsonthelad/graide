"""Editable CadQuery model of the GrAIde camera holder. Dimensions in mm."""

from dataclasses import dataclass
from itertools import combinations
from math import radians, tan

import cadquery as cq

REVISION = "v0.7"


@dataclass(frozen=True)
class Dimensions:
    # Equipment envelopes and optics. Measure the actual gear before fabrication.
    phone_width: float = 78
    phone_length: float = 162
    phone_thickness: float = 10
    lens_from_left: float = 12
    lens_from_rear: float = 15
    lens_proud: float = 2.5
    bump_proud: float = 3
    bump_width: float = 33
    bump_length: float = 31
    bump_from_left: float = 2
    bump_from_rear: float = 2
    raw_width: float = 63.5
    raw_length: float = 88.9
    raw_thickness: float = 0.3
    fov_x: float = 50
    fov_y: float = 64
    lens_to_tray: float = 115
    framing_margin: float = 5

    # S2 Mini and panel breakout reference sizes. Depths and hole pitch are provisional.
    s2_width: float = 25.5
    s2_length: float = 34.3
    s2_height: float = 10
    breakout_width: float = 11.7
    breakout_face_width: float = 20
    breakout_face_height: float = 6.6
    breakout_face_thickness: float = 1.5
    breakout_body_height: float = 4.6
    breakout_depth: float = 14
    breakout_hole_pitch: float = 16
    breakout_screw_diameter: float = 2
    breakout_head_diameter: float = 3.8
    breakout_head_height: float = 1.6
    usb_plug_width: float = 16
    usb_plug_height: float = 9
    usb_plug_setback: float = 2.5

    # Printed geometry and purchased hardware allowances.
    base_width: float = 164
    base_depth: float = 176
    tray_thickness: float = 14  # overall height of the hollow lid
    lid_skin: float = 1.6
    rib_depth: float = 5
    cup_floor: float = 3
    cup_wall: float = 1.6
    seat_flare: float = 4  # 45-degree gravity seat
    corner_radius: float = 4
    shell_height: float = 23
    shell_wall: float = 3
    shell_floor: float = 3
    tray_mount_x: float = 54
    tray_mount_y: float = 79
    tray_screw_clearance: float = 3.4
    tray_insert_pilot: float = 4.0
    tray_insert_depth: float = 7
    tray_insert_length: float = 5.7
    tray_insert_od: float = 4.6
    tray_screw_length: float = 18
    panel_width: float = 44
    panel_height: float = 18
    panel_thickness: float = 3
    panel_pitch: float = 36
    panel_cut_width: float = 28
    breakout_window_width: float = 12.2
    breakout_window_height: float = 5.6
    breakout_screw_clearance: float = 2.2
    s2_xy: tuple[float, float] = (26, 40)
    s2_seat: float = 4
    s2_mount_pitch: float = 20.4
    s2_mount_setback: float = 3.3  # inferred from WEMOS drawing, antenna end
    s2_pcb_hole: float = 2
    s2_pcb_thickness: float = 1.6
    s2_bore: float = 2
    s2_nut_flats: float = 3.5  # pocket for M1.6 hex nut
    s2_nut_depth: float = 2.6
    s2_screw_length: float = 8
    well_margin: float = 14
    bend_radius: float = 12  # tape backing radius at the four corners
    skirt_floor_gap: float = 0.4
    diffuser_skin: float = 1.2
    diffuser_setback: float = 1
    diffuser_lip: float = 2
    diffuser_fit: float = 0.25
    skirt_offset: float = 4.8
    rocker_width: float = 19.2
    rocker_height: float = 13
    rocker_x: float = 24
    rocker_z: float = 12.5
    rocker_panel: float = 2
    rocker_depth: float = 26  # body, terminals and wire bend
    well_height: float = 14
    raw_recess: float = 1
    liner_height: float = 0.8
    strip_width: float = 10  # mounted vertically
    strip_thickness: float = 3  # includes adhesive and emitter
    strip_bottom: float = 1
    upright_x: float = 68
    rail_y: tuple[float, float] = (-68, 4)
    post_size: float = 16
    web_thickness: float = 4
    rail_depth: float = 30
    arm_height: float = 10
    slide_travel: float = 6  # either direction along Y
    plate_screw_length: float = 14
    plate_washer_height: float = 1
    deck_height: float = 8
    deck_side_margin: float = 14
    deck_end_margin: float = 7
    pad_height: float = 1
    pad_width: float = 8
    pad_length: float = 12
    rim_height: float = 5
    rim_width: float = 3
    phone_gap: float = 0.6  # per side
    bump_gap: float = 1  # per side
    strap_width: float = 15
    strap_thickness: float = 2
    strap_slot_width: float = 3.5
    strap_slot_length: float = 17
    strap_slot_offset: float = 8
    screw_diameter: float = 4
    screw_clearance: float = 4.5
    head_clearance: float = 8.5
    head_recess: float = 3.2
    insert_pilot: float = 5.2
    insert_depth: float = 8
    base_screw_length: float = 16
    tray_head_recess: float = 3.2
    arm_screw_length: float = 14
    raw_gap: float = 0.35

    @property
    def well_floor_z(self):
        return self.face_z - self.well_height

    @property
    def face_z(self):
        return self.shell_height + self.tray_thickness

    @property
    def cup_bottom_z(self):
        return self.well_floor_z - self.cup_floor

    @property
    def well_size(self):
        return self.raw_width + 2 * self.well_margin, self.raw_length + 2 * self.well_margin

    @property
    def lens_z(self):
        return self.well_floor_z + self.lens_to_tray

    @property
    def plate_z(self):
        return self.lens_z + self.lens_proud - self.pad_height - self.deck_height

    @property
    def arm_z(self):
        return self.plate_z - self.arm_height

    @property
    def upright_height(self):
        return self.arm_z - self.face_z

    @property
    def rail_mid(self):
        return sum(self.rail_y) / 2

    @property
    def pcb_mounts(self):
        x, y = self.s2_xy
        row = y - self.s2_length / 2 + self.s2_mount_setback
        return [(x + sign*self.s2_mount_pitch/2, row) for sign in (-1, 1)]

    @property
    def tray_mounts(self):
        return [(x, y) for x in (-self.tray_mount_x, self.tray_mount_x)
                for y in (-self.tray_mount_y, self.tray_mount_y)]

    @property
    def panel_z(self):
        return self.shell_height - self.panel_height / 2

    @property
    def phone_xy(self):
        return (self.phone_width / 2 - self.lens_from_left,
                self.lens_from_rear - self.phone_length / 2)

    @property
    def bump_xy(self):
        return (self.bump_width / 2 + self.bump_from_left - self.lens_from_left,
                self.lens_from_rear - self.bump_from_rear - self.bump_length / 2)

    @property
    def plate_mount_x(self):
        outer = self.phone_width / 2 + self.deck_side_margin + 7
        return (self.phone_xy[0] - outer, self.phone_xy[0] + outer)

    @property
    def wire_feed(self):
        _, length = self.well_size
        return 0, length / 2 - 2.6

    @property
    def strap_y(self):
        return (self.lens_from_rear - 45, self.lens_from_rear - self.phone_length + 29)


def box(width, depth, height, x=0, y=0, z=0):
    return (cq.Workplane("XY").box(width, depth, height, centered=(True, True, False))
            .val().translate((x, y, z)))


def cylinder(diameter, height, x, y, z):
    return cq.Solid.makeCylinder(diameter / 2, height, (x, y, z))


def rounded_box(width, depth, height, radius):
    return cq.Workplane("XY").newObject([box(width, depth, height)]).edges("|Z").fillet(radius).val()


def well_profile(d, inset, height):
    width, length = d.well_size
    return rounded_box(width-2*inset, length-2*inset, height, d.bend_radius-inset)


def light_diffuser(d):
    # Local origin is the lower edge of the translucent skirt.
    height = d.well_height - d.diffuser_setback - d.skirt_floor_gap
    inside = d.skirt_offset + d.diffuser_skin
    skirt = well_profile(d, d.skirt_offset, height).cut(well_profile(d, inside, height))
    crown = well_profile(d, -d.diffuser_lip+d.diffuser_fit, d.diffuser_skin).cut(
        well_profile(d, inside, d.diffuser_skin))
    return skirt.fuse(crown.translate((0, 0, height-d.diffuser_skin))).clean()


def cup_seat(d):
    """Outside of the flared rim, with its broad end at local Z = seat_flare."""
    def profile(offset):
        return cq.Workplane(obj=well_profile(d, -offset, 1)).faces("<Z").wires().val()

    lower = profile(d.cup_wall)
    upper = profile(d.cup_wall + d.seat_flare).translate((0, 0, d.seat_flare))
    return cq.Solid.makeLoft([lower, upper], ruled=True)


def upper_tray(d):
    # Invert for printing: the face lies flat and each skirt, post and rib grows from it.
    h, skin = d.tray_thickness, d.lid_skin
    result = rounded_box(d.base_width, d.base_depth, h, d.corner_radius)
    void = rounded_box(d.base_width - 2*skin, d.base_depth - 2*skin, h-skin, d.corner_radius-skin)
    result = result.cut(void)
    # Matching taper stiffens the opening and lets the cup lift out for LED service.
    collar = well_profile(d, -(d.cup_wall+d.seat_flare+skin), d.seat_flare)
    result = result.fuse(collar.translate((0, 0, h-d.seat_flare)))
    bottom_opening = well_profile(d, -d.cup_wall, h-d.seat_flare)
    result = result.cut(bottom_opening, cup_seat(d).translate((0, 0, h-d.seat_flare)))
    for x in (-d.upright_x, d.upright_x):
        result = result.fuse(box(skin, d.base_depth, d.rib_depth, x=x, z=h-d.rib_depth))
        for y in d.rail_y:
            # Short compression columns land directly on the existing shell pads.
            result = result.fuse(cylinder(14, h, x, y, 0))
            result = result.cut(cylinder(d.screw_clearance, h, x, y, 0),
                                cylinder(d.head_clearance, d.tray_head_recess, x, y, 0))
    for x, y in d.tray_mounts:
        result = result.fuse(cylinder(10, h, x, y, 0))
        result = result.cut(cylinder(d.tray_screw_clearance, h, x, y, 0))
    return result.clean()


def card_cup(d):
    height = d.cup_floor + d.well_height
    flare_z = height - d.seat_flare
    result = well_profile(d, -d.cup_wall, flare_z).fuse(cup_seat(d).translate((0, 0, flare_z)))
    result = result.cut(well_profile(d, 0, d.well_height).translate((0, 0, d.cup_floor)))
    shoulder = d.diffuser_setback + d.diffuser_skin
    result = result.cut(well_profile(d, -d.diffuser_lip, shoulder).translate((0, 0, height-shoulder)))
    pocket = rounded_box(d.raw_width + 2*d.raw_gap, d.raw_length + 2*d.raw_gap, d.raw_recess, 1)
    result = result.cut(pocket.translate((0, 0, d.cup_floor - d.raw_recess)))
    for side in (-1, 1):
        depth = d.raw_recess + 1.2
        result = result.cut(cylinder(16, depth, 0, side*(d.raw_length/2 + d.raw_gap), d.cup_floor-depth))
    return result.cut(cylinder(4, d.cup_floor, *d.wire_feed, 0)).clean()


def rear_shape(shape, d, length):
    """Set a panel-frame feature against the outside face of the rear wall."""
    return shape.rotate((0, 0, 0), (1, 0, 0), 90).translate((0, d.base_depth / 2 + length, d.panel_z))


def electronics_base(d):
    wall, floor = d.shell_wall, d.shell_floor
    result = rounded_box(d.base_width, d.base_depth, d.shell_height, d.corner_radius)
    cavity = rounded_box(d.base_width - 2 * wall, d.base_depth - 2 * wall,
                         d.shell_height - floor, max(0.5, d.corner_radius - wall))
    result = result.cut(cavity.translate((0, 0, floor)))
    for x, y in d.tray_mounts:
        result = result.fuse(cylinder(16, d.shell_height - floor, x, y, floor))
        result = result.cut(cylinder(d.tray_insert_pilot, d.tray_insert_depth, x, y,
                                     d.shell_height - d.tray_insert_depth))
        # A short 45-degree entry helps start the knurled insert square to the boss.
        bevel = (d.tray_insert_od - d.tray_insert_pilot) / 2
        result = result.cut(cq.Solid.makeCone(d.tray_insert_pilot/2, d.tray_insert_od/2, bevel,
                                              (x, y, d.shell_height-bevel)))
    for x in (-d.upright_x, d.upright_x):
        for y in d.rail_y:
            result = result.fuse(box(18, 14, d.shell_height - floor, x, y, floor))
            result = result.cut(cylinder(d.head_clearance + 0.5, 1.5, x, y, d.shell_height - 1.5))

    result = result.cut(rear_shape(box(d.panel_cut_width, d.panel_height, wall + 1), d, 0))
    for x in (-d.panel_pitch / 2, d.panel_pitch / 2):
        result = result.cut(rear_shape(cylinder(d.tray_screw_clearance, wall, x, 0, 0), d, 0))

    # Snap-in rocker at the front. Relieve the rear of the wall for its spring clips.
    front = -d.base_depth / 2
    result = result.cut(box(d.rocker_width, wall+2, d.rocker_height, d.rocker_x,
                            front+wall/2, d.rocker_z-d.rocker_height/2))
    relief = wall - d.rocker_panel
    if relief > 0:
        result = result.cut(box(d.rocker_width+5, relief, d.rocker_height+4, d.rocker_x,
                                front+wall-relief/2, d.rocker_z-d.rocker_height/2-2))

    sx, sy = d.s2_xy
    for x, y in d.pcb_mounts:
        result = result.fuse(cylinder(4.6, d.s2_seat, x, y, floor))
        result = result.cut(cylinder(d.s2_bore, floor+d.s2_seat, x, y, 0))
        nut_pocket = (cq.Workplane("XY").center(x, y)
                      .polygon(6, d.s2_nut_flats, circumscribed=True).extrude(d.s2_nut_depth))
        result = result.cut(nut_pocket.val())
    # The USB end rests at the same height as the two screw standoffs.
    for side in (-1, 1):
        result = result.fuse(box(4, 6, d.s2_seat, sx + side*(d.s2_width/2-3), sy+9, floor))
    for y in (sy - 15, sy + 15):
        result = result.cut(box(8, 2, floor, sx, y))
    return result.clean()


def usb_panel(d):
    result = rounded_box(d.panel_width, d.panel_height, d.panel_thickness, 1.5)
    result = result.cut(box(d.breakout_window_width, d.breakout_window_height, d.panel_thickness))
    for pitch, diameter in ((d.breakout_hole_pitch, d.breakout_screw_clearance),
                            (d.panel_pitch, d.tray_screw_clearance)):
        for x in (-pitch / 2, pitch / 2):
            result = result.cut(cylinder(diameter, d.panel_thickness, x, 0, 0))
    return result.clean()


def side_support(d):
    front, rear = d.rail_y
    middle = (front + rear) / 2
    result = box(d.web_thickness, rear - front, d.upright_height, y=middle)
    for y in d.rail_y:
        result = result.fuse(box(d.post_size, d.post_size, d.upright_height, y=y))
    # The pointed roofs print with angled overhangs when the support stands upright.
    half = min((rear - front) / 2 - 12, d.upright_height / 2 - 24)
    for low, high in ((14, d.upright_height / 2 - 6),
                      (d.upright_height / 2 + 6, d.upright_height - 14)):
        edge = [(middle - half, low), (middle + half, low),
                (middle + half, high - half), (middle, high), (middle - half, high - half)]
        relief = (cq.Workplane("YZ").polyline(edge).close()
                  .extrude(d.web_thickness, both=True).val())
        result = result.cut(relief)
    for y in d.rail_y:
        for z in (0, d.upright_height - d.insert_depth):
            result = result.cut(cylinder(d.insert_pilot, d.insert_depth, 0, y, z))
    return result.clean()


def top_arm(d):
    left = -d.upright_x - d.post_size / 2
    right = max(-left, max(d.plate_mount_x) + 8)
    front, rear = d.rail_y
    spans = [box(right-left, d.rail_depth, d.arm_height, (right+left)/2, y) for y in d.rail_y]
    result = spans[0].fuse(spans[1])
    for x in (left + 5, right - 5):
        result = result.fuse(box(10, rear-front, d.arm_height, x, d.rail_mid))
    result = result.cut(box(d.bump_width + 2 * d.bump_gap + 2,
                            d.bump_length + 2 * (d.bump_gap + d.slide_travel) + 2,
                            d.arm_height, *d.bump_xy))
    for ry in d.rail_y:
        for x in (-d.upright_x, d.upright_x):
            result = result.cut(cylinder(d.screw_clearance, d.arm_height, x, ry, 0),
                                cylinder(d.head_clearance, d.head_recess, x, ry, d.arm_height-d.head_recess))
        for x in d.plate_mount_x:
            result = result.cut(cylinder(d.insert_pilot, d.insert_depth, x, ry,
                                         d.arm_height - d.insert_depth))
    return result.clean()


def camera_plate(d):
    x, y = d.phone_xy
    bx, by = d.bump_xy
    well_width = d.phone_width + 2 * d.phone_gap
    well_depth = d.phone_length + 2 * d.phone_gap
    result = box(d.phone_width + 2 * d.deck_side_margin,
                 d.phone_length + 2 * d.deck_end_margin, d.deck_height, x, y)
    for mount_x in d.plate_mount_x:
        for ry in d.rail_y:
            result = result.fuse(box(22, 2 * d.slide_travel + 14, d.deck_height, mount_x, ry))
            slot = box(d.screw_clearance, 2 * d.slide_travel, d.deck_height, mount_x, ry)
            for end in (-d.slide_travel, d.slide_travel):
                slot = slot.fuse(cylinder(d.screw_clearance, d.deck_height, mount_x, ry + end, 0))
            result = result.cut(slot)
    rim = box(well_width + 2 * d.rim_width, well_depth + 2 * d.rim_width, d.rim_height,
              x, y, d.deck_height).cut(box(well_width, well_depth, d.rim_height,
                                          x, y, d.deck_height))
    # Cut through the rim and deck so a finger can lift the front of the phone.
    front = y - d.phone_length / 2
    result = result.fuse(rim).cut(box(28, 2 * (d.deck_end_margin + 5),
                                      d.deck_height + d.rim_height, x, front))
    result = result.cut(box(d.bump_width + 2 * d.bump_gap, d.bump_length + 2 * d.bump_gap,
                            d.deck_height, bx, by))
    for side in (-1, 1):
        slot_x = x + side * (d.phone_width / 2 + d.strap_slot_offset)
        for strap_y in d.strap_y:
            result = result.cut(box(d.strap_slot_width, d.strap_slot_length, d.deck_height, slot_x, strap_y))
    return result.clean()


def parts(d):
    return {
        "electronics-base": electronics_base(d),
        "upper-tray": upper_tray(d),
        "card-cup": card_cup(d),
        "light-diffuser": light_diffuser(d),
        "usb-c-panel": usb_panel(d),
        "side-support": side_support(d),
        "top-arm": top_arm(d),
        "camera-plate": camera_plate(d),
    }


def placements(d):
    def at(x=0, y=0, z=0):
        return cq.Location(cq.Vector(x, y, z))

    return {
        "electronics-base": ("electronics-base", at()),
        "usb-c-panel": ("usb-c-panel", cq.Location(cq.Vector(0, d.base_depth / 2 + d.panel_thickness, d.panel_z),
                                                   cq.Vector(1, 0, 0), 90)),
        "upper-tray": ("upper-tray", at(z=d.shell_height)),
        "card-cup": ("card-cup", at(z=d.cup_bottom_z)),
        "light-diffuser": ("light-diffuser", at(z=d.well_floor_z + d.skirt_floor_gap)),
        "left-support": ("side-support", at(x=-d.upright_x, z=d.face_z)),
        "right-support": ("side-support", at(x=d.upright_x, z=d.face_z)),
        "top-arm": ("top-arm", at(z=d.arm_z)),
        "camera-plate": ("camera-plate", at(z=d.plate_z)),
    }


def assembly(d, models=None):
    if models is None:
        models = parts(d)
    result = cq.Assembly(name=f"graide-camera-holder-{REVISION}")
    for name, (part, location) in placements(d).items():
        color = cq.Color(0.90, 0.93, 0.93, 0.65) if part == "light-diffuser" else None
        result.add(models[part], name=name, loc=location, color=color)
    return result


def frame_at(d, z):
    distance = d.lens_z - z
    return (2 * distance * tan(radians(d.fov_x / 2)),
            2 * distance * tan(radians(d.fov_y / 2)))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def require_disjoint(a, b, name):
    require(a.intersect(b).Volume() < 1e-5, f"Interference: {name}")


def check(d, models):
    """Check geometric envelopes with the current inputs, not real equipment."""
    for name, solid in models.items():
        require(solid.isValid() and len(solid.Solids()) == 1, f"{name} must be one valid solid")
        bounds = solid.BoundingBox()
        require(max(bounds.xlen, bounds.ylen, bounds.zlen) <= 256,
                f"{name} exceeds the nominal 256 mm print envelope")
    installed = {name: models[part].moved(location)
                 for name, (part, location) in placements(d).items()}
    for (name_a, a), (name_b, b) in combinations(installed.items(), 2):
        require_disjoint(a, b, f"{name_a} and {name_b}")

    check_electronics(d, installed)
    check_mount(d, installed)

    lid = installed["upper-tray"]
    cup = installed["card-cup"]
    tray = cq.Compound.makeCompound([lid, cup])
    require_disjoint(cup.translate((0, 0, 0.3)), lid, "cup lifts off the tapered seat")
    require(cup.translate((0, 0, -0.3)).intersect(lid).Volume() > 1,
            "Cup needs a positive stop in the lid")
    width, length = d.well_size
    require(d.strip_bottom+d.strip_width <= d.well_height-d.diffuser_setback-d.diffuser_skin,
            "LED tape needs clearance below the diffuser crown")
    require(d.raw_recess > d.liner_height, "Card locating lip must clear liner")
    seat = d.well_floor_z - d.raw_recess + d.liner_height
    sample = box(d.raw_width, d.raw_length, d.raw_thickness, z=seat)
    require_disjoint(sample, tray, "raw pocket clearance")
    target_z = seat + d.raw_thickness
    tape = well_profile(d, 0, d.strip_width).cut(well_profile(d, d.strip_thickness, d.strip_width))
    seam = box(8, 12, d.strip_width, y=length/2)
    tape = tape.cut(seam).translate((0, 0, d.well_floor_z+d.strip_bottom))
    diffuser = installed["light-diffuser"]
    require_disjoint(tape, diffuser, "wraparound tape and diffuser")
    require_disjoint(tape, tray, "wraparound tape and tray")
    lead = cylinder(3, d.cup_floor+d.strip_bottom+2, *d.wire_feed, d.cup_bottom_z)
    for member in (tape, diffuser, tray):
        require_disjoint(lead, member, "lead passage at tape seam")
    for shift in (-d.slide_travel, 0, d.slide_travel):
        target = (cq.Workplane("XY").workplane(offset=target_z).rect(d.raw_width, d.raw_length)
                  .workplane(offset=d.lens_z-target_z-0.1).center(0, shift).rect(0.05, 0.05).loft().val())
        for solid in (tray, tape, diffuser):
            require_disjoint(target, solid, "whole card visible past well and LEDs")
    # Test direct illumination from each wall midpoint to the centre and four card corners.
    for ox, oy in ((width/2-d.strip_thickness, 0), (-width/2+d.strip_thickness, 0),
                   (0, -length/2+d.strip_thickness), (8, length/2-d.strip_thickness)):
        origin = cq.Vector(ox, oy, d.well_floor_z+d.strip_bottom+d.strip_width/2)
        for x, y in [(0, 0), *((x, y) for x in (-d.raw_width/2, d.raw_width/2)
                               for y in (-d.raw_length/2, d.raw_length/2))]:
            ray = cq.Edge.makeLine(origin, cq.Vector(x, y, target_z))
            require(sum(edge.Length() for edge in ray.intersect(tray).Edges()) < 1e-5, "Tray blocks LED sightline")
    fx, fy = frame_at(d, target_z)
    require(min((fx-d.raw_width)/2, (fy-d.raw_length)/2-d.slide_travel) >= d.framing_margin,
            "Raw card framing margin too small")
    print(f"Raw card: {d.lens_z-target_z:.1f} mm working distance, {fx:.1f} x {fy:.1f} mm field.")
    rim_z = d.well_floor_z + d.well_height
    frame_x, frame_y = frame_at(d, rim_z)
    require(frame_x <= d.base_width and frame_y + 2 * d.slide_travel <= d.base_depth,
            "Frame extends beyond the tray footprint at full travel")
    # A truncated rectangular viewing cone starts just below the assumed lens.
    near_z = d.lens_z - 0.05
    near_x, near_y = frame_at(d, near_z)
    cone = (cq.Workplane("XY").workplane(offset=rim_z).rect(frame_x, frame_y)
            .workplane(offset=near_z - rim_z).rect(near_x, near_y).loft().val())
    plate = installed["camera-plate"]
    for shift in (-d.slide_travel, 0, d.slide_travel):
        for name, solid in installed.items():
            if name == "camera-plate":
                solid = plate.translate((0, shift, 0))
            require_disjoint(cone.translate((0, shift, 0)), solid, f"lens field and {name} at Y {shift:g}")


def check_mount(d, installed):
    plate = installed["camera-plate"]
    arm = installed["top-arm"]
    x, y = d.phone_xy
    bx, by = d.bump_xy
    phone_z = d.plate_z + d.deck_height + d.pad_height
    bump_z = phone_z - d.bump_proud
    insertion = d.rim_height + d.bump_proud
    require_disjoint(plate, box(d.phone_width, d.phone_length, d.phone_thickness + insertion,
                               x, y, phone_z), "phone body along lift path")
    bump = box(d.bump_width, d.bump_length, d.bump_proud + insertion, bx, by, bump_z)
    require_disjoint(plate, bump, "camera bump along lift path")
    # Each seat pad stays on solid decking and under the device envelope.
    for px in (x - d.phone_width / 2 + 12, x + d.phone_width / 2 - 12):
        for py in (y - d.phone_length / 2 + 43, y + d.phone_length / 2 - 55):
            seat = box(d.pad_width, d.pad_length, 0.1, px, py, phone_z - d.pad_height - 0.1)
            require(abs(plate.intersect(seat).Volume() - seat.Volume()) < 1e-5,
                    "A phone pad seat is not fully supported")
    require(abs(x) < d.base_width / 2 - 15 and abs(y) + d.slide_travel < d.base_depth / 2 - 15,
            "Phone center lies outside the nominal feet footprint")
    for shift in (-d.slide_travel, d.slide_travel):
        moved = plate.translate((0, shift, 0))
        require_disjoint(moved, arm, "plate and arm at full travel")
        require_disjoint(bump.translate((0, shift, 0)), arm, "camera bump and arm at full travel")
        for mx in d.plate_mount_x:
            for ry in d.rail_y:
                grip = d.deck_height + d.plate_washer_height
                screw = cylinder(d.screw_diameter, d.plate_screw_length, mx, ry,
                                 d.plate_z + grip - d.plate_screw_length)
                require_disjoint(screw, moved, "plate screw at full travel")
                require_disjoint(screw, arm, "plate screw and arm pilot")
        # The strap must also be able to pass straight across the underside of the plate.
        for sy in d.strap_y:
            strap_span = box(d.phone_width + 2 * d.strap_slot_offset, d.strap_width,
                             d.strap_thickness, x, sy + shift, d.plate_z - d.strap_thickness)
            require_disjoint(strap_span, arm, "strap return under the plate")
    for side in (-1, 1):
        for sy in d.strap_y:
            sx = x + side * (d.phone_width / 2 + d.strap_slot_offset)
            strap = box(d.strap_thickness, d.strap_width, d.deck_height + d.arm_height, sx, sy, d.arm_z)
            require_disjoint(strap, plate, "strap threading path")
            for shift in (-d.slide_travel, d.slide_travel):
                require_disjoint(strap.translate((0, shift, 0)), arm, "arm and strap threading path")
        for ry in d.rail_y:
            sx = side * d.upright_x
            lower = cylinder(d.screw_diameter, d.base_screw_length, sx, ry, d.shell_height + d.tray_head_recess)
            upper = cylinder(d.screw_diameter, d.arm_screw_length, sx, ry, d.plate_z - d.head_recess - d.arm_screw_length)
            require_disjoint(lower, installed["upper-tray"], "lower screw and tray")
            require_disjoint(upper, arm, "upper screw and top arm")
            for fastener in (lower, upper):
                require_disjoint(fastener, installed["left-support"], "screw and left pilot")
                require_disjoint(fastener, installed["right-support"], "screw and right pilot")
    for extension in (d.base_screw_length - (d.tray_thickness - d.tray_head_recess),
                      d.arm_screw_length - d.arm_height + d.head_recess,
                      d.plate_screw_length - d.deck_height - d.plate_washer_height):
        require(d.screw_diameter <= extension <= d.insert_depth, "Check screw length and insert depth")
    require(2 * d.phone_gap > 0 and d.rim_height > d.pad_height, "Check the phone nest clearance")


def check_electronics(d, installed):
    shell = installed["electronics-base"]
    tray = cq.Compound.makeCompound([installed["upper-tray"], installed["card-cup"]])
    panel = installed["usb-c-panel"]
    require(0 < d.rocker_panel <= d.shell_wall, "Check switch clip panel thickness")
    front = -d.base_depth/2
    rocker = box(d.rocker_width-0.4, d.rocker_depth, d.rocker_height-0.4, d.rocker_x,
                 front+d.rocker_depth/2, d.rocker_z-(d.rocker_height-0.4)/2)
    clips = box(d.rocker_width+3, 4, d.rocker_height+2, d.rocker_x,
                front+d.rocker_panel+2, d.rocker_z-d.rocker_height/2-1)
    for envelope in (rocker, clips):
        for member in (shell, tray):
            require_disjoint(envelope, member, "rocker body or retaining clips")
    web = (d.breakout_hole_pitch - d.breakout_window_width - d.breakout_screw_clearance) / 2
    require(web >= 0.75, "USB-C panel needs at least 0.75 mm between the window and breakout holes")
    sx, sy = d.s2_xy
    board_z = d.shell_floor + d.s2_seat
    board = box(d.s2_width, d.s2_length, d.s2_height, sx, sy, board_z)
    require_disjoint(board, rocker, "rocker terminals and PCB")
    board_lift = box(d.s2_width, d.s2_length, d.shell_height, sx, sy, board_z)
    require_disjoint(board_lift, shell, "S2 Mini lift path with tray off")
    require_disjoint(board, tray, "S2 Mini and tray")
    pcb = box(d.s2_width, d.s2_length, d.s2_pcb_thickness, sx, sy, board_z)
    screw_top = board_z + d.s2_pcb_thickness
    tip_z = screw_top - d.s2_screw_length
    require(0 <= tip_z <= d.s2_nut_depth - 1.3, "S2 screw must engage the nut and clear the bench")
    for x, y in d.pcb_mounts:
        require(abs(x-sx) + 2.3 <= d.s2_width/2 and d.s2_mount_setback >= 2.3,
                "S2 standoff extends past board edge")
        pcb = pcb.cut(cylinder(d.s2_pcb_hole, d.s2_pcb_thickness, x, y, board_z))
        screw = cylinder(1.6, d.s2_screw_length, x, y, tip_z)
        require_disjoint(screw, shell, "S2 screw and standoff bore")
        require_disjoint(screw, pcb, "S2 screw and board mounting hole")
        nut = (cq.Workplane("XY").center(x, y).polygon(6, 3.2, circumscribed=True)
               .extrude(1.3).val().translate((0, 0, d.s2_nut_depth-1.3)))
        require_disjoint(nut, shell, "S2 nut and hex pocket")
        require_disjoint(cylinder(3.2, 1.6, x, y, screw_top), tray, "S2 screw head and upper tray")
    body = rear_shape(box(d.breakout_width, d.breakout_body_height, d.breakout_depth), d, d.panel_thickness)
    plug = rear_shape(box(d.usb_plug_width, d.usb_plug_height, 32, z=-32), d,
                      d.panel_thickness + d.breakout_face_thickness + d.usb_plug_setback)
    face = rear_shape(box(d.breakout_face_width, d.breakout_face_height,
                          d.breakout_face_thickness, z=-d.breakout_face_thickness),
                      d, d.panel_thickness)
    for member in ("electronics-base", "upper-tray", "card-cup", "usb-c-panel"):
        for envelope in (body, plug, face):
            require_disjoint(envelope, installed[member], f"USB-C access and {member}")
    require_disjoint(board, body, "S2 Mini and breakout")
    for x in (-d.breakout_hole_pitch / 2, d.breakout_hole_pitch / 2):
        screw = rear_shape(cylinder(d.breakout_screw_diameter, 8, x, 0, -d.breakout_face_thickness),
                           d, d.panel_thickness)
        head = rear_shape(cylinder(d.breakout_head_diameter, d.breakout_head_height, x, 0,
                                   -d.breakout_face_thickness - d.breakout_head_height),
                          d, d.panel_thickness)
        require_disjoint(screw, panel, "breakout mounting screw")
        require_disjoint(screw, shell, "breakout mounting screw and shell")
        require_disjoint(head, plug, "breakout screw head and USB plug overmould")
    for x in (-d.panel_pitch / 2, d.panel_pitch / 2):
        screw = rear_shape(cylinder(3, 12, x, 0, 0), d, d.panel_thickness)
        require_disjoint(screw, panel, "panel mounting screw")
        require_disjoint(screw, shell, "panel mounting screw and shell")
    for x, y in d.tray_mounts:
        screw = cylinder(3, d.tray_screw_length, x, y, d.face_z - d.tray_screw_length)
        require_disjoint(screw, shell, "tray screw and shell")
        require_disjoint(screw, tray, "tray screw and tray")
    require(d.tray_insert_depth >= d.tray_insert_length + 1, "Allow melt space below tray inserts")
    require(3 <= d.tray_screw_length - d.tray_thickness <= d.tray_insert_length,
            "Check M3 tray screw engagement")
    wire = cylinder(4, d.well_floor_z + 5 - d.shell_floor, *d.wire_feed, d.shell_floor)
    require_disjoint(wire, tray, "lighting wire feed and tray")
    require_disjoint(wire, shell, "lighting wire feed and shell")
    require_disjoint(wire, board, "lighting wire feed and board")
