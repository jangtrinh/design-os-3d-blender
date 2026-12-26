"""Gate contract: exit codes, sentinel, hashes, determinism, coverage.

Fixtures are generated from primitives into a temp dir; builds/ is never read.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fixture_specs as fs  # noqa: E402
from gate_harness import GATE, run_gate, statuses, tmp, write_spec  # noqa: E402

sys.path.insert(0, os.path.join(fs.ROOT, "scripts"))
from production_gate import spec as spec_mod  # noqa: E402


class TestContract(unittest.TestCase):
    def test_sentinel_is_last_line(self):
        code, out, _rep = run_gate("positive", fs.EXAMPLE)
        self.assertEqual(code, 0, out)
        self.assertTrue(out.strip().splitlines()[-1].startswith("AGENT_OK "), out)

    def test_incomplete_spec_exits_2(self):
        path = write_spec(fs.incomplete(), "incomplete.spec.json")
        code, out, rep = run_gate("positive", path)
        self.assertEqual(code, 2, out)
        self.assertIn("target_dims_mm", out)
        self.assertIsNone(rep)
        self.assertTrue(out.strip().splitlines()[-1].startswith("AGENT_FAIL "))

    def test_unknown_part_id_exits_2(self):
        code, out, _rep = run_gate("positive", fs.EXAMPLE, ["--parts", "no-such-part"])
        self.assertEqual(code, 2, out)
        self.assertIn("no-such-part", out)

    def test_missing_scene_exits_2(self):
        proc = subprocess.run(
            [sys.executable, GATE, "--scene", os.path.join(tmp(), "nope.blend"),
             "--spec", fs.EXAMPLE, "--report", os.path.join(tmp(), "n.json")],
            capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2, proc.stdout)

    def test_object_absent_from_scene_exits_2(self):
        spec = fs.base()
        spec["parts"][0]["object"] = "not-in-this-scene"
        path = write_spec(spec, "badobject.spec.json")
        code, out, _rep = run_gate("positive", path)
        self.assertEqual(code, 2, out)
        self.assertIn("missing from the scene", out)

    def test_unusable_blender_exits_2(self):
        folder = tempfile.mkdtemp(dir=tmp())
        plain, broken = os.path.join(folder, "plain"), os.path.join(folder, "broken")
        for path, mode in ((plain, 0o644), (broken, 0o755)):
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("not a program")
            os.chmod(path, mode)
        for blender in (plain, broken, folder, os.path.join(folder, "absent")):
            with self.subTest(blender=os.path.basename(blender)):
                proc = subprocess.run(
                    [sys.executable, GATE, "--scene", fs.EXAMPLE, "--spec", fs.EXAMPLE,
                     "--report", os.path.join(folder, "r.json")],
                    capture_output=True, text=True, env=dict(os.environ, BLENDER_BIN=blender))
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                self.assertIn(blender, proc.stdout)
                self.assertTrue(proc.stdout.strip().splitlines()[-1].startswith("AGENT_FAIL "))

    def test_a_run_without_a_report_does_not_quote_the_earlier_one(self):
        report = os.path.join(tmp(), "reused-report.json")
        code, out, _rep = run_gate("positive", fs.EXAMPLE, report=report)
        self.assertEqual(code, 0, out)
        self.assertIn("1 part(s)", out)
        spec = fs.base()
        spec["parts"][0]["object"] = "not-in-this-scene"
        code, out, _rep = run_gate("positive", write_spec(spec, "gone.spec.json"), report=report)
        self.assertEqual(code, 2, out)
        self.assertNotIn("part(s)", out)
        self.assertIn("from an earlier run", out)


def _renamed(path, old, new):
    """The example spec with one field renamed; path walks to its container."""
    spec = fs.base()
    node = spec
    for key in path:
        node = node[key]
    node[new] = node.pop(old)
    return spec


class TestMisspelledFields(unittest.TestCase):
    PART = ("parts", 0)

    def test_near_miss_is_rejected_and_names_the_real_field(self):
        for path, old, new in (
            (self.PART, "min_wall_mm", "min_wall"),
            (self.PART, "min_wall_mm", "minWallMm"),
            (self.PART, "min_wall_mm", "min-wall-mm"),
            (self.PART, "features", "feature"),
            ((), "required_checks", "required_check"),
            (self.PART + ("features", 0), "tol_mm", "tol"),
        ):
            with self.subTest(new):
                with self.assertRaises(spec_mod.SpecError) as caught:
                    spec_mod.validate(_renamed(path, old, new))
                self.assertIn(repr(new), str(caught.exception))
                self.assertIn(repr(old), str(caught.exception))

    def test_unrelated_extra_fields_are_allowed_and_listed(self):
        spec = fs.base()
        spec["$schema"] = "build-spec.schema.json"
        spec["constants"] = {"min_wall": 2}
        spec["parts"][0]["note"] = "printed flat"
        self.assertCountEqual(spec_mod.unread_fields(spec_mod.validate(spec)),
                              ["spec.constants", "spec.parts[0].note"])

    def test_hole_fields_on_a_probe_are_listed_not_suggested(self):
        spec = fs.base()
        spec["parts"][0]["features"] = [{"id": "bay", "type": "probe", "void_points_mm": [[0, 0, 0]],
                                         "diameter": 5.0, "depth_mm": 2.0}]
        self.assertCountEqual(spec_mod.unread_fields(spec_mod.validate(spec)),
                              ["spec.parts[0].features[0].diameter", "spec.parts[0].features[0].depth_mm"])

    def test_near_miss_beside_the_real_field_is_only_listed(self):
        spec = fs.base()
        spec["parts"][0]["min_wall"] = 9.0
        self.assertEqual(spec_mod.unread_fields(spec_mod.validate(spec)),
                         ["spec.parts[0].min_wall"])

    def test_gate_exits_2_on_a_misspelled_wall_minimum(self):
        path = write_spec(_renamed(self.PART, "min_wall_mm", "min_wall"), "min-wall.spec.json")
        code, out, rep = run_gate("thinwall", path)
        self.assertEqual(code, 2, out)
        self.assertIn("min_wall_mm", out)
        self.assertIsNone(rep)

    def test_gate_report_lists_fields_it_did_not_read(self):
        spec = fs.base()
        spec["parts"][0]["surface_finish"] = "matte"
        code, out, rep = run_gate("positive", write_spec(spec, "extra-field.spec.json"))
        self.assertEqual(code, 0, out)
        self.assertIn("spec.parts[0].surface_finish: field is not read by this gate",
                      rep["coverage"]["unchecked"])


class TestPositive(unittest.TestCase):
    def test_manifest_file_is_stable_across_rerun_and_cwd(self):
        exp = os.path.join(tmp(), "exp-stable")
        recorded = []
        for cwd in (None, tmp()):
            code, out, _rep = run_gate("positive", fs.EXAMPLE, ["--export-dir", exp], cwd=cwd)
            self.assertEqual(code, 0, out)
            with open(os.path.join(exp, "manifest.json"), "r", encoding="utf-8") as fh:
                recorded.append([e["file"] for e in json.load(fh)["parts"]])
        self.assertEqual(recorded[0], recorded[1])
        self.assertEqual(recorded[0], ["%s.stl" % p["id"] for p in fs.base()["parts"]])

    def test_pass_and_export_manifest(self):
        exp = os.path.join(tmp(), "exp")
        code, out, rep = run_gate("positive", fs.EXAMPLE, ["--export-dir", exp])
        self.assertEqual(code, 0, out)
        self.assertEqual(rep["failed"], [])
        self.assertEqual(rep["required_checks_missing"], [])
        with open(os.path.join(exp, "manifest.json"), "r", encoding="utf-8") as fh:
            man = json.load(fh)
        self.assertEqual(len(man["parts"]), 1)
        entry = man["parts"][0]
        self.assertEqual(len(entry["sha256"]), 64)
        self.assertGreater(entry["triangles"], 0)
        self.assertEqual(entry["file"], "%s.stl" % entry["id"])
        self.assertTrue(os.path.isfile(os.path.join(exp, entry["file"])))
        for k in range(3):
            self.assertAlmostEqual(entry["dims_mm"][k], [40.0, 20.0, 6.0][k], delta=0.05)
        st = statuses(rep)
        self.assertEqual(st["roundtrip_bbox_dims_mm"], "pass")
        self.assertEqual(st["roundtrip_non_manifold_edges"], "pass")

    def test_report_is_deterministic(self):
        a = os.path.join(tmp(), "det-a.json")
        b = os.path.join(tmp(), "det-b.json")
        run_gate("positive", fs.EXAMPLE, report=a)
        run_gate("positive", fs.EXAMPLE, report=b)
        def _load(path):
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        ra, rb = _load(a), _load(b)
        for r in (ra, rb):
            r.pop("timestamp"), r.pop("duration_s")
        self.assertEqual(ra, rb)

    def test_one_byte_of_spec_changes_the_hash(self):
        spec = fs.base()
        spec["parts"][0]["tol_mm"] = 0.21
        path = write_spec(spec, "tweaked.spec.json")
        _c1, _o1, r1 = run_gate("positive", fs.EXAMPLE, report=os.path.join(tmp(), "h1.json"))
        _c2, _o2, r2 = run_gate("positive", path, report=os.path.join(tmp(), "h2.json"))
        self.assertEqual(r1["inputs"]["scene_sha256"], r2["inputs"]["scene_sha256"])
        self.assertNotEqual(r1["inputs"]["spec_sha256"], r2["inputs"]["spec_sha256"])

    def test_required_check_that_never_runs_fails_the_gate(self):
        spec = fs.base()
        spec["required_checks"] = ["a_check_that_does_not_exist"]
        path = write_spec(spec, "required.spec.json")
        code, out, rep = run_gate("positive", path,
                                  report=os.path.join(tmp(), "required.json"))
        self.assertEqual(code, 1, out)
        self.assertEqual(rep["required_checks_missing"], ["a_check_that_does_not_exist"])
        self.assertIn("required_check", " ".join(rep["coverage"]["unchecked"]))

    def test_coverage_names_what_was_not_checked(self):
        _c, _o, rep = run_gate("positive", fs.EXAMPLE)
        joined = " ".join(rep["coverage"]["unchecked"])
        self.assertIn("export round trip", joined)
        self.assertTrue(any("load capacity" in e for e in rep["exclusions"]))



if __name__ == "__main__":
    unittest.main()
