# Build specs and the production gate

A build spec is the **contract you write before you model the detail**. It says
what the physical part must measure. `scripts/production-gate.py` then reads a
`.blend` and answers one question with an exit code: *does this geometry satisfy
that contract?*

The spec exists to stop the failure this repository has already paid for: a
scene that looks right, is committed, and only later turns out to be the wrong
size, unprintable, or missing a hole. Media that "looks right" is not acceptance.

## Version and sync

The gate (`scripts/production_gate/`, `scripts/production-gate.py`, this schema, `scripts/fit_check.py`) is the single source; other repos hold verified copies pinned by `scripts/production_gate/GATE_MANIFEST.json` (sha256 per file, `checker_version`).
`generator_commit` is the HEAD the manifest was generated from (never the commit that contains it), so `python3 scripts/gate-manifest.py --check` compares only `checker_version` and file hashes; rerun `python3 scripts/gate-manifest.py` after any edit to those files.

## Read this first: what a PASS is, and is not

A green gate is **digital evidence about the checks actually run**. It is not
manufacturing approval. Topology and declared dimensions are checked; unlisted
features are not. Wall and overhang settings can be omitted for partial diagnostic
work, and STL roundtrip runs only when `--export-dir` is supplied. Read the per-part
results and coverage before claiming any of those outcomes.

It proves **nothing** about:

- load capacity, stiffness, or fatigue — no FEA, no coupon, no test rig;
- print success — no slicer is run; supports, adhesion, warping, bridging and
  per-printer shrinkage are all outside the gate;
- assembly fit — no mating part is checked for interference or clearance;
- thermal behaviour, creep, chemical resistance, surface finish;
- whether a real screw or heat-set insert actually goes in.

Every report repeats this in `exclusions[]`, and every unmeasured thing is
listed in `coverage.unchecked[]`. If a claim is not in `coverage.checked[]`, the
gate did not make it.

## Writing a spec

1. Write the spec **before** detailing. Start from
   `specs/examples/bracket-m3.spec.json`.
2. `units` must be `"mm"`. Every number in the file is millimetres.
3. Every part needs `id`, `object` (the exact Blender object name),
   `target_dims_mm` and `tol_mm`. A part with no target dimensions is a broken
   contract and the gate refuses to run (exit 2), on purpose: it will not
   pretend to gate a part nobody dimensioned.
4. Declare the printability envelope you actually care about: `min_wall_mm`,
   `orientation_up`, `max_overhang_deg`, and — if you want the overhang figure
   to be a gate rather than a note — `max_overhang_area_pct`.
5. List every bore that matters under `features`. **A feature you do not list is
   not measured, and a feature you list that the gate cannot measure FAILS** (see
   "Pockets, slots and bays: probes and waivers"). Give `fastener` when the
   diameter comes from a standard; the gate then also checks the declared
   diameter against the published table and prints the `table_source` it used.
6. Put the trials you still owe in `physical_evidence`, and any load case in
   `load_cases`. The gate never evaluates them; it copies them into
   `exclusions[]` so the gap stays visible in the record.
7. Name non-negotiable checks in `required_checks`. If a name never runs anywhere,
   the gate fails. This field is aggregated across parts; it does not require that
   every part ran that check. Use the explicit audit below for per-part recorded coverage.

When a real field is absent and another name differs from it only by case, separators,
a plural `s` or a unit suffix, the gate exits 2 (`min_wall` for `min_wall_mm`), because
the check behind it would otherwise be skipped. Any other extra field is allowed and listed in
`coverage.unchecked[]`. Names starting with `$` are left alone.

The generic schema intentionally supports partial diagnostics and does not require
`min_wall_mm`. For the project's print/both completion procedure, every applicable
production part must nevertheless have an independently authored positive wall
limit and an actual passing `wall_thickness_screen` result. The same per-part
review applies to required features and exports. Removing a requirement to bypass
a failure is not an acceptable diagnostic or release procedure. A waiver for a
stage remains visible and does not remove physical manufacturing requirements.

The field-by-field contract is `specs/build-spec.schema.json`; it is the single
source of truth and `scripts/production_gate/spec.py` validates against it.

## Pockets, slots and bays: probes and waivers

Only `"type": "hole"` has a recogniser. A `boss`, a `slot` or a `probe` feature is
measured by **probes you author from the design**, never read off the mesh:

| Field | Each entry must be | Check name |
|---|---|---|
| `void_points_mm` | `[x, y, z]` OUTSIDE the solid | `feature_<id>_void[i]` |
| `solid_points_mm` | `[x, y, z]` INSIDE the solid | `feature_<id>_solid[i]` |
| `wall_at` | `{"from_mm": [x,y,z], "dir": [dx,dy,dz], "min_mm": n, "max_mm": n, "entry_max_mm": n}`: `from_mm` in void; thickness = distance between the first surface hit (entering) and the next hit (leaving) must lie in `[min_mm, max_mm]` (`min_mm` <= `max_mm`); the first hit must lie within `entry_max_mm` of `from_mm` (default 5.0), otherwise the line fails "no wall within entry_max_mm" because it would be measuring another wall; no hit fails | `feature_<id>_wall[i]` |

- **Frame and units:** the same as `center_mm` of a hole: the scene's world space
  after modifiers and `matrix_world`, in millimetres (1 Blender unit = 1 m).
- Probe fields are optional on any feature. A `hole` keeps its own measurement and
  the probes are extra checks. A feature of type `"probe"` (for a pocket or bay that is
  not a hole/boss/slot) needs `id` and at least one probe field; `axis`, `center_mm`,
  `diameter_mm`, `tol_mm` are not needed there. `hole`, `boss` and `slot` keep their
  required fields.
- **Finite numbers only.** Every probe coordinate, direction, limit and
  `probe_surface_tol_mm` must be a finite number. NaN and Infinity (also `1e999`) are
  rejected when the spec is loaded (exit 2), and a probe that still carries one fails
  its own check instead of passing as empty space. A `dir` of zero length is invalid.
- **Anchor to material.** A feature measured by probes (anything but a hole) needs at
  least one `solid_points_mm` entry or one `wall_at` entry. Void points alone are
  satisfied by space anywhere, also outside the part, so a void-only set fails the
  check `feature_<id>_solid_anchor` ("void-only probe set: add a solid point just
  outside the opening or a wall_at line"). Put a solid point 0.10 mm outside the
  opening on each side you care about. The coverage audit requires this check to pass.
- Each check carries the point and the measured value (`inside_solid`,
  `surface_distance_mm`, `thickness_mm`, and for `wall_at` also `entry_distance_mm`). `probe_surface_tol_mm` (default 0.05) is
  the distance under which a point is declared "on the surface, move it" and fails:
  put points at least that far inside the opening, e.g. 0.10 mm inset from the
  nominal corner of the cutout.
- Inside/outside is decided by ray parity along five fixed non-axis-aligned
  directions with a majority vote. If the part mesh is not a closed solid every probe
  fails with that reason.
- **No probe and no waiver = FAIL.** The check `feature_<id>_measured` fails and names
  both ways out. There is no silent skip for a declared feature.
- **Waiver:** on the feature, `"waiver": {"time": "<ISO date/time>", "owner_words":
  "<verbatim owner sentence>"}`. Both must be non-empty strings, otherwise the
  feature fails. A waived feature gets status `waived`: it does not fail the gate, it
  is never a pass, it is listed under the report's top-level `waivers` and printed in
  the run summary, and the coverage audit lists it under `waivers` too. Probes take
  precedence: a feature with probes is measured and its waiver ignored. The same words
  belong in `state.md` as `GATE WAIVED <time> "<owner words>"` (AGENTS.md).
- A probe proves the listed points and lines only. It does not prove the space between
  them, printed shrinkage, or that a real connector fits.

Worked example (`specs/examples/cutout-probe.spec.json`): a 16.5 x 9.0 mm USB-C
pass-through centred on the origin of a 10 mm thick block, with the four corner void
points inset 0.10 mm, solid points just outside the long walls, and a 2.0 mm wall
between the opening and the next bay:

```json
{"id": "usbc", "type": "slot", "axis": "z", "center_mm": [0, 0, 0], "diameter_mm": 9.0, "tol_mm": 0.1,
 "void_points_mm": [[8.15, 4.4, 0], [-8.15, 4.4, 0], [8.15, -4.4, 0], [-8.15, -4.4, 0], [0, 0, 0]],
 "solid_points_mm": [[8.35, 0, 0], [-8.35, 0, 0], [0, 4.6, 0]],
 "wall_at": [{"from_mm": [8.0, 0, 0], "dir": [1, 0, 0], "min_mm": 1.8, "max_mm": 2.2}]}
```

The same opening printed at 12.0 x 5.2 mm fails `feature_usbc_void[0..3]` (the corner
points land in material); a 1.8 mm wall against `min_mm` 2.0 fails `feature_usbc_wall[0]`.

## Running the gate

```bash
python3 scripts/production-gate.py \
  --scene path/to/part.blend \
  --spec  specs/examples/bracket-m3.spec.json \
  --report out/gate-report.json \
  [--parts bracket-m3] [--export-dir out/stl]
```

Exit codes: `0` pass · `1` a requirement failed (`report.failed[]`) · `2`
invalid or incomplete input · `3` execution error. The last stdout line is
always `AGENT_OK <json>` or `AGENT_FAIL <json>`.

The gate never touches your open Blender session: it launches its own
`--factory-startup -b` process, and that process is disposable because the
export round trip wipes the file it runs in. The report records the sha256 of
both the scene and the spec, so a result is bound to exactly the revision that
produced it.

`--export-dir` writes one binary STL per part **in millimetres** plus a
`manifest.json` with sha256, triangle count and measured dimensions, and turns
on the round-trip audit: the STL is re-imported by Blender's own reader and
re-measured, so an export bug cannot hide behind a passing in-scene check.

## What each check proves — and does not

### Audit existing coverage without rebuilding

After the geometry gate has exported and reimported the declared parts:

```bash
python3 scripts/production-gate.py \
  --audit-report out/gate-report.json \
  --scene path/to/part.blend \
  --spec path/to/build.spec.json \
  --export-dir out/stl \
  --report out/coverage-audit.json
```

This route uses host Python only. It reads existing evidence and writes one new
report; it neither starts Blender nor changes the original report, scene or STLs.
`--parts` is not allowed: all parts in the supplied spec must appear exactly once
in the report and export manifest, with matching objects and current byte hashes.

Every declared part needs a positive authored wall limit, actual passing wall
samples, topology/dimensions/units/scales/bed screens, declared feature checks and
STL roundtrip results. Declared overhang limits must pass too. A declared `boss`/`slot`/`probe`
feature must carry probes (all passing) or a valid waiver; a waived feature is accepted as
"declared, not measured, waived" and listed under `waivers` in the audit result. The audit takes
the waived set from the SPEC: each spec-waived feature must read exactly `waived` in the report
(a `pass` there is an edited report and is rejected), carry the spec's `time` and `owner_words`,
and appear in the report's `waivers` list; a `waived` row or a `waivers` entry the spec does not
back is rejected too. Additional generic
`required_checks` apply per part. Explicit `feature_*` names require declared owners
and apply to those parts only. A boss/slot with neither probes nor a valid waiver and skipped
fastener-table checks remain incomplete. Legitimate informational exclusions, such
as unconfigured overhang or no declared features, are retained rather than hidden.

Exit 0 produces `PASS_DECLARED_PART_COVERAGE`; exit 1 produces
`INCOMPLETE_DECLARED_PART_COVERAGE`; invalid input or an existing output path returns
2. The output must be new and outside the original export directory. It records
the source checker version, current auditor source hashes and all inspected input
pins. Original checker code is not retrospectively authenticated by these hashes.

The audit checks raw source bounds where available. The original v1 roundtrip
report retains four-decimal display bounds only; their half-unit reporting interval
is checked for consistency without tightening the original geometry tolerance.
This does not re-measure the STL. Its current bytes must match both the manifest
and the original roundtrip receipt, including binary-STL length and triangle count.

**Trust and scope:** no report-only audit can authenticate a fabricated report,
establish missing design requirements, or prove that representative parts exhaust
the assembly. It audits declared coverage, not all geometry, physics or a machine
process. `manufacture` remains `BLOCKED` even when this audit passes. Keep actual
source review, visual judgment and physical qualification separate.

### Geometry predicates

| Check | Proves | Does NOT prove |
|---|---|---|
| `non_manifold_edges`, `non_contiguous_edges`, `wire_edges`, `loose_verts`, `zero_area_faces` | The surface is closed, consistently wound and free of degenerate elements — a slicer can interpret it | That the shape is correct, printable, or strong |
| `self_intersection_pairs` | No two non-adjacent triangles overlap: no hidden interpenetrating solid | Nothing about wall soundness; the BVH test is capped at 200 reported pairs |
| `shells` | The part is the declared number of separate closed surfaces | That the shells are the *right* ones |
| `signed_volume_positive` | Normals point outward and the solid encloses volume. With several shells, each reversed one must be the wall of a sealed cavity | Any dimensional or structural property |
| `bbox_dims_mm` | The world-space bounding box matches the declared size within tolerance | That interior geometry is right — a bounding box is three numbers |
| `scale_applied` | Object scale is 1,1,1, so local mesh data equals world geometry | Nothing else; but without it, correct world dimensions can hide a mesh that exports wrong |
| `scene_unit_system`, `scene_scale_length` | Millimetres in the report mean millimetres | — |
| `wall_thickness_screen` | **SCREEN.** Opposing-normal rays from sampled centroids meet the declared wall limit | Not exhaustive: primary selection uses faces at least 0.3 mm²; only an empty primary set enables the all-positive-face fallback in 1.0.3. Mixed-size faces can leave thin regions unsampled |
| `overhang_area_pct` | **SCREEN.** The share of surface area facing within `max_overhang_deg` of build-down | Not a printability verdict — bridging, support generation and slicer settings are not modelled |
| `feature_*_bore_clear` | The axial probe passes through a through hole, or reaches the floor of a blind one | That the hole is in the right place relative to anything else |
| `feature_*_diameter_mm` | The modelled bore measures that diameter at `center_mm` (median-filtered radial rays, verified to 0.05 mm against known 3.4 and 5.0 mm bores) | Printed diameter — FDM holes come out undersize; nothing about roundness away from `center_mm` |
| `feature_*_keyed_flat_mm` | For a D-hole (`keyed_flat_mm` + `keyed_flat_dir` declared): the axis-to-flat distance from the rays that land on the flat; the diameter check then uses the round part only | Orientation of the flat relative to the mating shaft |
| `feature_*_depth_mm` | Depth from the entry surface to the first axial hit | Thread engagement or insert seating |
| `feature_*_material_around` | Material exists on four sides just outside the bore | Adequate edge distance for a load |
| `feature_*_fastener_table` | The **declared** diameter matches the published table value (`table_source` names it) | That the measured hole matches the table — that is the separate diameter check — or that the fastener fits |
| `roundtrip_*` | The exported STL re-imports as one object and re-measures identically | Slicer acceptance |
| `bed_fit_footprint_mm` | **SCREEN.** Sorted footprint (plus brim margin) fits within usable bed X/Y: `min(footprint_xy) < min(bed_xy - 2*brim)` and `max(footprint_xy) < max(bed_xy - 2*brim)`. 90° in-plane rotation is allowed (slicer may swap X/Y) | That a diagonal or off-centre placement is possible; that the part will adhere; that supports will fit |
| `bed_fit_height_mm` | **SCREEN.** Part height (Z axis) fits within bed Z dimension: `height < bed_z` | Print success, bridging, slicing behaviour, or support clearance |
| `bed_fit_volume_source` | **INFO.** `print_volume_mm` resolved from part override, spec-level declaration, or default `[256, 256, 256]` (X1C/P1S/A1 shared bed) | — |
| `bed_fit_com_stability` | **SCREEN, print-pose gated.** The closed-mesh centre of mass projects inside the first-layer convex hull (margin > 0), and for parts 25 mm or taller the tipping angle is at least 10° unless `allow_slender_upright` | That the part adheres or survives vibration; it assumes the modelled pose is the print pose, Z up. Gates only under `printer_preset: bambu-lab-h3c`; otherwise `info` with the measured values and the note "not gating: no print-pose preset declared", and the report's `coverage.unchecked` gains one line per part ("print-pose checks not gating: no print-pose preset declared") |
| `bed_fit_slender_orientation` | **SCREEN, print-pose gated.** No pillar or blade at 25 mm or taller with height over 5x its equivalent diameter or 8x its short side, unless `allow_slender_upright` | The best orientation; it only flags the modelled one. Same gating rule as above |
| `floating_cantilever` | **SCREEN, print-pose gated.** Count of convex downward lip edges with open air below, against `max_floating_cantilever_edges` (default 0) | That supports are unnecessary elsewhere; edges shorter than 1.5 mm and the top 0.25 mm are not counted. Same gating rule; `allow_floating_cantilever` forces `info` |
| `bed_fit_a1_mini_compatible` | **INFO.** Part footprint (plus brim margin) and height also fit within A1 mini bed `[180, 180, 180]` mm. Informational only; **never fails the gate** | Actual A1 mini print success or compatibility with other machines |

Tables in use: ISO 273 clearance holes, ISO 4762 socket-head cap screw heads,
DIN 974-1 counterbores, and the CNC Kitchen / Ruthex heat-set insert table
promoted from `scripts/verify-3dprint-tolerances.py`. A size absent from a table
is reported as unchecked, never guessed.
