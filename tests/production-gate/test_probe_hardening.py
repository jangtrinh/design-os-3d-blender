"""Probe hardening: finite numbers, material anchors, wall entry bound, tamper-proof
waivers in the audit, unknown printer presets, and the print-pose coverage line.

The host-only classes need no Blender. The gate classes reuse the probe fixtures
(40 x 30 x 10 mm block, slot A 16.5 x 9.0 through z, slot B starting at x = 10.25).
"""
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fixture_specs as fs  # noqa: E402
from gate_harness import GATE  # noqa: E402
from test_feature_probes import (  # noqa: E402
    SOLID_NOMINAL, VOID_NOMINAL, WAIVER, WALL_NOMINAL, ProbeGateCase, slot, spec_with)

sys.path.insert(0, os.path.join(fs.ROOT, "scripts"))
from production_gate import coverage_checks, feature_probes, spec as spec_mod  # noqa: E402

NON_FINITE = ("NaN", "Infinity", "-Infinity", "1e999")


class StubVector(list):
    def normalized(self):
        return self


class StubTree:
    @staticmethod
    def ray_cast(*_args):
        return None, None, None, None


class StubProber:
    """A closed solid whose every query says: empty space, 10 mm from any surface."""
    closed = True
    open_edges = 0
    ray_len = 100.0
    tree = StubTree()

    @staticmethod
    def _vec(point):
        return StubVector(point)

    @staticmethod
    def classify(_point):
        return False, 0, 5, 10.0

    def not_closed_note(self):
        return "not closed"


def evaluate(feat):
    return {c["name"]: c for c in feature_probes.evaluate(StubProber(), feat, "feature_bay_")}


def probe(**extra):
    feat = {"id": "bay", "type": "probe"}
    feat.update(extra)
    return feat


def wall(**extra):
    row = {"from_mm": [0.0, 0.0, 0.0], "dir": [1.0, 0.0, 0.0], "min_mm": 1.0, "max_mm": 2.0}
    row.update(extra)
    return row


class TestFiniteNumbers(unittest.TestCase):
    def write(self, text):
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        self.addCleanup(os.unlink, handle.name)
        with handle:
            handle.write(text)
        return handle.name

    def test_loader_rejects_every_non_finite_literal(self):
        for literal in NON_FINITE:
            for where in ('"void_points_mm": [[%s, 0, 10]]', '"solid_points_mm": [[0, 0, %s]]'):
                text = ('{"units": "mm", "parts": [{"id": "p", "object": "o", '
                        '"target_dims_mm": [1, 1, 1], "tol_mm": 0.1, "features": '
                        '[{"id": "usb", "type": "probe", %s}]}]}') % (where % literal)
                with self.subTest(literal=literal, where=where):
                    with self.assertRaises(spec_mod.SpecError) as ctx:
                        spec_mod.load(self.write(text))
                    self.assertIn("finite", str(ctx.exception))

    def test_validate_rejects_non_finite_values_in_a_dict_spec(self):
        for bad in (float("nan"), float("inf"), float("-inf")):
            for feat in (probe(void_points_mm=[[bad, 0.0, 0.0]]),
                         probe(solid_points_mm=[[0.0, bad, 0.0]]),
                         probe(wall_at=[wall(dir=[bad, 0.0, 0.0])]),
                         probe(wall_at=[wall(max_mm=bad)]),
                         probe(void_points_mm=[[0.0, 0.0, 0.0]], probe_surface_tol_mm=bad)):
                with self.subTest(bad=bad, feat=feat):
                    spec = fs.base()
                    spec["parts"][0]["features"] = [feat]
                    with self.assertRaises(spec_mod.SpecError):
                        spec_mod.validate(spec)

    def test_zero_length_dir_and_inverted_range_are_spec_errors(self):
        for row in (wall(dir=[0, 0, 0]), wall(dir=[1e-300, 0, 0]), wall(min_mm=3.0, max_mm=2.0)):
            with self.subTest(row=row):
                spec = fs.base()
                spec["parts"][0]["features"] = [probe(solid_points_mm=[[0, 0, 0]], wall_at=[row])]
                with self.assertRaises(spec_mod.SpecError):
                    spec_mod.validate(spec)

    def test_a_check_never_passes_a_non_finite_point(self):
        for bad in (float("nan"), float("inf"), float("-inf"), 10 ** 400):
            for label, feat in (
                    ("void", probe(void_points_mm=[[bad, 0.0, 0.0]], solid_points_mm=[[1, 1, 1]])),
                    ("solid", probe(solid_points_mm=[[0.0, 0.0, bad]]))):
                with self.subTest(bad=bad, label=label):
                    chk = evaluate(feat)["feature_bay_%s[0]" % label]
                    self.assertEqual(chk["status"], "fail", chk)
                    self.assertIn("finite", chk["note"])
                    json.dumps(chk, allow_nan=False)

    def test_a_wall_line_with_bad_numbers_fails(self):
        bad = float("nan")
        for row in (wall(from_mm=[bad, 0, 0]), wall(dir=[0, 0, 0]), wall(dir=[0, bad, 0]),
                    wall(dir=[1e-300, 0, 0]), wall(min_mm=3.0, max_mm=2.0),
                    wall(min_mm=bad), wall(entry_max_mm=bad), wall(entry_max_mm=0)):
            with self.subTest(row=row):
                chk = evaluate(probe(solid_points_mm=[[1, 1, 1]], wall_at=[row]))["feature_bay_wall[0]"]
                self.assertEqual(chk["status"], "fail", chk)
                self.assertIn("spec error", chk["note"])
                json.dumps(chk, allow_nan=False)

    def test_a_bad_surface_tolerance_fails_every_probe(self):
        for tol in (float("nan"), float("inf"), 0, -1):
            with self.subTest(tol=tol):
                names = evaluate(probe(void_points_mm=[[0, 0, 0]], solid_points_mm=[[1, 1, 1]],
                                       wall_at=[wall()], probe_surface_tol_mm=tol))
                for name in ("feature_bay_void[0]", "feature_bay_solid[0]", "feature_bay_wall[0]"):
                    self.assertEqual(names[name]["status"], "fail", names[name])
                    self.assertIn("probe_surface_tol_mm", names[name]["note"])


class TestSolidAnchor(unittest.TestCase):
    def test_void_only_probe_set_fails_with_the_instruction(self):
        for feat in (probe(void_points_mm=[[0, 0, 0]]), slot(void_points_mm=[[0, 0, 0]]),
                     probe(void_points_mm=[[0, 0, 0]], probe_surface_tol_mm=0.2)):
            name = "feature_%s_solid_anchor" % feat["id"]
            chk = {c["name"]: c for c in feature_probes.evaluate(
                StubProber(), feat, "feature_%s_" % feat["id"])}[name]
            self.assertEqual(chk["status"], "fail", chk)
            self.assertIn("void-only probe set: add a solid point just outside the opening "
                          "or a wall_at line", chk["note"])

    def test_one_solid_point_or_one_wall_line_anchors_the_set(self):
        for extra in ({"solid_points_mm": [[1, 1, 1]]}, {"wall_at": [wall()]}):
            names = evaluate(probe(void_points_mm=[[0, 0, 0]], **extra))
            self.assertEqual(names["feature_bay_solid_anchor"]["status"], "pass")

    def test_a_hole_keeps_its_own_measurement_and_needs_no_anchor(self):
        hole = {"id": "h", "type": "hole", "axis": "z", "center_mm": [0, 0, 0],
                "diameter_mm": 9.0, "tol_mm": 0.1, "void_points_mm": [[0, 0, 0]]}
        names = {c["name"] for c in feature_probes.evaluate(StubProber(), hole, "feature_h_")}
        self.assertNotIn("feature_h_solid_anchor", names)

    def test_the_audit_requires_the_anchor_check_by_name(self):
        part = {"features": [probe(void_points_mm=[[0, 0, 0]]),
                             slot(solid_points_mm=[[1, 1, 1]]),
                             {"id": "h", "type": "hole", "axis": "z", "center_mm": [0, 0, 0],
                              "diameter_mm": 1, "tol_mm": 0.1, "void_points_mm": [[0, 0, 0]]}]}
        names = coverage_checks.feature_checks(part)
        self.assertIn("feature_bay_solid_anchor", names)
        self.assertIn("feature_usb_solid_anchor", names)
        self.assertNotIn("feature_h_solid_anchor", names)


class TestAuditCatchesEditedWaivers(unittest.TestCase):
    PART = {"id": "p", "object": "o", "features": [
        {"id": "usb", "type": "slot", "axis": "z", "center_mm": [0, 0, 0], "diameter_mm": 1,
         "tol_mm": 0.1, "waiver": {"time": "t", "owner_words": "w"}}]}

    def problems(self, rows, part=None):
        observed = {"object": "o", "status": "pass", "allowed": {}, "measured": {}, "checks": rows}
        result, _ = coverage_checks.inspect_part(part or self.PART, observed, [])
        return [p for p in result["problems"] if "usb" in p], result["waivers"]

    @staticmethod
    def row(status="waived", **value):
        value = value or {"time": "t", "owner_words": "w"}
        return {"name": "feature_usb_measured", "status": status, "value": value}

    def test_an_untouched_waiver_is_accepted_and_listed(self):
        problems, waivers = self.problems([self.row()])
        self.assertEqual(problems, [])
        self.assertEqual(len(waivers), 1)

    def test_waived_edited_to_pass_is_rejected(self):
        problems, waivers = self.problems([self.row("pass")])
        self.assertTrue(problems, "a hand-edited pass must not be accepted")
        self.assertEqual(waivers, [])

    def test_a_waived_row_the_spec_does_not_back_is_rejected(self):
        part = copy.deepcopy(self.PART)
        del part["features"][0]["waiver"]
        problems, _ = self.problems([self.row()], part)
        self.assertTrue(any("spec has no valid waiver" in p for p in problems), problems)

    def test_changed_waiver_words_are_rejected(self):
        problems, _ = self.problems([self.row(time="t", owner_words="other")])
        self.assertTrue(any("differs from the spec" in p for p in problems))


class TestPrinterPresetIsNeverIgnored(unittest.TestCase):
    def test_unknown_preset_is_a_spec_error_listing_the_known_ones(self):
        for level in ("spec", "part"):
            with self.subTest(level=level):
                spec = fs.base()
                (spec if level == "spec" else spec["parts"][0])["printer_preset"] = "bambu-h3c"
                with self.assertRaises(spec_mod.SpecError) as ctx:
                    spec_mod.validate(spec)
                self.assertIn("bambu-lab-h3c", str(ctx.exception))

    def test_resolution_refuses_an_unknown_name_instead_of_not_gating(self):
        for part, spec in (({}, {"printer_preset": "nope"}), ({"printer_preset": "nope"}, {})):
            with self.assertRaises(spec_mod.SpecError):
                spec_mod.gates_print_pose(part, spec)
            with self.assertRaises(spec_mod.SpecError):
                spec_mod.resolve_print_volume_mm(part, spec)
        self.assertFalse(spec_mod.gates_print_pose({}, {}))
        self.assertTrue(spec_mod.gates_print_pose({}, {"printer_preset": "bambu-lab-h3c"}))


class TestGateRuns(ProbeGateCase):
    def test_void_only_probe_feature_fails_the_gate(self):
        for feat in (probe(void_points_mm=VOID_NOMINAL), slot(void_points_mm=VOID_NOMINAL)):
            with self.subTest(type=feat["type"]):
                code, out, rep = self.gate("probe-nominal", spec_with(feat))
                chk = self.checks(rep)["feature_%s_solid_anchor" % feat["id"]]
                self.assertEqual(chk["status"], "fail", chk)
                self.assertIn("void-only probe set", chk["note"])
                self.assertEqual(code, 1, out)

    def test_anchored_probe_sets_pass(self):
        for extra in ({"solid_points_mm": SOLID_NOMINAL}, {"wall_at": WALL_NOMINAL}):
            with self.subTest(extra=list(extra)):
                code, out, rep = self.gate("probe-nominal", spec_with(
                    slot(void_points_mm=VOID_NOMINAL, **extra)))
                self.assertEqual(self.checks(rep)["feature_usb_solid_anchor"]["status"], "pass")
                self.assertEqual(code, 0, out)

    def test_void_points_in_empty_space_outside_the_part_do_not_pass(self):
        far = [[200.0, 200.0, 200.0], [-200.0, 0.0, 50.0]]
        code, out, rep = self.gate("probe-nominal", spec_with(slot(void_points_mm=far)))
        self.assertEqual(code, 1, out)
        self.assertEqual(self.checks(rep)["feature_usb_solid_anchor"]["status"], "fail")

    def test_non_finite_spec_file_is_a_contract_error(self):
        type(self).seq += 1
        path = os.path.join(self.tmp.name, "nan-%d.json" % self.seq)
        spec = spec_with(slot(void_points_mm=[[0.0, 0.0, 0.0]], solid_points_mm=[[8.35, 0, 0]]))
        text = json.dumps(spec).replace("[[0.0, 0.0, 0.0]]", "[[NaN, 0.0, Infinity]]")
        self.assertIn("NaN", text)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        proc = subprocess.run(
            [sys.executable, GATE, "--scene", os.path.join(self.tmp.name, "probe-nominal.blend"),
             "--spec", path, "--report", os.path.join(self.tmp.name, "nan-report.json")],
            capture_output=True, text=True, timeout=600)
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertIn("finite", proc.stdout)

    def test_wall_entry_is_bounded_and_recorded(self):
        far = [dict(WALL_NOMINAL[0], from_mm=[0.0, 0.0, 0.0])]
        code, out, rep = self.gate("probe-nominal", spec_with(slot(wall_at=far)))
        chk = self.checks(rep)["feature_usb_wall[0]"]
        self.assertEqual(chk["status"], "fail", chk)
        self.assertIn("no wall within entry_max_mm", chk["note"])
        self.assertAlmostEqual(chk["value"]["entry_distance_mm"], 8.25, delta=0.01)
        self.assertEqual(code, 1, out)
        raised = [dict(far[0], entry_max_mm=9.0)]
        _, _, rep = self.gate("probe-nominal", spec_with(slot(wall_at=raised)))
        chk = self.checks(rep)["feature_usb_wall[0]"]
        self.assertEqual(chk["status"], "pass", chk)
        near = self.gate("probe-nominal", spec_with(slot(wall_at=WALL_NOMINAL)))[2]
        chk = self.checks(near)["feature_usb_wall[0]"]
        self.assertEqual(chk["status"], "pass", chk)
        self.assertAlmostEqual(chk["value"]["entry_distance_mm"], 0.25, delta=0.01)

    def test_unknown_printer_preset_exits_2_naming_the_known_presets(self):
        for level in ("spec", "part"):
            with self.subTest(level=level):
                spec = spec_with(slot(wall_at=WALL_NOMINAL))
                (spec if level == "spec" else spec["parts"][0])["printer_preset"] = "H3C"
                code, out, rep = self.gate("probe-nominal", spec)
                self.assertEqual(code, 2, out)
                self.assertIn("bambu-lab-h3c", out)

    def test_not_gating_print_pose_is_listed_in_the_unchecked_lines(self):
        line = "print-pose checks not gating: no print-pose preset declared"
        _, _, rep = self.gate("probe-nominal", spec_with(slot(wall_at=WALL_NOMINAL)))
        self.assertTrue(any(line in u for u in rep["coverage"]["unchecked"]),
                        rep["coverage"]["unchecked"])
        spec = spec_with(slot(wall_at=WALL_NOMINAL))
        spec["printer_preset"] = "bambu-lab-h3c"
        _, _, rep = self.gate("probe-nominal", spec)
        self.assertFalse(any("print-pose" in u for u in rep["coverage"]["unchecked"]),
                         rep["coverage"]["unchecked"])


class TestAuditEditedReport(ProbeGateCase):
    def run_pair(self, spec):
        type(self).seq += 1
        n = self.seq
        self.spec_path = fs.write(spec, os.path.join(self.tmp.name, "wv-spec-%d.json" % n))
        self.export = os.path.join(self.tmp.name, "wv-stl-%d" % n)
        self.report = os.path.join(self.tmp.name, "wv-report-%d.json" % n)
        self.scene = os.path.join(self.tmp.name, "probe-nominal.blend")
        proc = subprocess.run(
            [sys.executable, GATE, "--scene", self.scene, "--spec", self.spec_path,
             "--report", self.report, "--export-dir", self.export],
            capture_output=True, text=True, timeout=600)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        sys.path.insert(0, os.path.dirname(GATE))
        from production_gate.coverage import audit
        self.audit_fn = audit
        with open(self.report, "r", encoding="utf-8") as fh:
            self.original = json.load(fh)

    def audit_after(self, edit):
        rep = copy.deepcopy(self.original)
        edit(rep)
        with open(self.report, "w", encoding="utf-8") as fh:
            json.dump(rep, fh)
        return self.audit_fn(self.scene, self.spec_path, self.report, self.export)

    def test_untouched_waiver_audits_and_waived_to_pass_is_rejected(self):
        self.run_pair(spec_with(slot(waiver=WAIVER)))
        ok = self.audit_after(lambda rep: None)
        self.assertEqual(ok["status"], "PASS_DECLARED_PART_COVERAGE", ok)
        self.assertEqual(len(ok["waivers"]), 1)

        def to_pass(rep):
            row = next(c for c in rep["parts"][0]["checks"] if c["name"] == "feature_usb_measured")
            row["status"] = "pass"
            rep["waivers"] = []
        result = self.audit_after(to_pass)
        self.assertEqual(result["status"], "INCOMPLETE_DECLARED_PART_COVERAGE", result)

    def test_report_waiver_list_must_match_the_spec(self):
        self.run_pair(spec_with(slot(waiver=WAIVER)))
        result = self.audit_after(lambda rep: rep.update(waivers=[]))
        self.assertTrue(any("waivers differ" in p for p in result["problems"]), result)
        result = self.audit_after(lambda rep: rep.update(
            waivers=[dict(w, owner_words="x") for w in rep["waivers"]]))
        self.assertTrue(any("waivers differ" in p for p in result["problems"]), result)

    def test_a_waiver_added_to_the_report_only_is_rejected(self):
        self.run_pair(spec_with(slot(void_points_mm=VOID_NOMINAL, solid_points_mm=SOLID_NOMINAL)))
        extra = {"part": "probe-block", "feature": "usb", "check": "feature_usb_measured",
                 "time": "t", "owner_words": "w"}
        result = self.audit_after(lambda rep: rep.update(waivers=[extra]))
        self.assertTrue(any("waivers differ" in p for p in result["problems"]), result)


if __name__ == "__main__":
    unittest.main()
