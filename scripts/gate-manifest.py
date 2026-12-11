#!/usr/bin/env python3
"""Write or verify the manifest that pins the shipped gate files.

    python3 scripts/gate-manifest.py [--commit SHA]   write GATE_MANIFEST.json
    python3 scripts/gate-manifest.py --check          exit 1 when it is stale

The manifest lists the sha256 of every file other repos copy from here: the
gate package, the build-spec schema, the gate entry script and the fit kernel.
Consumers (see tooling/sync-part-gate.py in the studio) verify their copies
against it.

Writing refuses (exit 1) while any pinned file has uncommitted changes, so
generator_commit always names a commit that contains the pinned bytes. Commit
first, then write the manifest, then commit the manifest.

generator_commit records the commit the files were generated from (HEAD, or
--commit). The manifest cannot name the commit that contains it, so --check
compares only checker_version and the file hashes, never generator_commit.

Exit codes: 0 ok, 1 stale or missing manifest (--check) or uncommitted pinned
files (write), 2 input error.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

PACKAGE_DIR = "scripts/production_gate"
MANIFEST_PATH = PACKAGE_DIR + "/GATE_MANIFEST.json"
EXTRA_FILES = (
    "specs/build-spec.schema.json",
    "scripts/production-gate.py",
    "scripts/fit_check.py",
)
VERSION_RE = re.compile(r'^CHECKER_VERSION\s*=\s*"([^"]+)"', re.MULTILINE)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tracked_files(root: Path) -> list[str]:
    package = sorted(p.relative_to(root).as_posix() for p in (root / PACKAGE_DIR).glob("*.py"))
    if not package:
        raise ValueError("no gate package files under %s" % (root / PACKAGE_DIR))
    return package + list(EXTRA_FILES)


def checker_version(root: Path) -> str:
    match = VERSION_RE.search((root / PACKAGE_DIR / "__init__.py").read_text(encoding="utf-8"))
    if not match:
        raise ValueError("CHECKER_VERSION not found in %s/__init__.py" % PACKAGE_DIR)
    return match.group(1)


def build_files(root: Path) -> dict[str, str]:
    files = {}
    for rel in tracked_files(root):
        path = root / rel
        if not path.is_file():
            raise ValueError("gate file missing: %s" % rel)
        files[rel] = sha256_file(path)
    return files


def head_commit(root: Path) -> str:
    proc = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=False)
    sha = proc.stdout.strip()
    if proc.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("cannot read HEAD (pass --commit SHA): %s" % proc.stderr.strip())
    return sha


def uncommitted_files(root: Path, rels: list[str]) -> list[str] | None:
    """Pinned files git reports as modified, staged or untracked; None when root is not a git work tree."""
    proc = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--untracked-files=all", "--"] + rels,
                          capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return None
    return [line[3:] for line in proc.stdout.splitlines() if line.strip()]


def render(manifest: dict) -> str:
    return json.dumps(manifest, indent=2, sort_keys=True) + "\n"


def stale_reasons(root: Path) -> list[str]:
    path = root / MANIFEST_PATH
    if not path.is_file():
        return ["missing %s" % MANIFEST_PATH]
    try:
        pinned = json.loads(path.read_text(encoding="utf-8"))
        pinned_files = pinned["files"]
        pinned_version = pinned["checker_version"]
    except (ValueError, KeyError, TypeError) as exc:
        return ["unreadable %s: %s" % (MANIFEST_PATH, exc)]
    reasons = []
    if pinned_version != checker_version(root):
        reasons.append("checker_version %s != %s" % (pinned_version, checker_version(root)))
    current = build_files(root)
    for rel in sorted(set(current) | set(pinned_files)):
        if rel not in pinned_files:
            reasons.append("not pinned: %s" % rel)
        elif rel not in current:
            reasons.append("pinned but missing: %s" % rel)
        elif current[rel] != pinned_files[rel]:
            reasons.append("changed since manifest: %s" % rel)
    return reasons


def main(argv=None) -> int:
    default_root = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="exit 1 when the manifest is stale")
    ap.add_argument("--commit", default=None, help="generator_commit to record (default: git HEAD)")
    ap.add_argument("--root", default=str(default_root), help="generator repo root (default: this repo)")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        if args.check:
            reasons = stale_reasons(root)
            for reason in reasons:
                print("GATE_MANIFEST_STALE " + reason)
            if reasons:
                return 1
            print("GATE_MANIFEST_OK " + checker_version(root))
            return 0
        files = build_files(root)
        dirty = uncommitted_files(root, list(files))
        if dirty:
            for rel in dirty:
                print("GATE_MANIFEST_DIRTY uncommitted pinned file: " + rel)
            print("commit these files first, then write the manifest", file=sys.stderr)
            return 1
        if dirty is None and not args.commit:
            raise ValueError("%s is not a git work tree (pass --commit SHA)" % root)
        commit = args.commit or head_commit(root)
        if not re.fullmatch(r"[0-9a-f]{7,40}", commit):
            raise ValueError("--commit must be a hex git sha")
        manifest = {"checker_version": checker_version(root), "generator_commit": commit,
                    "files": files}
        (root / MANIFEST_PATH).write_text(render(manifest), encoding="utf-8")
        print("wrote %s (%d files, version %s, commit %s)"
              % (MANIFEST_PATH, len(manifest["files"]), manifest["checker_version"], commit[:12]))
        return 0
    except (ValueError, OSError) as exc:
        print("GATE_MANIFEST_ERROR %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
