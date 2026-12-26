"""The commands a reader copies from the shipped docs must exist and do the job named."""
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKILL = "skills/design-os-3d-blender/SKILL.md"
DOCS = (SKILL, "docs/cookbook.md", "CONTRIBUTING.md")


def commands(doc):
    text = (ROOT / doc).read_text(encoding="utf-8")
    blocks = "\n".join(re.findall(r"```bash\n(.*?)```", text, re.S)).replace("\\\n", " ")
    return [" ".join(line.split()) for line in blocks.splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


@pytest.mark.parametrize("doc", DOCS)
def test_each_command_is_real_and_listed_once(doc):
    found = commands(doc)
    assert found
    assert len(found) == len(set(found)), found
    for command in found:
        match = re.match(r"(python3|bash) (scripts/\S+)(.*)", command)
        if not match:
            continue
        runner, script, rest = match.groups()
        assert (ROOT / script).is_file(), script
        flags = re.findall(r"(?<!\S)--[a-z][\w-]*", rest.split(" -- ")[0])
        if flags:
            launcher = sys.executable if runner == "python3" else runner
            shown = subprocess.run([launcher, str(ROOT / script), "--help"],
                                   capture_output=True, text=True, timeout=60)
            assert shown.returncode == 0, shown.stderr
            assert set(flags) <= set(re.findall(r"--[a-z][\w-]*", shown.stdout)), command


def test_skill_sends_a_part_through_the_launcher_and_the_geometry_gate():
    scripts = {word for command in commands(SKILL) for word in command.split()
               if word.startswith("scripts/")}
    assert {"scripts/headless-run.sh", "scripts/production-gate.py"} <= scripts


def test_contributing_names_the_test_suite():
    assert any("pytest" in command for command in commands("CONTRIBUTING.md"))
