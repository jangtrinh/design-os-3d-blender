"""The boilerplate runner says when BLENDER_BIN cannot start; it does not end in a traceback."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

RUNNER = Path(__file__).resolve().parents[2] / "scripts" / "boilerplates" / "run_all_boilerplate_tests.py"


@pytest.mark.parametrize("mode", [0o644, 0o755])
def test_a_blender_that_cannot_start_exits_2(tmp_path, mode):
    blender = tmp_path / "blender"
    blender.write_text("not a program")
    blender.chmod(mode)
    proc = subprocess.run([sys.executable, str(RUNNER), "--only", "bp_studio_catalogue_render.py"],
                          capture_output=True, text=True, env=dict(os.environ, BLENDER_BIN=str(blender)))
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert str(blender) in proc.stderr and "Traceback" not in proc.stderr
