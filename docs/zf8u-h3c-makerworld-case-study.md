# ZF8U-H3C Case Study & Playbook: Bambu Lab H3C Multi-Material Case & MakerWorld Launch Pack

Session: 1–2 December 2026. This document captures the verified pipeline, clone-ready script architecture, and 15 paid-for V1→V2 traps from **`ZF8U-H3C`** (`builds/z-fold-8-ultra-case/` — Samsung Galaxy Z Fold 8 Ultra *"刚柔折界 / Rigid-Flex Fold Boundary"* multi-material case) so future multi-material Bambu Lab H3C builds and MakerWorld launches execute cleanly on the first pass.

---

## 1. Case Summary & Reference Artifacts (Clone-Ready Template)

- **Product & Form Factor:** Pure 2-piece independent snap-on armor case (`Rear Shell` `71.8 × 162.0 × 7.7 mm`, `Cover Frame` `73.4 × 162.0 × 5.65 mm`, `spine_shield_enabled: false`) for **Samsung Galaxy Z Fold 8 Ultra** (`143.2 × 158.4 × 4.1 mm` unfolded / `72.8 × 158.4 × 8.9 mm` folded).
- **Target Hardware:** **Bambu Lab H3C** (`330 × 320 × 325 mm` bed, SwapTek 9-tool, 6 tools active incl. `2.85 mm` Bambu TPU 75A mapped to **Physical Slot 8** `nozzle id="7"` + Bambu PETG Basic `Top Z = 0` breakaway support interface).
- **Print Deliverables (`manufacture: BLOCKED` pending physical fit-test):**
  - Full 6-tool `.3mf` (`builds/z-fold-8-ultra-case/output/z-fold-8-ultra-rigid-flex-h3c.3mf`): sliced via `BambuStudio-02.09.02.62 --slice 0` in `18,219 s` (**`5h 03m 39s`**), **`67.76 g`** total (`51.04 g` White PLA, `5.38 g` Dark Gray PLA, `2.24 g` Metallic Silver PLA Silk+, `2.67 g` Vivid Orange PLA, `1.39 g` TPU 75A `2.85 mm` [Slot 8], `5.05 g` PETG interface), adaptive layers `[0.10..0.20 mm]`, `0` config errors.
  - Fit-Test Calibration Kit (`builds/z-fold-8-ultra-case/output/z-fold-8-ultra-fit-test-h3c.3mf`): **`35m 21s`** (`2,121 s`, incl. ~7 min H3C startup calibration), **`15.03 g`** single-material White PLA, support-free, `no_brim`.
- **Launch Media Deliverables:**
  - `10.0s` (`300` frames @ `30 fps`) Apple Pro Dark Studio intro hero (`renders/video/z-fold-8-ultra-apple-intro-clean-1080p30.mp4` + `z-fold-8-ultra-apple-intro-titled-1080p30.mp4`, `-15.7 LUFS`).
  - `17.0s` (`510` frames @ `30 fps`) MakerWorld Director's Cut launch film (`renders/video/z-fold-8-ultra-makerworld-directors-cut-clean-1080p30.mp4` + `z-fold-8-ultra-makerworld-launch-annotated-1080p30.mp4`, `510/510` distinct decoded frames, AAC stereo `-15.2 LUFS`), featuring pixel-locked 3D CAD wireframe diagonal laser wipes and camera-anchored callouts.
  - `4` × `1920×1080` MakerWorld gallery PNGs (`builds/z-fold-8-ultra-case/renders/makerworld/`) + bilingual `builds/z-fold-8-ultra-case/MAKERWORLD_LISTING.md`.

### Reusable Template Assets (`builds/z-fold-8-ultra-case/`)

| Asset / Script | Role & Verified Result | Clone & Reuse Guidance |
|---|---|---|
| [`design-parameters.json`](../builds/z-fold-8-ultra-case/design-parameters.json) | Single source of truth for dimensions, fillets, cutouts, dovetails, tools (`1`–`6`), Slot 8 mapping, and AMS 3H drying warning | Edit device/cutout/tool parameters here first; read dynamically by both CAD (`pass-01..03`) and media (`pass-04..08`) |
| [`case_common.py`](../builds/z-fold-8-ultra-case/case_common.py) | Shared outward-orientation (`orient_outward`), manifold boolean, and `hex_rgba` utilities | Import across CAD passes so solid-volume invariants stay centralized |
| [`pass-01-build-full-case.py`](../builds/z-fold-8-ultra-case/pass-01-build-full-case.py), [`pass-02-build-fit-test.py`](../builds/z-fold-8-ultra-case/pass-02-build-fit-test.py), [`pass-03-render-previews.py`](../builds/z-fold-8-ultra-case/pass-03-render-previews.py), [`package_h3c_3mf.py`](../builds/z-fold-8-ultra-case/package_h3c_3mf.py) | Parametric 12-part manifold CAD + Fit-Test kit + deterministic H3C `.3mf` packager (`GATE PASS \| 12 part(s), 0 failing check(s)`, `validate_bambu_3mf.py`: `pass=7 fail=0 skip=1`, `49/49` validator suite, real BambuStudio `02.09.02.62` `--slice 0` `0` errors) | Clone `_remap_project_settings`, `_assert_3mf_part_id_parity`, `Metadata/layer_heights_profile.txt` generation, and Fit-Test kit builder |
| [`pass-04-showcase-materials.py`](../builds/z-fold-8-ultra-case/pass-04-showcase-materials.py) | `AgX - Punchy` calibrated `design-os-3d-materials` OpenUSD MaterialX PBR shaders + `WEIGHTED_NORMAL` (`36°` sharp edges) + `luma_in_range` dark-texture calibration + ALM studio stage | Reuse `_tune_albedo_via_luma`, `_disable_displacement`, and `WEIGHTED_NORMAL` setup for crisp mm-scale plastic/metal CAD renders |
| [`pass-05-showcase-folded-views.py`](../builds/z-fold-8-ultra-case/pass-05-showcase-folded-views.py) | Continuous `0°–180°` fold kinematics + BVH zero-overlap checks + dynamic `Z = 0.0000 m` tabletop/plinth grounding | Reuse fold-seam pivot kinematics and multi-pair BVH collision checks for hinged/foldable products |
| [`pass-06-apple-intro-film.py`](../builds/z-fold-8-ultra-case/pass-06-apple-intro-film.py) | 4-beat `10.0s` (`300` frames @ `30 fps`) establishing/unfold/Flex-Mode hero film (`use_persistent_data = False`, Light Linking `LL_Exclude_Cyc_Floor`, left-of-center `~36%` X title lockup) | Reuse `--mode animatic` (`960×540` @ `10 fps`) → `--mode final` (`1920×1080` @ `30 fps`) + `--preflight` sequence gate |
| [`pass-07-apple-macro-cuts.py`](../builds/z-fold-8-ultra-case/pass-07-apple-macro-cuts.py) | 3 macro showcase shots (`m1_backplate` 90f, `m2_side_controls` 80f, `m3_ergonomics_ports` 80f) supporting `--render-style pbr` (`56` spp) AND `--render-style cad_wireframe` (`12` spp pixel-locked blueprint) + `--export-anchors` (`world_to_camera_view` JSON) | Reuse dual-style camera path architecture to render pixel-identical PBR and CAD wireframe passes from one trajectory |
| [`pass-08-makerworld-directors-cut.py`](../builds/z-fold-8-ultra-case/pass-08-makerworld-directors-cut.py) | 6-shot `17.0s` (`510` frames @ `30 fps`) Director's Cut compositor (diagonal glowing CAD→PBR laser wipe, dark-margin frosted callout pills, 6-tool swatch endplate, `-15.2 LUFS` stereo AAC score) + 4 `1920×1080` MakerWorld gallery cards + `MAKERWORLD_LISTING.md` layout | Reuse frame-compositing pipeline, `_render_frosted_pill`, 2D anchor placement, audio synthesis, and 4-card MakerWorld generator |

---

## 2. The Golden 7-Phase Playbook (Run in THIS Exact Order Next Time)

```mermaid
flowchart TD
  P0["Phase 0: Forensic Reference Dissection (.3mf / STLs / Metadata/*.txt)"] --> P1["Phase 1: Print-Ready Parametric CAD + Fit-Test Kit (design-parameters.json)"]
  P1 --> P2["Phase 2: 2-Agent Red-Team Debate + Real BambuStudio CLI --slice 0 Gate"]
  P2 --> P3["Phase 3: Calibrated PBR Showcase Gate (AgX - Punchy + Multi-View Stills)"]
  P3 --> P4["Phase 4: 2-Stage Video Gate (Animatic + 6-Keyframe Macro Sheet)"]
  P4 --> P5["Phase 5: Built-In MakerWorld Launch Media Pack (CAD Wipes + 4 Cards + Listing)"]
  P5 --> P6["Phase 6: Continuity, Bitstream & SHA-256 Immutability Closure"]
```

1. **Phase 0 — Forensic Reference Dissection BEFORE Modeling:**
   When adapting a shipped `.3mf` or product reference, unzip and inspect its real STL Z-elevations, infill pattern/density, wall/shell counts, radial collar taper, and `Metadata/*.txt` FIRST. Dissecting the iPhone Duo `.3mf` uncovered `Z = 1.05 mm` elevated TPU cradles, `100% zig-zag` infill, `bottom=4 / top=6` shells, `Metadata/layer_heights_profile.txt`, and a `2.52 → 1.48 mm` tapered camera hood — catching those upfront prevents an entire V1→V2 rebuild.
2. **Phase 1 — Print-Ready Ergonomic Parametric CAD + Fit-Test Kit from Day 1:**
   Lock [`design-parameters.json`](../builds/z-fold-8-ultra-case/design-parameters.json) before detailing. Bake in ergonomic rolled perimeter fillets (`R = 1.15–1.20 mm`, `fillet_segments >= 12`), `45°` screen swipe bevels, `45°` bottom palm chamfers, compliant cantilever buttons (`0.80 mm` open relief air-gaps), flared undercut dovetails (`head > neck`), blind `0.85 mm` micro-dimples (never PETG-trapping through-holes), a `0.25 × 1.60 mm` 3M tape channel on thin foldable Cover spine rails, AND a single-material `~30 min` Fit-Test frame for any provisional device cutouts (`manufacture: BLOCKED` until physically tested).
3. **Phase 2 — Mandatory Adversarial Red-Team Debate + Real BambuStudio CLI `--slice 0` Gate BEFORE Media/Video:**
   NEVER start showcase or film rendering after only [`scripts/production-gate.py`](../scripts/production-gate.py) and [`makerworld-pipeline/scripts/validate_bambu_3mf.py`](../makerworld-pipeline/scripts/validate_bambu_3mf.py). Run TWO independent adversarial audits first:
   - **2-Agent Red-Team Debate:** (a) Industrial Designer comparing proportions, chamfers, and craft against the reference; (b) H3C DFM/Slicing Auditor attacking every mechanical tolerance, support path, and printability assumption.
   - **Real BambuStudio CLI `--slice 0` + G-code Inspection:** Parse sliced G-code to verify `0` `PrintConfig` errors, `0` TPU moves on PEI (`Z <= 0.25 mm`), `0` TPU brim moves, `0` Silk+ support moves, active adaptive layer heights, exact physical slot mapping (`nozzle id="7"` = H3C Slot 8 for `2.85 mm` TPU), and real print time/mass.
4. **Phase 3 — Calibrated PBR Showcase Gate (`AgX - Punchy` + Multi-View Stills):**
   Apply `design-os-3d-materials` with `AgX - Punchy`, deep-chroma low-luminance linear RGB for vivid plastics (preventing pastel salmon washout), `WEIGHTED_NORMAL` (`36°` sharp edges), and Light Linking floor scrims (`LL_Exclude_Cyc_Floor`). Inspect unfolded, folded (`180°`), Flex Mode, and macro stills before rendering video.
5. **Phase 4 — 2-Stage Video Gate (Animatic + 6-Keyframe Macro Check BEFORE Full Batch):**
   Lock the Motion Contract (`fps`, `distinct_states`, `1:1` pose-per-frame) in `state.md`. Always verify an animatic (`960×540` @ `10 fps`) and a 6-keyframe `1920×1080` macro contact sheet (`32` spp, ~1 min) before committing to 250–510 full-sample frames. Keep `scene.render.use_persistent_data = False`. Reuse immutable base frames when expanding into a Director's Cut.
6. **Phase 5 — Built-In MakerWorld Launch Media Pack (Not Bolted On):**
   Render pixel-locked `--render-style cad_wireframe` (`12` spp) from the EXACT SAME macro camera paths, export `world_to_camera_view` 2D anchor JSON, composite diagonal CAD→PBR laser wipes + dark-margin anchored frosted pills + 6-color filament swatch endplate + synthesized `-16 LUFS` stereo audio, AND generate the 4 standard `1920×1080` MakerWorld gallery cards (`Cover Hero`, `50/50 CAD Wireframe Split`, `6-Tool Filament & Slot Map`, `2×2 Ergonomics & DFM Bento`) + `MAKERWORLD_LISTING.md`.
7. **Phase 6 — Independent Verification & Immutability Closure:**
   Run [`scripts/check-sequence-continuity.py`](../scripts/check-sequence-continuity.py) **per continuous shot** (never across hard editorial cuts), run [`scripts/verify-video-bitstream.py`](../scripts/verify-video-bitstream.py) on every final MP4 (`distinct_ratio = 1.0`, `h264`, `yuv420p`, `bt709`, `+faststart`), visually inspect extracted MP4 contact-sheet stills and every gallery card, and assert SHA-256 immutability of `.blend` and `.3mf` deliverables.

---

## 3. The 15 Paid-For Traps & Deterministic Fixes

### A. Bambu Lab H3C & Slicer Traps (1–7)

| # | Trap / Failure Mode | Root Cause | Deterministic Fix |
|---|---|---|---|
| **1** | **TPU 75A on `55 °C` PEI bed + 3,479 TPU brim moves** | Slicer `by_highest_temp` bed heating (`55 °C`) + TPU touching `Z = 0` triggers bed adhesion curl & auto-brim burrs on TPU/Silk+ | Elevate all TPU corners to `Z_min = 1.05 mm` on continuous rigid Metallic Silver cradles (`0` TPU moves at `Z <= 0.25 mm`, `0` brim moves) |
| **2** | **`.3mf` silently drops Tools 2–6** | `<part id>` in `Metadata/model_settings.config` mismatched `<component objectid>` in `3D/3dmodel.model` | Enforce exact 1:1 parity via `_assert_3mf_part_id_parity` in [`package_h3c_3mf.py`](../builds/z-fold-8-ultra-case/package_h3c_3mf.py) |
| **3** | **BambuStudio CLI exit `238` crash** | Float `interlocking_depth = "0.8"` truncates to integer `0` in slicer config | Set integer `interlocking_depth >= 1` (`"1"`) and `interlocking_boundary_avoidance = "0.5"` |
| **4** | **`PrintConfig.cpp:10409` config mismatch error** | `different_settings_to_system` length `!= N_filaments + 2` or missing `print_extruder_id` | Generate exact `2 + N_slots` entries (`8` for 6 tools) via `_remap_project_settings` and pin `print_extruder_id` (`["1","1","1"]`) |
| **5** | **Narrowing TPU corner slots pull out** | Tapered corner pockets provide `0` mechanical undercut retention | Replace with flared mid-Z undercut dovetails (`dovetail_head_mm = 3.60 mm > dovetail_neck_mm = 2.95 mm`, `0.00 mm` contact) |
| **6** | **`PLA Silk+` tree supports + PETG-plugged holes + floating shells** | Unpinned `support_filament`, `1.5 mm` through-holes trapping PETG, `25%` sparse infill under thin inlays, missing adaptive Z profile | Lock `support_filament = "1"` (White PLA), `support_interface_filament = "6"` (PETG `Top Z = 0`), `flush_into_support = "0"`, `0.85 mm` blind `45°` dimples (`1.35 mm` solid floor), `100% zig-zag` infill (`bottom=4 / top=6`), and `Metadata/layer_heights_profile.txt` (`0.10–0.20 mm`) |
| **7** | **Slot 8 (`2.85 mm` TPU) & AMS 3H drying conflict** | Project Filament `#5` (`filament_volume_map` index `4`) maps to **Physical H3C Slot 8 (`nozzle id="7"`)**; drying TPU (`75 °C / 18h`) or PETG (`65 °C / 8h`) melts PLA (`55–60 °C`) | Pin `filament_volume_map = ["0","0","0","0","4","0"]` and publish Slot 8 mapping + AMS 3H PLA-removal warning in `design-parameters.json`, `h3c_print_plan.json`, gallery Card 3, and `MAKERWORLD_LISTING.md` |

### B. Foldable Case & Ergonomics Traps (8–11)

| # | Trap / Failure Mode | Root Cause | Deterministic Fix |
|---|---|---|---|
| **8** | **Dead/stiff button caps & constant self-pressing** | 4-sided captured TPU membranes cannot flex; flush inner actuator nubs pre-load phone buttons | Build twin anchored L-shaped TPU hinges (`Z = 1.25..4.45 mm`), `0.80 mm` open top/bottom relief slots, `0.80 mm` rigid X-stop wings, and `0.15 mm` recessed inner nubs |
| **9** | **Folded (`180°`) bottom port clash & USB-C boot interference** | Unfolded-only port placement misaligns rear/cover ports when closed and blocks standard `12.0 × 6.5 mm` USB-C plug boots | Mirror folded ports coaxially (`X_cover = 10.40 - X_rear`), widen USB-C bay to `15.00 × 5.42 mm` (`15.00 mm` Cover relief), and BVH-test a `12.0 × 6.5 mm` mock boot at both `0°` and `180°` |
| **10** | **Thin Cover spine rail lifting/detaching** | `3.00 mm` foldable cover-screen spine bezel lacks adhesive purchase and over-stiff corners crack on snap-on | Mill a `0.25 mm` deep × `1.60 mm` wide 3M 300LSE/9088 tape channel along the Cover spine rail + `0.42 mm` snap lip with `6.0 mm` corner stress-relief notches |
| **11** | **Boxy edges & chunky camera collars** | Guessed collar widths and unrolled box edges look amateur next to retail cases | Measure reference collar taper first (`2.80 → 1.75 → 1.48 mm`), default to `R = 1.15–1.20 mm` 12-segment rolled fillets, `45°` inner swipe bevel, and `45°` bottom palm chamfer |

### C. Cycles Metal, Macro & MakerWorld Media Traps (12–15)

| # | Trap / Failure Mode | Root Cause | Deterministic Fix |
|---|---|---|---|
| **12** | **`AgX` turns vivid orange/coral into pastel salmon** | High-luminance linear RGB values clip/desaturate under `AgX` tone mapping; procedural dark maps wash out without range bounds | Use `AgX - Punchy` + deep-chroma low-luminance linear RGB (`(0.62, 0.068, 0.0015)` for Vivid Orange) + explicit `luma_in_range` in `_tune_albedo_via_luma` |
| **13** | **Faceted flat shading or mushy smoothed CAD edges** | Uniform smooth shading blurs crisp chamfers; flat shading reveals polygon facets | Mark dihedral edges `> 36°` sharp and apply `WEIGHTED_NORMAL` (`FACE_AREA`, `weight = 100`, `keep_sharp = True`) |
| **14** | **Blurry macro DOF & drifting/overlapping callout labels** | Fixed camera target distance misses moving surface features; hardcoded screen coordinates collide with bright hero areas | Lock `focus_distance` per frame to evaluated target mesh vertices (`f/6.8–f/8.0`), export `world_to_camera_view` 2D anchor JSON (`macro_callout_anchors.json`), and park pills cleanly inside dark studio margins |
| **15** | **Continuity false positives across hard cuts & wasted re-renders** | Running `check-sequence-continuity.py` across editorial cuts flags intentional scene changes; re-rendering establishing shots wastes GPU time | Run [`scripts/check-sequence-continuity.py`](../scripts/check-sequence-continuity.py) **per continuous shot**, validate assembled multi-cut MP4s with [`scripts/verify-video-bitstream.py`](../scripts/verify-video-bitstream.py) (`distinct_ratio = 1.0`), and reuse frozen establishing frames when compositing Director's Cuts |
