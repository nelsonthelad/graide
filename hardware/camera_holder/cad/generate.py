"""Regenerate and verify the STEP, STL and SVG deliverables for this revision."""

import argparse
import struct
from collections import Counter
from pathlib import Path

import cadquery as cq
from drawings import write_drawings
from fixture import REVISION, Dimensions, assembly, check, parts, require
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib


def analytic_bounds(shape):
    bounds = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape.wrapped, bounds, False, False)
    return bounds.Get()


def check_step(path, originals):
    imported = cq.importers.importStep(str(path)).solids().vals()
    require(len(imported) == len(originals), f"{path.name}: wrong number of STEP solids")
    require(all(solid.isValid() for solid in imported), f"{path.name}: invalid STEP solid")
    expected = cq.Compound.makeCompound(originals)
    actual = cq.Compound.makeCompound(imported)
    require(abs(expected.Volume() - actual.Volume()) < 0.01, f"{path.name}: STEP volume changed")
    require(all(abs(a - b) < 1e-4 for a, b in zip(analytic_bounds(expected), analytic_bounds(actual))),
            f"{path.name}: STEP bounds changed")


def check_stl(path):
    data = path.read_bytes()
    triangle_count = struct.unpack_from("<I", data, 80)[0]
    require(triangle_count > 0 and len(data) == 84 + 50 * triangle_count,
            f"{path.name}: invalid binary STL")
    edges = Counter()
    for record in struct.iter_unpack("<12fH", data[84:]):
        a, b, c = (tuple(round(value, 5) for value in record[index:index + 3])
                   for index in (3, 6, 9))
        require(len({a, b, c}) == 3, f"{path.name}: collapsed STL triangle")
        for start, end in ((a, b), (b, c), (c, a)):
            edges[tuple(sorted((start, end)))] += 1
    require(all(count == 2 for count in edges.values()), f"{path.name}: STL has open or nonmanifold edges")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1],
                        help="Output root for the exports and drawings directories")
    args = parser.parse_args()
    d = Dimensions()
    models = parts(d)
    check(d, models)
    exports = args.output / "exports"
    drawings = args.output / "drawings"
    exports.mkdir(parents=True, exist_ok=True)
    drawings.mkdir(parents=True, exist_ok=True)
    for name, solid in models.items():
        step = exports / f"{REVISION}-{name}.step"
        cq.exporters.export(solid, str(step))
        check_step(step, [solid])
    fixture = assembly(d, models)
    step = exports / f"{REVISION}-assembly.step"
    fixture.export(str(step))
    check_step(step, fixture.toCompound().Solids())
    write_drawings(drawings, d, models)
    for name, solid in models.items():
        stl = exports / f"{REVISION}-{name}.stl"
        print_shape = solid
        if name in ("upper-tray", "top-arm", "light-diffuser"):
            print_shape = solid.rotate((0, 0, 0), (1, 0, 0), 180).translate((0, 0, solid.BoundingBox().zmax))
        require(print_shape.exportStl(str(stl), tolerance=0.05, angularTolerance=0.12),
                f"{stl.name}: meshing failed")
        check_stl(stl)
    print(f"{REVISION}: {len(models)} part STEPs, 1 assembly STEP, {len(models)} watertight STLs and 6 SVG sheets")


if __name__ == "__main__":
    main()
