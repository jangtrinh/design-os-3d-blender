# `design-os-3d-blender` Prompt & CLI Cookbook

Copy-paste recipes for **DESIGN:OS 3D Blender Agent** (`skills/design-os-3d-blender/SKILL.md`).

---

## 1. Generate & Scaffold

> "Generate a parametric 24-tooth helical gear and mounting bracket in headless Blender and export glTF + STL artifacts."

## 2. Audit & Verify

> "Build an interactive Three.js CAD viewer page with exploded-view scrubbing, wireframe toggle, and orthographic camera presets."

## 3. Export & Automate

> "Audit the exported mesh topology for non-manifold edges, zero-area faces, and bounding-box dimensional tolerances."

---

## 4. CLI & Diagnostic Commands

```bash
# Check that the plugin files are in place (does not look at a model)
python3 scripts/self_check.py

# Run a Blender script in the background and get an honest exit code
bash scripts/headless-run.sh build_part.py

# Check a part against its build spec and export the STL files
python3 scripts/production-gate.py --scene part.blend --spec part.spec.json --report gate-report.json --export-dir stl

# Pack a part for the Bambu Lab H3C
python3 scripts/prepare-for-h3c.py --input part.blend --out-dir h3c --min-wall-mm 1.2
```
