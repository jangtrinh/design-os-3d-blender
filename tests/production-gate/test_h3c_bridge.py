"""Tests for Bambu Lab H3C printer_preset and the prepare-for-h3c bridge."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))

from production_gate import spec as spec_mod  # noqa: E402

BLENDER = os.environ.get("BLENDER_BIN", "/Applications/Blender.app/Contents/MacOS/Blender")


def test_h3c_example_spec_validates():
    loaded = spec_mod.load(str(REPO / "specs" / "examples" / "h3c-part.spec.json"))
    assert loaded["printer_preset"] == "bambu-lab-h3c"
    vol, src = spec_mod.resolve_print_volume_mm(loaded["parts"][0], loaded)
    assert vol == [330.0, 320.0, 325.0]
    assert src == "spec_preset:bambu-lab-h3c"


def test_resolve_volume_precedence():
    assert spec_mod.resolve_print_volume_mm({}, {}) == ([256.0, 256.0, 256.0], "default")
    assert spec_mod.resolve_print_volume_mm({}, {"printer_preset": "bambu-lab-h3c"}) == (
        [330.0, 320.0, 325.0], "spec_preset:bambu-lab-h3c"
    )
    assert spec_mod.resolve_print_volume_mm(
        {"printer_preset": "bambu-a1-mini"}, {"printer_preset": "bambu-lab-h3c"}
    ) == ([180.0, 180.0, 180.0], "part_preset:bambu-a1-mini")
    assert spec_mod.resolve_print_volume_mm(
        {"print_volume_mm": [300.0, 300.0, 300.0], "printer_preset": "bambu-lab-h3c"}, {}
    ) == ([300.0, 300.0, 300.0], "part")


def _prepare_with_blender(tmp_path, blender):
    model = tmp_path / "model.stl"
    model.write_text("solid x\nendsolid x\n")
    return subprocess.run(
        [sys.executable, str(REPO / "scripts" / "prepare-for-h3c.py"), "--input", str(model),
         "--out-dir", str(tmp_path / "out")],
        capture_output=True, text=True, env=dict(os.environ, BLENDER_BIN=str(blender)))


@pytest.mark.parametrize("mode", [0o644, 0o755])
def test_prepare_for_h3c_exits_2_when_blender_cannot_start(tmp_path, mode):
    blender = tmp_path / "blender"
    blender.write_text("not a program")
    blender.chmod(mode)
    proc = _prepare_with_blender(tmp_path, blender)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert proc.stdout.startswith("AGENT_FAIL ") and str(blender) in proc.stdout


def test_prepare_for_h3c_finds_a_bare_name_on_the_path(tmp_path):
    (tmp_path / "bin").mkdir()
    (tmp_path / "here").mkdir()
    (tmp_path / "here" / "blender").write_text("a note")
    program = tmp_path / "bin" / "blender"
    program.write_text("#!/bin/sh\nexit 9\n")
    program.chmod(0o755)
    model = tmp_path / "model.stl"
    model.write_text("solid x\nendsolid x\n")
    proc = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "prepare-for-h3c.py"), "--input", str(model),
         "--out-dir", str(tmp_path / "out"), "--blender", "blender"],
        capture_output=True, text=True, cwd=tmp_path / "here",
        env=dict(os.environ, PATH=f"{tmp_path / 'bin'}:/usr/bin:/bin"))
    assert proc.returncode == 3 and "exit 9" in proc.stdout, proc.stdout + proc.stderr


def test_prepare_for_h3c_ignores_the_audit_of_an_earlier_run(tmp_path):
    blender = tmp_path / "blender"
    blender.write_text("#!/bin/sh\nexit 0\n")
    blender.chmod(0o755)
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "blender_audit.json").write_text(json.dumps(
        {"parts": [], "part_count": 0, "swaptek_9_tool_ok": True, "all_manifold": True, "all_fit_h3c_bed": True}))
    proc = _prepare_with_blender(tmp_path, blender)
    assert proc.returncode == 3, proc.stdout + proc.stderr


@pytest.mark.skipif(not Path(BLENDER).is_file(), reason="Blender binary not installed")
def test_prepare_for_h3c_multipart_e2e(tmp_path):
    # Create a real 2-part watertight .blend (simulating a 2-tool SwapTek assembly, 280x260x40 mm —
    # larger than X1C 256x256 but fits H3C 330x320x325!)
    blend_path = tmp_path / "h3c_twopart.blend"
    mk = (
        "import bpy; bpy.ops.wm.read_factory_settings(use_empty=True); "
        "bpy.context.scene.unit_settings.system='METRIC'; "
        "bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.02)); "
        "a=bpy.context.active_object; a.name='base_plate'; a.scale=(0.28, 0.26, 0.04); "
        "bpy.ops.object.transform_apply(scale=True); "
        "bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.05)); "
        "b=bpy.context.active_object; b.name='accent_cap'; b.scale=(0.10, 0.08, 0.02); "
        "bpy.ops.object.transform_apply(scale=True); "
        f"bpy.ops.wm.save_as_mainfile(filepath={str(blend_path)!r})"
    )
    r0 = subprocess.run([BLENDER, "--factory-startup", "-b", "--python-exit-code", "1", "--python-expr", mk],
                        capture_output=True, text=True)
    assert r0.returncode == 0, r0.stderr

    out_dir = tmp_path / "h3c_out"
    res = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "prepare-for-h3c.py"),
         "--input", str(blend_path), "--out-dir", str(out_dir),
         "--profile", "display-smooth", "--ground-z0"],
        capture_output=True, text=True,
    )
    assert res.returncode == 0, res.stdout + "\n" + res.stderr
    sentinel = [ln for ln in res.stdout.splitlines() if ln.startswith("AGENT_OK ")]
    assert sentinel, res.stdout
    plan = json.loads((out_dir / "h3c_print_plan.json").read_text(encoding="utf-8"))
    assert plan["summary"] == {
        "part_count": 2,
        "swaptek_9_tool_ok": True,
        "all_manifold": True,
        "all_fit_h3c_bed": True,
        "bambu_3mf_valid": True,
    }
    assert (out_dir / "h3c_twopart_h3c.3mf").is_file()
    assert (out_dir / "stls" / "base_plate.stl").is_file()
    assert (out_dir / "stls" / "accent_cap.stl").is_file()


@pytest.mark.skipif(not Path(BLENDER).is_file(), reason="Blender binary not installed")
def test_prepare_for_h3c_rejects_a_sheet_below_the_wall_minimum(tmp_path):
    blend_path = tmp_path / "sheet.blend"
    mk = (
        "import bpy; bpy.ops.wm.read_factory_settings(use_empty=True); "
        "bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.00015)); "
        "a=bpy.context.active_object; a.name='sheet'; a.scale=(0.04, 0.04, 0.0003); "
        "bpy.ops.object.transform_apply(scale=True); "
        f"bpy.ops.wm.save_as_mainfile(filepath={str(blend_path)!r})"
    )
    r0 = subprocess.run([BLENDER, "--factory-startup", "-b", "--python-exit-code", "1", "--python-expr", mk],
                        capture_output=True, text=True)
    assert r0.returncode == 0, r0.stderr

    def prepare(name, *extra):
        out_dir = tmp_path / name
        res = subprocess.run(
            [sys.executable, str(REPO / "scripts" / "prepare-for-h3c.py"),
             "--input", str(blend_path), "--out-dir", str(out_dir), *extra],
            capture_output=True, text=True,
        )
        return res, json.loads((out_dir / "h3c_print_plan.json").read_text(encoding="utf-8"))

    res, plan = prepare("default")
    assert res.returncode == 1, res.stdout + "\n" + res.stderr
    line = [ln for ln in res.stdout.splitlines() if ln.startswith("AGENT_FAIL ")][-1]
    assert json.loads(line.split(" ", 1)[1])["failed_parts"] == {"sheet": ["wall_thickness_screen"]}
    assert plan["parts"][0]["min_wall_mm_measured"] == pytest.approx(0.3, abs=0.02)

    res, plan = prepare("allowed", "--min-wall-mm", "0.2")
    assert res.returncode == 0, res.stdout + "\n" + res.stderr
    assert plan["failed_parts"] == {}
