"""Fixtures for the cutout-probe tests: one 40 x 30 x 10 mm block per scenario.

Every scene is built from primitives so the true geometry is known:
  slot A  through z, centred on the origin, 16.5 x 9.0 (or 12.0 x 5.2)
  slot B  through z, 5.0 wide in x, 9.0 in y, starting at x = 10.25 (or 10.05)
so the wall from the 16.5 mm slot edge (x = 8.25) is 2.0 mm (or 1.8 mm) thick along +x.

Run headless:
    Blender --factory-startup -b --python-exit-code 3 \
        --python tests/production-gate/make_probe_fixtures.py -- --out <dir>
"""
import argparse
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh  # noqa: E402
import bpy  # noqa: E402
import make_fixtures as m  # noqa: E402

NAME = "probe-block"


def block(slot_a=(16.5, 9.0), b_x0=10.25):
    m.reset()
    ob = m.box(NAME, 40.0, 30.0, 10.0)
    m.cut(ob, m.box("slotA", slot_a[0], slot_a[1], 40.0))
    m.cut(ob, m.box("slotB", 5.0, 9.0, 40.0, at=(b_x0 + 2.5, 0.0, 0.0)))
    return ob


def open_shell():
    ob = block()
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[max(bm.faces, key=lambda f: f.calc_area())],
                     context="FACES_ONLY")
    bm.to_mesh(ob.data)
    bm.free()
    return ob


SCENES = {
    "probe-nominal": lambda: block(),
    "probe-undersized": lambda: block(slot_a=(12.0, 5.2)),
    "probe-thinwall": lambda: block(b_x0=10.05),
    "probe-open": open_shell,
}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    for name, make in SCENES.items():
        make()
        m.save(args.out, name)
    print("PROBE_FIXTURES_OK")


if __name__ == "__main__":
    main()
