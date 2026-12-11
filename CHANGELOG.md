# Changelog (`design-os-3d-blender`)

All notable changes to `design-os-3d-blender` are documented in this file.

## [Unreleased]

### Changed
- Production gate 1.1.0: a declared `boss`/`slot` feature that the gate cannot measure now FAILS (`feature_<id>_measured`) instead of being skipped; the ways out are probes or an owner `waiver` on the feature. New feature type `probe` and optional `void_points_mm` / `solid_points_mm` / `wall_at` fields on any feature measure cutouts by ray parity and wall-thickness rays (`scripts/production_gate/feature_probes.py`). New check status `waived`, a top-level `waivers` list in the report and in the coverage audit, and `WAIVED` lines in the run summary. Idea credit only (no code copied): pzfreo/build123d-mcp `material_at_point` / `wall_thickness_at` (Apache-2.0). Not changed: the `fastener_table` skip for sizes missing from the tables, and hole measurement.
- Production gate 1.1.0, print-pose gating: `bed_fit_com_stability`, `bed_fit_slender_orientation` and `floating_cantilever` assume the modelled pose is the print pose (Z up), so they fail a part only when its resolved `printer_preset` opts in (`bambu-lab-h3c`). With no preset, a bare `print_volume_mm`, or a preset that does not opt in, they still run and record their measurements as `info` ("not gating: no print-pose preset declared"). The opt-in is a property of the preset table in `spec.py`. The schema gains `allow_slender_upright`. A watch-winder print scene that passed 1.0.2 passes again.
- Production gate 1.1.0, paths and guards: the STL manifest `file` is relative to the export directory, identical on a first run and a rerun and independent of the working directory. `--audit-report` refuses an output that is not `.json` or is one of the gate's own files and writes through a unique temp file. `scripts/gate-manifest.py` refuses to write while a pinned file has uncommitted changes.
- Production gate 1.1.0, probe hardening: every probe coordinate, direction, limit and `probe_surface_tol_mm` must be a finite number (NaN, Infinity and `1e999` are rejected at load, and a probe that still carries one fails its own check; zero-length `dir` and `min_mm` above `max_mm` are invalid). A probe-measured feature (anything but a hole) needs at least one `solid_points_mm` or `wall_at` entry, otherwise `feature_<id>_solid_anchor` fails with "void-only probe set". `wall_at` gains `entry_max_mm` (default 5.0): a first hit farther than that fails "no wall within entry_max_mm" and the entry distance is recorded. The coverage audit takes the waived set from the spec: a spec-waived feature must read `waived` (an edited `pass` is rejected) and the report's `waivers` list must match the spec. An unknown `printer_preset` is a hard spec error everywhere it is resolved, and the report's `coverage.unchecked` lists "print-pose checks not gating" when no print-pose preset is declared. A `wall_at` line now needs to start within `entry_max_mm` of the wall.
- Production gate 1.0.3: merged the drifted studio copy (floating-cantilever, slender-orientation and COM-stability checks, repo-relative report paths); package is path-agnostic so the same files run in another repo. Added `scripts/gate-manifest.py` + `GATE_MANIFEST.json` to pin the shipped files, and tracked `scripts/fit_check.py`. `--overwrite-audit-report` opts in to replacing an existing audit output.

## [1.0.0] - 2026-10-14

### Added
- Standardized **AI-Ready Repository Delivery Package** (`.claude-plugin`, `.codex-plugin`, `.agents/plugins`, `.factory-plugin`).
- Added `/doctor` diagnostic command (`commands/doctor.md`, `prompts/doctor.md`) and offline `scripts/self_check.py`.
- Added 12-Section Editorial `README.md`, `PRIVACY.md`, `docs/cookbook.md`, and 13-engine `DESIGN:OS` ecosystem cross-links.
