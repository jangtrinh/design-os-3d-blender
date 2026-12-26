"""The plugin manifests and the landing page say what the package and the page say."""
import html
import importlib.util
import json
import re
import shutil
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("self_check", REPO / "scripts" / "self_check.py")
self_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(self_check)

VERSIONED = [
    ".claude-plugin/plugin.json",
    ".codex-plugin/plugin.json",
    ".factory-plugin/plugin.json",
    "server.json",
    "src/design_os_3d_blender_mcp/__init__.py",
]


def test_every_manifest_carries_the_package_version():
    assert self_check.version_issues(REPO) == []


@pytest.mark.parametrize("stale", VERSIONED)
def test_a_manifest_with_another_version_is_named(tmp_path, stale):
    for rel in ["pyproject.toml", *VERSIONED]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, tmp_path / rel)
    path = tmp_path / stale
    path.write_text(re.sub(r'(version(?:"|__)\s*[:=]\s*")[^"]+', r"\g<1>9.9.9", path.read_text(encoding="utf-8"), count=1),
                    encoding="utf-8")
    issues = [issue for issue in self_check.version_issues(tmp_path) if "9.9.9" in issue]
    assert len(issues) == 1 and stale in issues[0]


def test_a_stale_package_entry_or_a_compact_manifest_is_read(tmp_path):
    for rel in ["pyproject.toml", *VERSIONED]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, tmp_path / rel)
    path = tmp_path / ".claude-plugin/plugin.json"
    path.write_text(json.dumps(json.loads(path.read_text(encoding="utf-8"))), encoding="utf-8")
    assert self_check.version_issues(tmp_path) == []
    path = tmp_path / "server.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["packages"] = [{"version": "9.9.9"}]
    path.write_text(json.dumps(data), encoding="utf-8")
    assert len(self_check.version_issues(tmp_path)) == 1
    for broken in ("{bad", '{"packages": null}'):
        path.write_text(broken, encoding="utf-8")
        assert len(self_check.version_issues(tmp_path)) == 1


def _squash(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()


@pytest.mark.parametrize("page", [p for p in (REPO / "docs/index.html", REPO / "docs/vi/index.html") if p.is_file()],
                         ids=lambda p: str(p.relative_to(REPO)))
def test_structured_faq_is_visible_on_the_page(page):
    source = page.read_text(encoding="utf-8")
    visible = _squash(re.sub(r"<(script|style)\b.*?</\1>", " ", source, flags=re.S))
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', source, re.S):
        data = json.loads(block)
        for node in data.get("@graph", [data]):
            for item in node.get("mainEntity", []) if node.get("@type") == "FAQPage" else []:
                assert _squash(item["name"]) in visible
                assert _squash(item["acceptedAnswer"]["text"]) in visible
