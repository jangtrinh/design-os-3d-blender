#!/usr/bin/env python3
"""self_check.py — Deterministic offline self-check for design-os-3d-blender."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_JSON = (
    ".claude-plugin/marketplace.json",
    ".codex-plugin/plugin.json",
    ".agents/plugins/marketplace.json",
    ".factory-plugin/plugin.json",
    ".factory-plugin/marketplace.json",
)

REQUIRED_FILES = (
    "README.md",
    "LICENSE",
    "PRIVACY.md",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "CHANGELOG.md",
    "llms.txt",
    "docs/cookbook.md",
    "commands/doctor.md",
    "prompts/doctor.md",
)

VERSIONED_FILES = (
    ".claude-plugin/plugin.json",
    ".codex-plugin/plugin.json",
    ".factory-plugin/plugin.json",
    "server.json",
    "src/design_os_3d_blender_mcp/__init__.py",
)


def version_issues(root: Path) -> list[str]:
    """Name each file whose version differs from the package version in pyproject.toml."""
    def versions(rel: str) -> list[str | None]:
        path = root / rel
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        if text and path.suffix == ".json":
            try:
                data = json.loads(text)
            except ValueError:
                return [None]
            return [data.get("version"), *(p["version"] for p in data.get("packages") or [] if "version" in p)]
        match = re.search(r"""^(?:version|__version__)\s*=\s*["']([^"']+)""", text, re.M)
        return [match.group(1) if match else None]

    package = versions("pyproject.toml")[0]
    return [f"version in {rel} is {found}, the package is {package}"
            for rel in VERSIONED_FILES for found in versions(rel) if found != package or package is None]


def main() -> int:
    issues: list[str] = version_issues(ROOT)
    for rel in REQUIRED_JSON:
        p = ROOT / rel
        if not p.is_file():
            issues.append(f"missing JSON manifest: {rel}")
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                issues.append(f"manifest is not a JSON object: {rel}")
        except Exception as exc:
            issues.append(f"invalid JSON in {rel}: {exc}")

    for rel in REQUIRED_FILES:
        p = ROOT / rel
        if not p.is_file() or p.stat().st_size == 0:
            issues.append(f"missing or empty required file: {rel}")

    skills = list((ROOT / "skills").glob("*/SKILL.md")) if (ROOT / "skills").is_dir() else []
    if not skills:
        issues.append("missing skills/<slug>/SKILL.md")

    if issues:
        for item in issues:
            print(f"FAIL: {item}", file=sys.stderr)
        return 1

    print("ok: design-os-3d-blender self-check passed (design-os-3d-blender)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
