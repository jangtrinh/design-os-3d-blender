"""Print-pose checks (COM stability, slender orientation, floating cantilever).

They assume the modelled pose is the print pose, Z up, so they fail a part only
when its resolved printer preset opts in (the Bambu Lab H3C preset does). Under
any other preset, an explicit build volume alone, or nothing, they still run and
record the measured values, but only as `info`.
"""
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fixture_specs as fs  # noqa: E402
from gate_harness import BLENDER, run_gate, tmp  # noqa: E402

CHECKS = ("bed_fit_com_stability", "bed_fit_slender_orientation", "floating_cantilever")
NOT_GATING = "not gating: no print-pose preset declared"

_SHAPES = """
import sys
import bmesh
import bpy

MM = 0.001
shape, out = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_homefile(use_empty=True)


def box(sx, sy, sz, z=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.verts.ensure_lookup_table()
    bmesh.ops.scale(bm, vec=(sx * MM, sy * MM, sz * MM), verts=bm.verts[:])
    bmesh.ops.translate(bm, vec=(0.0, 0.0, z * MM), verts=bm.verts[:])
    me = bpy.data.meshes.new("bracket-m3")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("bracket-m3", me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


if shape == "plain":
    box(40.0, 40.0, 10.0)
elif shape == "slender":
    box(10.0, 10.0, 60.0)
elif shape == "tee":
    stem = box(10.0, 10.0, 10.0)
    plate = box(40.0, 40.0, 5.0, z=7.0)
    mod = stem.modifiers.new("u", "BOOLEAN")
    mod.operation = "UNION"
    mod.object = plate
    mod.solver = "EXACT"
    with bpy.context.temp_override(object=stem, active_object=stem, selected_objects=[stem]):
        assert bpy.ops.object.modifier_apply(modifier=mod.name) == {"FINISHED"}
    bpy.data.objects.remove(plate, do_unlink=True)
else:
    raise SystemExit("unknown shape " + shape)
bpy.ops.wm.save_as_mainfile(filepath=out, compress=False)
"""

DIMS = {"plain": [40.0, 40.0, 10.0], "slender": [10.0, 10.0, 60.0], "tee": [40.0, 40.0, 14.5]}


def _scene(shape):
    name = "pose-" + shape
    root = tmp()
    out = os.path.join(root, name + ".blend")
    if not os.path.isfile(out):
        script = os.path.join(root, "gen_%s.py" % name)
        with open(script, "w", encoding="utf-8") as fh:
            fh.write(_SHAPES)
        proc = subprocess.run(
            [BLENDER, "--factory-startup", "-b", "--python-exit-code", "3",
             "--python", script, "--", shape, out],
            capture_output=True, text=True, timeout=120)
        if not os.path.isfile(out):
            raise RuntimeError("scene %r failed:\n%s\n%s" % (name, proc.stdout[-1500:], proc.stderr[-1500:]))
    return name


def _run(shape, label, spec_edit=None, part_edit=None):
    spec = fs.bed(DIMS[shape])
    spec["parts"][0]["tol_mm"] = 0.5
    spec["parts"][0].pop("max_overhang_deg", None)
    if spec_edit:
        spec_edit(spec)
    if part_edit:
        part_edit(spec["parts"][0])
    path = fs.write(spec, os.path.join(tmp(), "pose-%s-%s.spec.json" % (shape, label)))
    _code, out, rep = run_gate(_scene(shape), path)
    return {c["name"]: c for c in rep["parts"][0]["checks"]}, out


def _h3c(spec):
    spec["printer_preset"] = "bambu-lab-h3c"


class TestPrintPoseGating(unittest.TestCase):
    def test_passing_geometry_passes_under_h3c(self):
        by, out = _run("plain", "h3c", _h3c)
        for name in CHECKS:
            self.assertEqual(by[name]["status"], "pass", out)

    def test_slender_part_fails_com_and_slender_under_h3c(self):
        by, out = _run("slender", "h3c", _h3c)
        self.assertEqual(by["bed_fit_com_stability"]["status"], "fail", out)
        self.assertEqual(by["bed_fit_slender_orientation"]["status"], "fail", out)
        self.assertEqual(by["floating_cantilever"]["status"], "pass", out)

    def test_overhanging_lip_fails_floating_cantilever_under_h3c(self):
        by, out = _run("tee", "h3c", _h3c)
        self.assertEqual(by["floating_cantilever"]["status"], "fail", out)
        self.assertGreater(by["floating_cantilever"]["value"], 0)
        self.assertEqual(by["bed_fit_com_stability"]["status"], "pass", out)

    def test_same_geometry_is_info_with_measured_values_without_preset(self):
        for shape in ("slender", "tee"):
            by, out = _run(shape, "none")
            for name in CHECKS:
                self.assertEqual(by[name]["status"], "info", "%s %s\n%s" % (shape, name, out))
                self.assertIn(NOT_GATING, by[name]["note"])
        slender, _ = _run("slender", "none")
        self.assertAlmostEqual(slender["bed_fit_com_stability"]["value"]["tipping_angle_deg"], 9.46, delta=0.05)
        self.assertEqual(slender["bed_fit_slender_orientation"]["value"]["height_mm"], 60.0)
        tee, _ = _run("tee", "none")
        self.assertGreater(tee["floating_cantilever"]["value"], 0)

    def test_volume_only_and_non_opting_presets_do_not_gate(self):
        cases = {
            "volume": lambda s: s.update(print_volume_mm=[330.0, 320.0, 325.0]),
            "a1mini": lambda s: s.update(printer_preset="bambu-a1-mini"),
            "x1c": lambda s: s.update(printer_preset="bambu-x1c-p1s-a1"),
        }
        for label, edit in cases.items():
            by, out = _run("slender", label, edit)
            for name in CHECKS:
                self.assertEqual(by[name]["status"], "info", "%s %s\n%s" % (label, name, out))

    def test_part_preset_overrides_spec_preset(self):
        by, out = _run("slender", "part-h3c", None, lambda p: p.update(printer_preset="bambu-lab-h3c"))
        self.assertEqual(by["bed_fit_slender_orientation"]["status"], "fail", out)
        by, out = _run("slender", "part-a1", _h3c, lambda p: p.update(printer_preset="bambu-a1-mini"))
        self.assertEqual(by["bed_fit_slender_orientation"]["status"], "info", out)

    def test_allow_flags_still_work_under_h3c(self):
        by, out = _run("slender", "allow", _h3c, lambda p: p.update(allow_slender_upright=True))
        self.assertEqual(by["bed_fit_slender_orientation"]["status"], "pass", out)
        self.assertEqual(by["bed_fit_com_stability"]["status"], "pass", out)
        by, out = _run("tee", "allow-fc", _h3c, lambda p: p.update(allow_floating_cantilever=True))
        self.assertEqual(by["floating_cantilever"]["status"], "info", out)
        self.assertNotIn(NOT_GATING, by["floating_cantilever"]["note"])


if __name__ == "__main__":
    unittest.main()
