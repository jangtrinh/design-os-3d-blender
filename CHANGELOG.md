# Changelog (`design-os-3d-blender`)

All notable changes to `design-os-3d-blender` are documented in this file.

## [Unreleased]

### Changed
- Production gate 1.0.3: merged the drifted studio copy (floating-cantilever, slender-orientation and COM-stability checks, repo-relative report paths); package is path-agnostic so the same files run in another repo. Added `scripts/gate-manifest.py` + `GATE_MANIFEST.json` to pin the shipped files, and tracked `scripts/fit_check.py`. `--overwrite-audit-report` opts in to replacing an existing audit output.

## [1.0.0] - 2026-10-14

### Added
- Standardized **AI-Ready Repository Delivery Package** (`.claude-plugin`, `.codex-plugin`, `.agents/plugins`, `.factory-plugin`).
- Added `/doctor` diagnostic command (`commands/doctor.md`, `prompts/doctor.md`) and offline `scripts/self_check.py`.
- Added 12-Section Editorial `README.md`, `PRIVACY.md`, `docs/cookbook.md`, and 13-engine `DESIGN:OS` ecosystem cross-links.
