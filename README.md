# DESIGN:OS 3D Blender

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/cover-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/readme/cover-light.png">
  <img src="docs/images/readme/cover-dark.png" alt="design:os by Jang" width="100%">
</picture>
</p>

**A local MCP server and agent pipeline for mechanical parts in Blender 5.2 LTS: millimeter specs, headless bpy passes, an `AGENT_OK` contract, and a 3D-print production gate.**

FREE and source-available ([PolyForm Shield 1.0.0](LICENSE)).

<p>
  <a href="#what-it-does">What it does</a> · <a href="#quick-start">Quick start</a> · <a href="#how-it-works">How it works</a> · <a href="#usage-examples">Usage examples</a> · <a href="#project-layout">Project layout</a>
</p>

<p align="left">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-PolyForm_Shield_1.0.0-202020?style=flat-square&labelColor=202020&color=444444" alt="PolyForm Shield 1.0.0 License"></a>
  <a href="https://jangtrinh.github.io/design-os-3d-blender/"><img src="https://img.shields.io/badge/live_docs-GitHub_Pages-202020?style=flat-square&labelColor=202020&color=444444" alt="Live GitHub Pages"></a>
</p>

## What it does

Your coding agent models mechanical parts on your machine, checks them against a spec, and can pack a Bambu Lab H3C print bundle. Specs are millimeters. Blender's unit is the meter (`1 mm = 0.001`). Acceptance is the spec and the gate report. The production gate compares the mesh with an independently written `spec.json`.

These are real builds from this repository, made in Blender 5.2 through the agent pipeline.

<p>
  <img src="docs/images/readme/builds/ck-001.jpg" alt="design:os by Jang" width="49%">
  <img src="docs/images/readme/builds/dc-01-exploded.jpg" alt="design:os by Jang" width="49%">
</p>
<p>
  <img src="docs/images/readme/builds/robot-arm.jpg" alt="design:os by Jang" width="49%">
  <img src="docs/images/readme/builds/nodestack.jpg" alt="design:os by Jang" width="49%">
</p>

| Build | What it is | In this repo |
| :--- | :--- | :--- |
| CK-001 | A compact keyboard, from photo and spec to a printable kit | [`docs/reviews/ck-001/r02`](docs/reviews/ck-001/r02), sources in [`builds/reference-keyboard`](builds/reference-keyboard) |
| DC-01 | A desk robot: printed parts, a carrier board, an assembly film | [`docs/reviews/dc-01/r03`](docs/reviews/dc-01/r03) |
| Robot arm | A printable arm, with gated plates (STL and 3MF) | [`builds/robot-arm-print-assembly`](builds/robot-arm-print-assembly) |
| Nodestack | Modular industrial storage | [`docs/reviews/nodestack/r03`](docs/reviews/nodestack/r03) |
| Watch winder | A capsule with a spec, print scenes, STL parts, and plates | [`builds/watch-winder-capsule`](builds/watch-winder-capsule) |

<p>
  <img src="docs/images/readme/builds/dc-01-assembled.jpg" alt="design:os by Jang" width="49%">
  <img src="docs/images/readme/builds/blender-window.jpg" alt="design:os by Jang" width="49%">
</p>

DC-01 assembled, and the printable robot arm open in a real Blender 5.2 window. Print plates for the arm are in [`docs/images/readme/builds/print-plates.jpg`](docs/images/readme/builds/print-plates.jpg) and [`docs/media/robot-arm-print-plates.png`](docs/media/robot-arm-print-plates.png).

This repo is a poor fit for:

- Sheet-metal or paperboard folding, where 2D crease patterns govern the topology: use [`design-os-origami`](https://github.com/jangtrinh/design-os-origami).
- Organic character sculpting or a full game-character rig that needs a sculptor's pass.
- 2D vector UI motion: use [`design-os-svg-animation`](https://github.com/jangtrinh/design-os-svg-animation).

## Quick start

Requirements:

- Python 3.10 or newer, and the package dependency `mcp>=1.2.0` (`pyproject.toml`). `pip install .` installs that package only.
- Blender 5.2 LTS on the host for any pass that runs bpy. Continuous integration pins Blender 5.2.0 (`.github/workflows/ci.yml`).
- Optional: uv. This repo ships `uv.lock`. CI runs `uv run --group dev pytest -q`.

**In Claude Code:**

```text
/plugin marketplace add jangtrinh/design-os-3d-blender
/plugin install design-os-3d-blender@design-os-3d-blender
```

The marketplace name and plugin name are both `design-os-3d-blender` (`.claude-plugin/marketplace.json`, `.claude-plugin/plugin.json`).

**From a clone** (Codex, Gemini CLI, Antigravity, Cursor, or a standalone MCP client):

```bash
git clone https://github.com/jangtrinh/design-os-3d-blender.git
cd design-os-3d-blender
python3 scripts/self_check.py
pip install .
```

`python3 scripts/self_check.py` prints `ok: design-os-3d-blender self-check passed (design-os-3d-blender)` and exits 0 when the manifests and required files match.

Point your MCP client at the installed command, and set `BLENDER_BIN` to your Blender 5.2 binary:

```json
{
  "mcpServers": {
    "design-os-3d-blender": {
      "command": "design-os-3d-blender",
      "env": {
        "BLENDER_BIN": "/Applications/Blender.app/Contents/MacOS/Blender"
      }
    }
  }
}
```

The server looks for `BLENDER_BIN`, then the macOS app paths, `/usr/bin/blender`, `/usr/local/bin/blender`, and `blender` on `PATH`. Call `blender_runtime_status` first. It reports the binary it found and the first line of `blender --version`. With `uv`, `uv run design-os-3d-blender` from this repository starts the same server.

The `Dockerfile` builds a Python 3.12 image whose entrypoint is `design-os-3d-blender`. MCP directories use it to introspect the server over stdio. Blender stays on the host.

### Install the agent skill

Every option below copies the same skill, [`skills/design-os-3d-blender/SKILL.md`](skills/design-os-3d-blender/SKILL.md). Working inside this checkout uses the skills under `.agents/skills/` (mirrored in `.claude/skills/`). See [How it works](#how-it-works).

**OpenAI Codex**

```bash
git clone https://github.com/jangtrinh/design-os-3d-blender.git /tmp/design-os-3d-blender
mkdir -p ~/.codex/skills/design-os-3d-blender ~/.codex/prompts
cp -R /tmp/design-os-3d-blender/skills/design-os-3d-blender/* ~/.codex/skills/design-os-3d-blender/
cp /tmp/design-os-3d-blender/prompts/doctor.md ~/.codex/prompts/design-os-3d-blender-doctor.md
rm -rf /tmp/design-os-3d-blender
```

**Gemini CLI and Google Antigravity**

```bash
git clone https://github.com/jangtrinh/design-os-3d-blender.git /tmp/design-os-3d-blender
mkdir -p ~/.gemini/skills/design-os-3d-blender
cp -R /tmp/design-os-3d-blender/skills/design-os-3d-blender/* ~/.gemini/skills/design-os-3d-blender/
rm -rf /tmp/design-os-3d-blender
```

**OpenCode, Cursor, Windsurf and other agent harnesses**

```bash
git clone https://github.com/jangtrinh/design-os-3d-blender.git /tmp/design-os-3d-blender
mkdir -p ~/.agents/skills/design-os-3d-blender
cp -R /tmp/design-os-3d-blender/skills/design-os-3d-blender/* ~/.agents/skills/design-os-3d-blender/
rm -rf /tmp/design-os-3d-blender
```

<details>
<summary>Verify or uninstall</summary>

**Verify:**

```bash
python3 scripts/self_check.py
```

`/doctor` (`commands/doctor.md`, `prompts/doctor.md`) is a read-only diagnostic. It runs that self-check and inspects installed skill paths and plugin manifests.

**Uninstall the skill copies:**

```bash
rm -rf ~/.claude/skills/design-os-3d-blender ~/.codex/skills/design-os-3d-blender ~/.gemini/skills/design-os-3d-blender ~/.agents/skills/design-os-3d-blender
```

</details>

Prompt recipes live in [`docs/cookbook.md`](docs/cookbook.md). More setup notes are in [`docs/antigravity-setup.md`](docs/antigravity-setup.md) and [`docs/upstream-agent-integration.md`](docs/upstream-agent-integration.md).

## How it works

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/flow-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/readme/flow-light.png">
  <img src="docs/images/readme/flow-dark.png" alt="design:os by Jang" width="100%">
</picture>
</p>

The operating loop is in [`AGENTS.md`](AGENTS.md). In short:

1. **Contract.** Record the purpose (`render-only`, `print`, or `both`). A part that will be manufactured gets `builds/<slug>/spec.json` before the detail is modelled. The schema is [`specs/build-spec.schema.json`](specs/build-spec.schema.json).
2. **Plan and code.** Scene graph first. Each pass is one file, `builds/<slug>/pass-NN-<purpose>.py`, and ends by printing `AGENT_OK` or `AGENT_FAIL`.
3. **Execute.** Headless: `bash scripts/headless-run.sh <pass.py>`. From an MCP client: `execute_blender_pass`. `scripts/headless-run.sh` sets its own exit code from the last sentinel line, because Blender's exit code is unreliable on its own.
4. **Verify.** Numeric checks first. For a manufactured part, `scripts/production-gate.py` must exit 0 against the spec you wrote. A passing report is digital evidence for the checks that ran. Load, slicer success, assembly fit, and thermal behavior stay outside that gate ([`specs/README.md`](specs/README.md)). Physical evidence still missing means manufacture stays blocked.

### MCP server

`src/design_os_3d_blender_mcp/server.py` exposes **four tools**:

| Tool | What it does |
| :--- | :--- |
| `blender_runtime_status` | Host platform, Python version, whether `knowledge/catalog.json` is present, and whether a Blender binary was found. When one is found, the payload includes the first line of `blender --version`. |
| `query_blender_knowledge` | Search `knowledge/catalog.json`, then markdown under `knowledge/`. Returns up to 10 matches. Optional `topic` filter, for example `10-modeling`. |
| `validate_part_spec` | Read a spec file. `units` must be `"mm"`. Each part needs `id`, `object`, `target_dims_mm`, `tol_mm`, and `min_wall_mm`. |
| `execute_blender_pass` | Run a script with `blender -b` (optional `.blend`). Reports the last stdout line and the process return code. `status` is `ok` when that line contains `AGENT_OK` and the return code is 0. |

Two prompts (`design_parametric_part`, `review_geometry_gate`) and two resources (`blender://knowledge/index`, `blender://specs/bracket-example`) sit beside the tools. The bracket resource is [`specs/examples/bracket-m3.spec.json`](specs/examples/bracket-m3.spec.json).

The server process stays on the machine. It makes no outbound connections. See [`PRIVACY.md`](PRIVACY.md).

This package is the headless server above. The interactive GUI route in [`AGENTS.md`](AGENTS.md) is a separate process: `.agents/mcp_config.json` launches `uvx blender-mcp` against an external Blender addon.

### Skills and knowledge

Inside this checkout, `.agents/skills/` is the source and `.claude/skills/` mirrors it:

| Skill | Role |
| :--- | :--- |
| `blender-agent-core` | Contract, execute, verify. Load this before other Blender work. |
| `blender-image-to-3d` | Rebuild from reference images with native Blender geometry. |
| `blender-knowledge-workbench` | Local catalog, `scripts/blender-knowledge.py`, reading packs. |
| `img2threejs` | Procedural Three.js from a reference image. Its own [`LICENSE`](.agents/skills/img2threejs/LICENSE) is Apache-2.0. |

The knowledge base is `knowledge/`, written for Blender 5.2 LTS. The router is [`knowledge/INDEX.md`](knowledge/INDEX.md). Three foundation files sit in `knowledge/00-foundations/`: `blender-version-matrix.md`, `bpy-scripting-core.md`, `agent-workflow-loop.md`.

```bash
python3 scripts/blender-knowledge.py check
python3 scripts/blender-knowledge.py list
python3 scripts/blender-knowledge.py route polymer-functional-print --topic h3c-multi-material-makerworld
```

`check` fails when `knowledge/catalog.json` or `knowledge/generated-workflows.md` is stale. The H3C topic reads [`docs/zf8u-h3c-makerworld-case-study.md`](docs/zf8u-h3c-makerworld-case-study.md).

### Production gate

```bash
python3 scripts/production-gate.py \
  --scene path/to/part.blend \
  --spec specs/examples/h3c-part.spec.json \
  --report out/gate-report.json
```

Exit codes: `0` pass, `1` a requirement failed, `2` bad input, `3` execution error. The last stdout line is `AGENT_OK` or `AGENT_FAIL` plus JSON.

The gate modules cover topology, target dimensions, walls and overhangs, fasteners and features, bed fit, and (with `--export-dir`) a binary STL round trip in millimeters. Wall, overhang, and feature checks follow the spec you wrote. `--audit-report` rechecks an existing report and STL hashes without launching Blender. What a pass covers, and what it leaves unmeasured, is in [`specs/README.md`](specs/README.md).

Printer presets, used when `print_volume_mm` is omitted (`scripts/production_gate/spec.py`):

| Preset | Build volume |
| :--- | :--- |
| `bambu-x1c-p1s-a1` | 256 x 256 x 256 mm (also the default when no preset is set) |
| `bambu-a1-mini` | 180 x 180 x 180 mm |
| `bambu-lab-h3c` | 330 x 320 x 325 mm |

Part `print_volume_mm` wins over a part preset, which wins over the spec volume, which wins over the spec preset. The report also stores informational A1 mini and H3C fit rows. The pass/fail bed check uses the resolved volume above.

### Bambu Lab H3C bridge

`scripts/prepare-for-h3c.py` takes a `.blend`, `.glb`/`.gltf`, `.stl`, `.obj`, or a PartCrafter folder. Blender 5.2 audits the mesh headless (`scripts/h3c_bridge_in_blender.py`). The script then writes millimeter STLs, a Bambu `.3mf` named `{name}_h3c.3mf`, and `h3c_print_plan.json`. Profiles are `display-smooth` (the default), `functional-mechanical`, and `soft-tpu-flexfeed`. The last stdout line is `AGENT_OK` or `AGENT_FAIL`.

The `.3mf` step calls `makerworld-pipeline/scripts/validate_bambu_3mf.py` with `--bed 330,320,325`. That validator checks the file shape. Slicing and MakerWorld publishing stay in Bambu Studio, done by a person ([`makerworld-pipeline/README.md`](makerworld-pipeline/README.md)).

The worked spec is [`specs/examples/h3c-part.spec.json`](specs/examples/h3c-part.spec.json). The multi-material playbook is [`docs/zf8u-h3c-makerworld-case-study.md`](docs/zf8u-h3c-makerworld-case-study.md). The product files that case study names under `builds/z-fold-8-ultra-case/` are outside this checkout.

## Usage examples

Offline repository check, and the knowledge route for the H3C playbook:

```bash
python3 scripts/self_check.py
python3 scripts/blender-knowledge.py route polymer-functional-print --topic h3c-multi-material-makerworld
```

Run one headless pass. The script must print `AGENT_OK` or `AGENT_FAIL` on its last line:

```bash
bash scripts/headless-run.sh builds/<slug>/pass-NN.py
```

Gate a scene against a spec. Use the spec you authored for that scene. The file below is the H3C preset sample:

```bash
python3 scripts/production-gate.py \
  --scene path/to/part.blend \
  --spec specs/examples/h3c-part.spec.json \
  --report out/gate-report.json \
  --export-dir out/stl
```

Pack a model for the H3C bed. This needs `BLENDER_BIN` or the default macOS Blender path:

```bash
python3 scripts/prepare-for-h3c.py \
  --input path/to/model.blend \
  --out-dir out/h3c \
  --profile display-smooth \
  --ground-z0
```

Validate a `.3mf` you already have:

```bash
python3 makerworld-pipeline/scripts/validate_bambu_3mf.py path/to/file.3mf --bed 330,320,325 --json
```

Ask an MCP client for a part in plain English after `blender_runtime_status` succeeds. A typical pass validates a `spec.json`, runs a headless bpy script, and stops on `AGENT_OK` or `AGENT_FAIL`.

## Project layout

| Path | What it is |
| :--- | :--- |
| `src/design_os_3d_blender_mcp/` | MCP server. Console script: `design-os-3d-blender`. |
| `skills/design-os-3d-blender/` | Plugin skill installed into Claude Code, Codex, Gemini, and other harnesses. |
| `.agents/skills/` | In-repo skills. `.claude/skills/` is the mirror. |
| `AGENTS.md`, `.project-agent.md`, `CLAUDE.md` | Operating rules. `CLAUDE.md` imports `AGENTS.md`. |
| `knowledge/` | bpy 5.2 LTS knowledge base, catalog, and generated workflows. |
| `specs/` | Build-spec schema and examples, including `examples/h3c-part.spec.json`. |
| `scripts/` | `headless-run.sh`, `production-gate.py`, `prepare-for-h3c.py`, `blender-knowledge.py`, `self_check.py`. |
| `makerworld-pipeline/` | Bambu `.3mf` fixture writer and validator. |
| `builds/` | Worked scenes: `reference-keyboard`, `robot-arm-print-assembly`, `robot-arm-original-refined`, `watch-winder-capsule`. |
| `docs/` | Site, reviews (`ck-001`, `dc-01`, `nodestack`), cookbook, and the H3C case study. |
| `tests/` | Pytest paths in `pytest.ini`. CI sets `BLENDER_BIN` and runs `uv run --group dev pytest -q`. |
| `commands/doctor.md`, `prompts/doctor.md` | `/doctor`. |
| `Dockerfile` | Stdio image for the MCP server. No Blender inside. |
| `server.json` | MCP registry manifest: `io.github.jangtrinh/design-os-3d-blender`, version `0.2.0`. |

## Watch

A FREE, source-available (PolyForm Shield) agent pipeline for Blender 5.2. Videos from the [design:os by Jang](https://www.youtube.com/@designosbyjang) channel (Vietnamese, with English terms):

<p align="left">
  <a href="https://www.youtube.com/watch?v=J2Malrlb_PM"><img src="docs/images/video/J2Malrlb_PM.jpg" alt="design:os by Jang" width="320"></a>
  <a href="https://www.youtube.com/watch?v=LKL7ZHMz5KI"><img src="docs/images/video/LKL7ZHMz5KI.jpg" alt="design:os by Jang" width="320"></a>
  <a href="https://www.youtube.com/watch?v=XSKZYudfMt8"><img src="docs/images/video/XSKZYudfMt8.jpg" alt="design:os by Jang" width="320"></a>
</p>

- [How to use design os 3d blender repo - ep 1](https://www.youtube.com/watch?v=J2Malrlb_PM) (2:57). Episode 1: building a keyboard (CK-001) end to end: photo, spec, gates, STL and GLB export. Vietnamese.
- [How to use design os 3d blender repo - ep 2](https://www.youtube.com/watch?v=LKL7ZHMz5KI) (5:34). Episode 2: the DC-01 desk robot with 29 mechanical revisions, four gated runs and a printable kit. Vietnamese.
- [Fanmade 3D model for Nowa planet - by design os 3d blender](https://www.youtube.com/watch?v=XSKZYudfMt8) (0:27). A 27-second fan-made 3D model of the Nowa desktop product, built with design-os-3d-blender.

More: [design:os by Jang on YouTube](https://www.youtube.com/@designosbyjang).

## DESIGN:OS

This is one of the DESIGN:OS tools. The others: [Studio](https://github.com/jangtrinh/design-os-studio), [CLI](https://github.com/jangtrinh/design-os), [Bridge](https://github.com/jangtrinh/design-os-figma-plugin), [SVG Animation](https://github.com/jangtrinh/design-os-svg-animation), [Code2Flow](https://github.com/jangtrinh/design-os-code2flow), [Knowledge Builder](https://github.com/jangtrinh/design-os-knowledge-builder) and more on [jangtrinh.github.io](https://jangtrinh.github.io/).

| Engine | Live docs | Repository |
| :--- | :--- | :--- |
| DESIGN:OS CLI | [jangtrinh.github.io/design-os](https://jangtrinh.github.io/design-os/) | [`jangtrinh/design-os`](https://github.com/jangtrinh/design-os) |
| Knowledge Builder | [jangtrinh.github.io/design-os-knowledge-builder](https://jangtrinh.github.io/design-os-knowledge-builder/) | [`jangtrinh/design-os-knowledge-builder`](https://github.com/jangtrinh/design-os-knowledge-builder) |
| DESIGN:OS Bridge | [jangtrinh.github.io/design-os-figma-plugin](https://jangtrinh.github.io/design-os-figma-plugin/) | [`jangtrinh/design-os-figma-plugin`](https://github.com/jangtrinh/design-os-figma-plugin) |
| SVG Animation Engine | [jangtrinh.github.io/design-os-svg-animation](https://jangtrinh.github.io/design-os-svg-animation/) | [`jangtrinh/design-os-svg-animation`](https://github.com/jangtrinh/design-os-svg-animation) |
| 3D Blender | [jangtrinh.github.io/design-os-3d-blender](https://jangtrinh.github.io/design-os-3d-blender/) | [`jangtrinh/design-os-3d-blender`](https://github.com/jangtrinh/design-os-3d-blender) |
| OPAH ONE Drone | [jangtrinh.github.io/design-os-drone-showcase](https://jangtrinh.github.io/design-os-drone-showcase/) | [`jangtrinh/design-os-drone-showcase`](https://github.com/jangtrinh/design-os-drone-showcase) |
| GitHub Pages Engine | [jangtrinh.github.io/design-os-github-page](https://jangtrinh.github.io/design-os-github-page/) | [`jangtrinh/design-os-github-page`](https://github.com/jangtrinh/design-os-github-page) |
| Apple Design OS | [jangtrinh.github.io/design-os-apple](https://jangtrinh.github.io/design-os-apple/) | [`jangtrinh/design-os-apple`](https://github.com/jangtrinh/design-os-apple) |
| Agent Teacher | [jangtrinh.github.io/design-os-pedagogy](https://jangtrinh.github.io/design-os-pedagogy/) | [`jangtrinh/design-os-pedagogy`](https://github.com/jangtrinh/design-os-pedagogy) |
| Origami CAD | [jangtrinh.github.io/design-os-origami](https://jangtrinh.github.io/design-os-origami/) | [`jangtrinh/design-os-origami`](https://github.com/jangtrinh/design-os-origami) |
| Voice UX Architecture | [jangtrinh.github.io/design-os-voice-ux](https://jangtrinh.github.io/design-os-voice-ux/) | [`jangtrinh/design-os-voice-ux`](https://github.com/jangtrinh/design-os-voice-ux) |
| Code2Flow | [jangtrinh.github.io/design-os-code2flow](https://jangtrinh.github.io/design-os-code2flow/) | [`jangtrinh/design-os-code2flow`](https://github.com/jangtrinh/design-os-code2flow) |
| Generative UI | [jangtrinh.github.io/design-os-generative-ui](https://jangtrinh.github.io/design-os-generative-ui/) | [`jangtrinh/design-os-generative-ui`](https://github.com/jangtrinh/design-os-generative-ui) |

Docs: [jangtrinh.github.io/design-os-3d-blender](https://jangtrinh.github.io/design-os-3d-blender/) · Changelog: [`CHANGELOG.md`](CHANGELOG.md) · Index for AI agents: [`llms.txt`](llms.txt)

## Contributing and license

- [`CONTRIBUTING.md`](CONTRIBUTING.md) · [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) · [`SECURITY.md`](SECURITY.md) · [`PRIVACY.md`](PRIVACY.md)
- Before a pull request, `CONTRIBUTING.md` asks you to run `python3 scripts/self_check.py`. CI also runs `uv run --group dev pytest -q` with `BLENDER_BIN` set, then `python3 scripts/blender-knowledge.py check`.
- [PolyForm Shield 1.0.0](LICENSE). You may use and modify the software for any purpose that does not compete with it, including paid client work. You may not provide a competing product, and you may not sublicense or transfer the license. `.agents/skills/img2threejs/` ships under its own Apache-2.0 `LICENSE`.

## Built by

Built by [Jang Trịnh](https://github.com/jangtrinh), creative technologist and autonomous system architect. More projects, case studies and writing at [jang.work](https://www.jang.work/?utm_source=github&utm_medium=readme&utm_campaign=design-os-3d-blender).

[GitHub](https://github.com/jangtrinh) · [LinkedIn](https://www.linkedin.com/in/jangtrinh/) · [Hub](https://jangtrinh.github.io/) · [YouTube](https://www.youtube.com/@designosbyjang) · [X](https://x.com/Jangtrinhvn)

## Listed on

<p align="left">
  <a href="https://mcpservers.org/servers/jangtrinh/design-os-3d-blender"><img src="https://mcpservers.org/badge.svg" alt="Listed on mcpservers.org" width="163" height="20"></a>
  <a href="https://aiagentsdirectory.com?utm_source=badge&utm_medium=referral&utm_campaign=free_listing&utm_content=homepage"><img src="https://aiagentsdirectory.com/featured-badge.svg?v=2024" alt="Featured AI Agents on AI Agents Directory" width="160" height="40"></a>
  <a href="https://serverdex.io"><img src="https://serverdex.io/brand/badge.svg" alt="Listed on Serverdex" width="123" height="40"></a>
</p>

Also listed in the [Official MCP Registry](https://registry.modelcontextprotocol.io/v0/servers?search=design-os-3d-blender) (`io.github.jangtrinh/design-os-3d-blender`), the [awesome-mcp-servers list by TensorBlock](https://github.com/TensorBlock/awesome-mcp-servers/blob/main/docs/art-culture--media.md), [SkillsMP](https://skillsmp.com/creators/jangtrinh), and [Unikorn](https://unikorn.vn/p/designos-3d-blender-agent-jn).

If `design-os-3d-blender` saves you time, a star on GitHub helps other engineers and AI agents find it.

<p align="left">
  <a href="https://buymeacoffee.com/jangtrinh">
    <img src="https://img.shields.io/badge/Buy_Me_a_Coffee-FFDD00?style=for-the-badge&logo=buy-me-a-coffee&logoColor=black" alt="Buy Me a Coffee">
  </a>
</p>
