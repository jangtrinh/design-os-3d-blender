"""Host-only contract tests: schema shape, waiver rules and audit check names."""
import copy
import json
import os
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fixture_specs as fs  # noqa: E402

sys.path.insert(0, os.path.join(fs.ROOT, "scripts"))
from production_gate import spec as spec_mod  # noqa: E402
from production_gate.coverage_checks import feature_checks  # noqa: E402
from production_gate import feature_probes  # noqa: E402

EXAMPLE = os.path.join(fs.ROOT, "specs", "examples", "cutout-probe.spec.json")
WAIVER = {"time": "2026-12-11T10:05:00+07:00", "owner_words": "ok, do it later"}


def with_feature(feature):
    spec = fs.base()
    spec["parts"][0]["features"] = [feature]
    return spec


def slot(**extra):
    feat = {"id": "usb", "type": "slot", "axis": "z", "center_mm": [0, 0, 0],
            "diameter_mm": 9.0, "tol_mm": 0.1}
    feat.update(extra)
    return feat


class TestSchema(unittest.TestCase):
    def test_probe_feature_needs_a_probe_field(self):
        with self.assertRaises(spec_mod.SpecError) as ctx:
            spec_mod.validate(with_feature({"id": "bay", "type": "probe"}))
        self.assertIn("needs at least one of", str(ctx.exception))

    def test_probe_feature_needs_an_id(self):
        with self.assertRaises(spec_mod.SpecError) as ctx:
            spec_mod.validate(with_feature({"type": "probe", "void_points_mm": [[0, 0, 0]]}))
        self.assertIn("missing required field 'id'", str(ctx.exception))

    def test_probe_feature_with_each_probe_field_is_valid(self):
        for extra in ({"void_points_mm": [[0, 0, 0]]}, {"solid_points_mm": [[1, 2, 3]]},
                      {"wall_at": [{"from_mm": [0, 0, 0], "dir": [1, 0, 0],
                                    "min_mm": 1.0, "max_mm": 2.0}]}):
            feat = {"id": "bay", "type": "probe"}
            feat.update(extra)
            spec_mod.validate(with_feature(feat))

    def test_malformed_probe_data_is_rejected(self):
        for bad in ({"void_points_mm": [[0, 0]]}, {"void_points_mm": []},
                    {"solid_points_mm": [["a", 0, 0]]},
                    {"wall_at": [{"from_mm": [0, 0, 0], "dir": [1, 0, 0], "min_mm": 1.0}]},
                    {"wall_at": [{"from_mm": [0, 0, 0], "dir": [1, 0, 0],
                                  "min_mm": 3.0, "max_mm": 2.0}]},
                    {"wall_at": [{"from_mm": [0, 0, 0], "dir": [0, 0, 0],
                                  "min_mm": 1.0, "max_mm": 2.0}]},
                    {"probe_surface_tol_mm": 0}):
            with self.subTest(bad=bad), self.assertRaises(spec_mod.SpecError):
                spec_mod.validate(with_feature(slot(**bad)))

    def test_existing_required_fields_are_not_loosened(self):
        for missing in ("axis", "center_mm", "diameter_mm", "tol_mm"):
            for ftype in ("hole", "boss", "slot"):
                feat = slot(type=ftype)
                del feat[missing]
                with self.subTest(missing=missing, ftype=ftype), self.assertRaises(spec_mod.SpecError):
                    spec_mod.validate(with_feature(feat))

    def test_waiver_shape_errors_are_gate_failures_not_spec_errors(self):
        spec_mod.validate(with_feature(slot(waiver={"time": "", "owner_words": ""})))
        spec_mod.validate(with_feature(slot(waiver={})))

    def test_shipped_example_validates_and_uses_a_probe(self):
        with open(EXAMPLE, "r", encoding="utf-8") as fh:
            spec = json.load(fh)
        spec_mod.validate(spec)
        feats = [f for p in spec["parts"] for f in p["features"]]
        self.assertTrue(any(feature_probes.has_probes(f) for f in feats))


class TestWaiverRules(unittest.TestCase):
    def test_valid(self):
        self.assertTrue(feature_probes.waiver_state(slot(waiver=WAIVER))[0])

    def test_absent_is_not_a_waiver(self):
        ok, reason = feature_probes.waiver_state(slot())
        self.assertFalse(ok)
        self.assertIsNone(reason)

    def test_each_invalid_form_names_its_defect(self):
        for waiver in ({"time": "x", "owner_words": ""}, {"time": " ", "owner_words": "x"},
                       {"owner_words": "x"}, {"time": "x"}, {}, "yes", {"time": 1, "owner_words": "x"}):
            with self.subTest(waiver=waiver):
                ok, reason = feature_probes.waiver_state(slot(waiver=waiver))
                self.assertFalse(ok)
                self.assertTrue(reason)


class TestCheckNames(unittest.TestCase):
    def names(self, *features):
        return feature_checks({"features": list(features)})

    def test_unprobed_non_hole_expects_measured(self):
        self.assertEqual(self.names(slot()), {"feature_usb_measured"})
        self.assertEqual(self.names(slot(waiver=WAIVER)), {"feature_usb_measured"})

    def test_probed_non_hole_expects_one_check_per_probe(self):
        wall = {"from_mm": [0, 0, 0], "dir": [1, 0, 0], "min_mm": 1, "max_mm": 2}
        got = self.names(slot(void_points_mm=[[0, 0, 0]] * 2, solid_points_mm=[[1, 0, 0]],
                              wall_at=[wall]))
        self.assertEqual(got, {"feature_usb_void[0]", "feature_usb_void[1]",
                               "feature_usb_solid[0]", "feature_usb_wall[0]",
                               "feature_usb_solid_anchor"})

    def test_hole_keeps_its_names_and_adds_probe_checks(self):
        hole = {"id": "h", "type": "hole", "void_points_mm": [[0, 0, 0]]}
        self.assertEqual(self.names(hole), {"feature_h_diameter_mm", "feature_h_material_around",
                                            "feature_h_bore_clear", "feature_h_void[0]"})


if __name__ == "__main__":
    unittest.main()
