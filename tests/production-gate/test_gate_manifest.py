"""The committed GATE_MANIFEST.json must pin the gate files exactly as shipped."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "gate-manifest.py"
MANIFEST = "scripts/production_gate/GATE_MANIFEST.json"


def run(root, *extra):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), "--root", str(root), *extra],
                          capture_output=True, text=True)


def copy_tree(dest):
    for rel in json.loads((ROOT / MANIFEST).read_text())["files"] | {MANIFEST: ""}:
        target = Path(dest) / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, target)


class GateManifestTest(unittest.TestCase):
    def test_committed_manifest_matches_files(self):
        proc = run(ROOT, "--check")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_manifest_lists_every_gate_file_and_the_fit_kernel(self):
        manifest = json.loads((ROOT / MANIFEST).read_text())
        files = set(manifest["files"])
        package = {p.relative_to(ROOT).as_posix() for p in (ROOT / "scripts/production_gate").glob("*.py")}
        self.assertTrue(package <= files)
        for rel in ("specs/build-spec.schema.json", "scripts/production-gate.py", "scripts/fit_check.py"):
            self.assertIn(rel, files)
        self.assertRegex(manifest["generator_commit"], r"^[0-9a-f]{40}$")

    def test_check_detects_modified_and_missing_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy_tree(tmp)
            self.assertEqual(run(tmp, "--check").returncode, 0)
            with open(Path(tmp) / "scripts/fit_check.py", "a") as fh:
                fh.write("\n")
            proc = run(tmp, "--check")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("scripts/fit_check.py", proc.stdout)
            (Path(tmp) / "scripts/production_gate/bed_fit.py").unlink()
            proc = run(tmp, "--check")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("bed_fit.py", proc.stdout)

    def test_write_then_check_round_trips(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy_tree(tmp)
            (Path(tmp) / MANIFEST).unlink()
            self.assertEqual(run(tmp, "--check").returncode, 1)
            self.assertEqual(run(tmp, "--commit", "a" * 40).returncode, 0)
            self.assertEqual(run(tmp, "--check").returncode, 0)

    def test_write_refuses_uncommitted_pinned_files(self):
        def git(tmp, *args):
            return subprocess.run(
                ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-C", tmp, *args],
                capture_output=True, text=True, check=True).stdout.strip()

        with tempfile.TemporaryDirectory() as tmp:
            copy_tree(tmp)
            git(tmp, "init", "-q")
            git(tmp, "add", "-A")
            git(tmp, "commit", "-q", "-m", "gate files")
            target = Path(tmp) / "scripts/production_gate/bed_fit.py"
            with open(target, "a") as fh:
                fh.write("\n# edited\n")
            before = (Path(tmp) / MANIFEST).read_bytes()
            proc = run(tmp)
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            self.assertIn("scripts/production_gate/bed_fit.py", proc.stdout)
            self.assertEqual((Path(tmp) / MANIFEST).read_bytes(), before)
            fresh = Path(tmp) / "scripts/production_gate/new_module.py"
            fresh.write_text("X = 1\n")
            proc = run(tmp)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("new_module.py", proc.stdout)
            git(tmp, "add", "-A")
            git(tmp, "commit", "-q", "-m", "edit")
            proc = run(tmp)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            written = json.loads((Path(tmp) / MANIFEST).read_text())
            self.assertEqual(written["generator_commit"], git(tmp, "rev-parse", "HEAD"))
            self.assertIn("scripts/production_gate/new_module.py", written["files"])


if __name__ == "__main__":
    unittest.main()
