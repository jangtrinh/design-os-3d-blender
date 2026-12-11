# Changelog (`design-os-3d-blender`)

All notable changes to `design-os-3d-blender` are documented in this file.

## [Unreleased]

### Changed
- Production gate 1.1.0: a declared `boss`/`slot` feature that the gate cannot measure now FAILS (`feature_<id>_measured`) instead of being skipped; the ways out are probes or an owner `waiver` on the feature. New feature type `probe` and optional `void_points_mm` / `solid_points_mm` / `wall_at` fields on any feature measure cutouts by ray parity and wall-thickness rays (`scripts/production_gate/feature_probes.py`). New check status `waived`, a top-level `waivers` list in the report and in the coverage audit, and `WAIVED` lines in the run summary. Idea credit only (no code copied): pzfreo/build123d-mcp `material_at_point` / `wall_thickness_at` (Apache-2.0). Not changed: the `fastener_table` skip for sizes missing from the tables, and hole measurement.
- Production gate 1.0.3: merged the drifted studio copy (floating-cantilever, slender-orientation and COM-stability checks, repo-relative report paths); package is path-agnostic so the same files run in another repo. Added `scripts/gate-manifest.py` + `GATE_MANIFEST.json` to pin the shipped files, and tracked `scripts/fit_check.py`. `--overwrite-audit-report` opts in to replacing an existing audit output.

## [1.0.0] - 2026-10-14

### Added
- Standardized **AI-Ready Repository Delivery Package** (`.claude-plugin`, `.codex-plugin`, `.agents/plugins`, `.factory-plugin`).
- Added `/doctor` diagnostic command (`commands/doctor.md`, `prompts/doctor.md`) and offline `scripts/self_check.py`.
- Added 12-Section Editorial `README.md`, `PRIVACY.md`, `docs/cookbook.md`, and 13-engine `DESIGN:OS` ecosystem cross-links.
