"""Editable CadQuery model of the GrAIde camera holder. Dimensions in mm."""

from dataclasses import dataclass
from itertools import combinations
from math import radians, tan

import cadquery as cq

REVISION = "v0.1"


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
    slab_width: float = 86
    slab_length: float = 140
    slab_thickness: float = 9
    fov_x: float = 50
    fov_y: float = 64
    lens_to_mat: float = 184
    framing_margin: float = 5

    # Printed geometry and purchased hardware allowances.
    base_width: float = 230
    base_depth: float = 246
    base_height: float = 6
    mat_width: float = 194
    mat_depth: float = 234
    mat_height: float = 1
    upright_x: float = 106
    rail_y: tuple[float, float] = (-68, 4)
    post_size: float = 16
    web_thickness: float = 4
    rail_depth: float = 30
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
    base_screw_length: float = 10
    deck_screw_length: float = 14
    guide_height: float = 3
    guide_wall: float = 13
    raw_gap: float = 0.6  # per side
    slab_gap: float = 0.8  # per side
    pin_pitch: float = 62
    pin_setback: float = 3  # from the front edge of the base
    pin_diameter: float = 3
    pin_length: float = 8
    pin_pocket: float = 3.15
    pin_depth: float = 5
    guide_hole: float = 3.5
    light_opening_width: float = 180
    light_opening_height: float = 135
    light_opening_bottom: float = 30

    @property
    def mat_z(self):
        return self.base_height + self.mat_height

    @property
    def lens_z(self):
        return self.mat_z + self.lens_to_mat

    @property
    def bridge_z(self):
        return self.lens_z + self.lens_proud - self.pad_height - self.deck_height

    @property
    def upright_height(self):
        return self.bridge_z - self.base_height

    @property
    def phone_xy(self):
        return (self.phone_width / 2 - self.lens_from_left,
                self.lens_from_rear - self.phone_length / 2)

    @property
    def bump_xy(self):
        return (self.bump_width / 2 + self.bump_from_left - self.lens_from_left,
                self.lens_from_rear - self.bump_from_rear - self.bump_length / 2)

    @property
    def pin_y(self):
        return -self.base_depth / 2 + self.pin_setback

    @property
    def pin_points(self):
        return [(x, self.pin_y) for x in (-self.pin_pitch / 2, self.pin_pitch / 2)]

    @property
    def strap_y(self):
        return (self.lens_from_rear - 45, self.lens_from_rear - self.phone_length + 29)


def box(width, depth, height, x=0, y=0, z=0):
    return (cq.Workplane("XY").box(width, depth, height, centered=(True, True, False))
            .val().translate((x, y, z)))


def cylinder(diameter, height, x, y, z):
    return cq.Solid.makeCylinder(diameter / 2, height, (x, y, z))


def base(d):
    result = box(d.base_width, d.base_depth, d.base_height)
    for x in (-d.upright_x, d.upright_x):
        for y in d.rail_y:
            result = result.cut(cylinder(d.screw_clearance, d.base_height, x, y, 0),
                                cylinder(d.head_clearance, d.head_recess, x, y, 0))
    for x, y in d.pin_points:
        result = result.cut(cylinder(d.pin_pocket, d.pin_depth, x, y, d.base_height - d.pin_depth))
    return result.clean()


def side_baffle(d):
    front, rear = d.rail_y
    middle = (front + rear) / 2
    result = box(d.web_thickness, rear - front, d.upright_height, y=middle)
    for y in d.rail_y:
        result = result.fuse(box(d.post_size, d.post_size, d.upright_height, y=y))
    for y in d.rail_y:
        for z in (0, d.upright_height - d.insert_depth):
            result = result.cut(cylinder(d.insert_pilot, d.insert_depth, 0, y, z))
    return result.clean()


def camera_bridge(d):
    x, y = d.phone_xy
    bx, by = d.bump_xy
    well_width = d.phone_width + 2 * d.phone_gap
    well_depth = d.phone_length + 2 * d.phone_gap
    result = box(d.phone_width + 2 * d.deck_side_margin,
                 d.phone_length + 2 * d.deck_end_margin, d.deck_height, x, y)
    for rail_y in d.rail_y:
        result = result.fuse(box(2 * d.upright_x + d.post_size, d.rail_depth, d.deck_height, y=rail_y))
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
        for rail_y in d.rail_y:
            result = result.cut(cylinder(d.screw_clearance, d.deck_height, side * d.upright_x, rail_y, 0))
        slot_x = x + side * (d.phone_width / 2 + d.strap_slot_offset)
        for strap_y in d.strap_y:
            result = result.cut(box(d.strap_slot_width, d.strap_slot_length, d.deck_height, slot_x, strap_y))
    return result.clean()


def alignment_guide(d, width, length, gap):
    opening_x = width + 2 * gap
    opening_y = length + 2 * gap
    outside_y = opening_y + 2 * d.guide_wall
    result = box(opening_x + 2 * d.guide_wall, outside_y, d.guide_height)
    arm_start = d.pin_y - 4.5
    arm_end = -opening_y / 2 - d.guide_wall / 2
    for x, y in d.pin_points:
        result = result.fuse(box(9, arm_end - arm_start, d.guide_height, x, (arm_start + arm_end) / 2))
        result = result.cut(cylinder(d.guide_hole, d.guide_height, x, y, 0))
    result = result.cut(box(opening_x, opening_y, d.guide_height))
    for side in (-1, 1):
        result = result.cut(cylinder(24, d.guide_height, 0, side * (opening_y / 2 - 3), 0))
    return result.clean()


def parts(d):
    return {
        "base": base(d),
        "side-baffle": side_baffle(d),
        "camera-bridge": camera_bridge(d),
        "raw-guide": alignment_guide(d, d.raw_width, d.raw_length, d.raw_gap),
        "slab-guide": alignment_guide(d, d.slab_width, d.slab_length, d.slab_gap),
    }


def placements(d):
    # Part geometry stays in its own coordinate system for interchange and printing.
    return {
        "base": ("base", (0, 0, 0)),
        "left-baffle": ("side-baffle", (-d.upright_x, 0, d.base_height)),
        "right-baffle": ("side-baffle", (d.upright_x, 0, d.base_height)),
        "camera-bridge": ("camera-bridge", (0, 0, d.bridge_z)),
    }


def assembly(d, models=None):
    if models is None:
        models = parts(d)
    result = cq.Assembly(name=f"graide-camera-holder-{REVISION}")
    for name, (part, offset) in placements(d).items():
        result.add(models[part], name=name, loc=cq.Location(cq.Vector(*offset)))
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
    installed = {name: models[part].translate(offset)
                 for name, (part, offset) in placements(d).items()}
    for (name_a, a), (name_b, b) in combinations(installed.items(), 2):
        require_disjoint(a, b, f"{name_a} and {name_b}")

    mat = box(d.mat_width, d.mat_depth, d.mat_height, z=d.base_height)
    for name, solid in installed.items():
        require_disjoint(mat, solid, f"mat and {name}")
    for name, width, depth, height in (
        ("raw", d.raw_width, d.raw_length, d.raw_thickness),
        ("slab", d.slab_width, d.slab_length, d.slab_thickness),
    ):
        guide = models[f"{name}-guide"].translate((0, 0, d.mat_z))
        sample = box(width, depth, height, z=d.mat_z)
        require_disjoint(sample, guide, f"{name} and guide")
        for member, solid in installed.items():
            require_disjoint(guide, solid, f"{name} guide and {member}")
        for x, y in d.pin_points:
            pin = cylinder(d.pin_diameter, d.pin_length, x, y, d.base_height - d.pin_depth)
            require_disjoint(pin, guide, f"{name} guide and locating pin")
            require_disjoint(pin, mat, "mat and locating pin")
            require_disjoint(pin, installed["base"], "base and locating pin")
        frame_x, frame_y = frame_at(d, d.mat_z + height)
        margin_x, margin_y = (frame_x - width) / 2, (frame_y - depth) / 2
        require(min(margin_x, margin_y) >= d.framing_margin, f"{name} framing margin too small")
        print(f"{name}: {d.lens_to_mat - height:.1f} mm working distance, "
              f"{frame_x:.1f} x {frame_y:.1f} mm frame, {margin_x:.1f} / {margin_y:.1f} mm margins")

    frame_x, frame_y = frame_at(d, d.mat_z)
    require(frame_x <= d.mat_width and frame_y <= d.mat_depth, "Frame extends beyond the dark mat")
    # A truncated rectangular viewing cone starts just below the assumed lens.
    near_z = d.lens_z - 0.05
    near_x, near_y = frame_at(d, near_z)
    cone = (cq.Workplane("XY").workplane(offset=d.mat_z).rect(frame_x, frame_y)
            .workplane(offset=near_z - d.mat_z).rect(near_x, near_y).loft().val())
    for name, solid in installed.items():
        require_disjoint(cone, solid, f"lens field and {name}")

    bridge = installed["camera-bridge"]
    x, y = d.phone_xy
    bx, by = d.bump_xy
    phone_z = d.bridge_z + d.deck_height + d.pad_height
    insertion = d.rim_height + d.bump_proud
    require_disjoint(bridge, box(d.phone_width, d.phone_length, d.phone_thickness + insertion,
                                 x, y, phone_z), "phone body along lift path")
    require_disjoint(bridge, box(d.bump_width, d.bump_length, d.bump_proud + insertion,
                                 bx, by, phone_z - d.bump_proud), "camera bump along lift path")
    # Each seat pad stays on solid decking and under the device envelope.
    for px in (x - d.phone_width / 2 + 12, x + d.phone_width / 2 - 12):
        for py in (y - d.phone_length / 2 + 43, y + d.phone_length / 2 - 55):
            seat = box(d.pad_width, d.pad_length, 0.1, px, py, phone_z - d.pad_height - 0.1)
            require(abs(bridge.intersect(seat).Volume() - seat.Volume()) < 1e-5,
                    "A phone pad seat is not fully supported")
    require(abs(x) < d.base_width / 2 - 15 and abs(y) < d.base_depth / 2 - 15,
            "Phone center lies outside the nominal feet footprint")
    for side in (-1, 1):
        for sy in d.strap_y:
            sx = x + side * (d.phone_width / 2 + d.strap_slot_offset)
            strap = box(d.strap_thickness, d.strap_width, d.deck_height, sx, sy, d.bridge_z)
            require_disjoint(strap, bridge, "strap threading path")
        for ry in d.rail_y:
            sx = side * d.upright_x
            lower = cylinder(d.screw_diameter, d.base_screw_length, sx, ry, d.head_recess)
            upper = cylinder(d.screw_diameter, d.deck_screw_length, sx, ry,
                             d.bridge_z + d.deck_height - d.deck_screw_length)
            require_disjoint(lower, installed["base"], "base screw shank and base")
            require_disjoint(upper, bridge, "upper screw shank and bridge")
            for fastener in (lower, upper):
                require_disjoint(fastener, installed["left-baffle"], "screw and left pilot")
                require_disjoint(fastener, installed["right-baffle"], "screw and right pilot")
    for extension in (d.base_screw_length - (d.base_height - d.head_recess),
                      d.deck_screw_length - d.deck_height):
        require(d.screw_diameter <= extension <= d.insert_depth, "Check screw length and insert depth")
    require(2 * d.phone_gap > 0 and d.rim_height > d.pad_height, "Check the phone nest clearance")
    require(d.mat_height < d.pin_length - d.pin_depth <= d.mat_height + d.guide_height,
            "Locating pins must engage the guide without standing proud of it")
    for y in (-d.base_depth / 4, d.base_depth / 4):
        light = box(d.light_opening_width, d.base_depth / 2, d.light_opening_height,
                    y=y, z=d.light_opening_bottom)
        for name, solid in installed.items():
            require_disjoint(light, solid, f"open lighting path and {name}")
