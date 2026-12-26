# Changelog (`design-os-3d-blender`)

All notable changes to `design-os-3d-blender` are documented in this file.

## [Unreleased]

## [0.2.0] - 2026-12-26

The first release after 0.1.0. It also contains everything listed under 1.0.0 below.

### Fixed
- `scripts/sanitize-delivery-assets.py` cuts metadata out of JPEG and WebP files instead of saving them again, so no pixel changes. It also handles IPTC blocks and no longer needs Pillow. It names what it cannot clean, leaves that file untouched and exits 1: a host path outside the repo, broken JSON, a damaged image, more data behind the picture, or a photo that depends on its Exif rotation. Before, these passed as clean. JSON files keep their formatting.
- `scripts/check-sequence-continuity.py` compares each frame with the last readable one. One unreadable frame used to hide later jumps, and two stopped the check with an error.
- MCP tool `validate_part_spec` answers a list, a text part or a wrong number with an error instead of crashing, and rejects a tolerance, wall or dimension that is not above 0. In a checkout it also runs the production gate's validator. The answer gains `checked_by`.
- MCP tool `blender_runtime_status` names a `BLENDER_BIN` that it could not use.
- `scripts/production-gate.py`, `scripts/prepare-for-h3c.py` and the boilerplate runner exit 2 when `BLENDER_BIN` is not a program. Before, they exited 1, the code for a failed part. A gate run that writes no report no longer prints the counts of an earlier one, and `prepare-for-h3c.py` no longer reads the audit of an earlier run.
- The Claude Code, Codex and Factory plugin manifests carry the package version. They said 1.0.0. `scripts/self_check.py` fails when they differ.
- The README says which of the seven H3C products pass the current gate: two pass, five fail. The landing page no longer carries FAQ markup without a visible FAQ.

### Changed
- Production gate 1.2.0: a spec field that only differs from a real one by case, separators, a plural `s` or a unit suffix (`min_wall` for `min_wall_mm`) exits 2 instead of silently dropping its check. Other extra fields stay allowed and are listed in `coverage.unchecked`. `signed_volume_positive` also fails when one body of a multi-shell part is inside out; the wall of a sealed cavity still passes. The report gains `inside_out_shells`.
- `scripts/headless-run.sh`: a run that ends without a sentinel exits 3 instead of returning Blender's own code, and a payload that prints `AGENT_FAIL` by hand is reported as failed. `HEADLESS_RAW=1` keeps the old fallback.
- `scripts/prepare-for-h3c.py`: a part that fails its wall screen now makes the run exit 1. The plan gains `failed_parts` and a real `min_wall_mm_measured`.
- MCP tool `execute_blender_pass` runs the payload through the headless launcher and reads the verdict line, so a pass that succeeds is reported as `ok`. Before, it always reported `fail`. A `blend_path` that does not exist is now an error instead of being ignored.
- The shipped skill, the cookbook and the contributing guide now point to the geometry gate and the test suite instead of repeating the file check.
- Production gate 1.1.0: a declared `boss`/`slot` feature that the gate cannot measure now FAILS (`feature_<id>_measured`) instead of being skipped; the ways out are probes or an owner `waiver` on the feature. New feature type `probe` and optional `void_points_mm` / `solid_points_mm` / `wall_at` fields on any feature measure cutouts by ray parity and wall-thickness rays (`scripts/production_gate/feature_probes.py`). New check status `waived`, a top-level `waivers` list in the report and in the coverage audit, and `WAIVED` lines in the run summary. Idea credit only (no code copied): pzfreo/build123d-mcp `material_at_point` / `wall_thickness_at` (Apache-2.0). Not changed: the `fastener_table` skip for sizes missing from the tables, and hole measurement.
- Production gate 1.1.0, print-pose gating: `bed_fit_com_stability`, `bed_fit_slender_orientation` and `floating_cantilever` assume the modelled pose is the print pose (Z up), so they fail a part only when its resolved `printer_preset` opts in (`bambu-lab-h3c`). With no preset, a bare `print_volume_mm`, or a preset that does not opt in, they still run and record their measurements as `info` ("not gating: no print-pose preset declared"). The opt-in is a property of the preset table in `spec.py`. The schema gains `allow_slender_upright`. A watch-winder print scene that passed 1.0.2 passes again.
- Production gate 1.1.0, paths and guards: the STL manifest `file` is relative to the export directory, identical on a first run and a rerun and independent of the working directory. `--audit-report` refuses an output that is not `.json` or is one of the gate's own files and writes through a unique temp file. `scripts/gate-manifest.py` refuses to write while a pinned file has uncommitted changes.
- Production gate 1.1.0, probe hardening: every probe coordinate, direction, limit and `probe_surface_tol_mm` must be a finite number (NaN, Infinity and `1e999` are rejected at load, and a probe that still carries one fails its own check; zero-length `dir` and `min_mm` above `max_mm` are invalid). A probe-measured feature (anything but a hole) needs at least one `solid_points_mm` or `wall_at` entry, otherwise `feature_<id>_solid_anchor` fails with "void-only probe set". `wall_at` gains `entry_max_mm` (default 5.0): a first hit farther than that fails "no wall within entry_max_mm" and the entry distance is recorded. The coverage audit takes the waived set from the spec: a spec-waived feature must read `waived` (an edited `pass` is rejected) and the report's `waivers` list must match the spec. An unknown `printer_preset` is a hard spec error everywhere it is resolved, and the report's `coverage.unchecked` lists "print-pose checks not gating" when no print-pose preset is declared. A `wall_at` line now needs to start within `entry_max_mm` of the wall.
- Production gate 1.0.3: merged the drifted studio copy (floating-cantilever, slender-orientation and COM-stability checks, repo-relative report paths); package is path-agnostic so the same files run in another repo. Added `scripts/gate-manifest.py` + `GATE_MANIFEST.json` to pin the shipped files, and tracked `scripts/fit_check.py`. `--overwrite-audit-report` opts in to replacing an existing audit output.

## [1.0.0] - 2026-10-14

This number was used only in the plugin manifests. It was never tagged or packaged.

### Added
- Standardized **AI-Ready Repository Delivery Package** (`.claude-plugin`, `.codex-plugin`, `.agents/plugins`, `.factory-plugin`).
- Added `/doctor` diagnostic command (`commands/doctor.md`, `prompts/doctor.md`) and offline `scripts/self_check.py`.
- Added 12-Section Editorial `README.md`, `PRIVACY.md`, `docs/cookbook.md`, and 13-engine `DESIGN:OS` ecosystem cross-links.
