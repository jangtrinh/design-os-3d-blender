#!/usr/bin/env python3
"""Design-to-H3C Print Bridge: connects design-os-3d-materials (TripoSG / PartCrafter GLB)
and design-os-3d-blender (.blend / .stl / .obj) directly to Bambu Lab H3C (330x320x325 mm,
SwapTek 9-tool) via Blender 5.2 headless audit + binary mm STL + Bambu-format .3mf + validation.

Usage:
  python3 scripts/prepare-for-h3c.py --input <model.blend|model.glb|partcrafter_dir> \
      --out-dir <out> [--target-max-mm 120] [--ground-z0] [--profile display-smooth]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
DEFAULT_BLENDER = os.environ.get("BLENDER_BIN", "/Applications/Blender.app/Contents/MacOS/Blender")
BLENDER_WORKER = HERE / "h3c_bridge_in_blender.py"
MW_TOOLS = REPO_ROOT / "makerworld-pipeline" / "tools"
MW_VALIDATOR = REPO_ROOT / "makerworld-pipeline" / "scripts" / "validate_bambu_3mf.py"

PROFILES = {
    "functional-mechanical": {
        "material": "PETG / ABS / ASA / PA6-CF (choose by temp & load)",
        "chamber_mode": "Cooling Mode (PETG) or Heating Mode up to 65 C (ABS/ASA/PA/PC)",
        "nozzle_mm": "0.4 mm hardened steel (never 0.2 mm for CF/GF)",
        "wall_order": "Inner/Outer (overhangs) or Outer/Inner (vertical precision)",
        "infill": "Gyroid (never Grid)",
        "support": "Dedicated Support Interface (Top Z Distance = 0 mm) or teardrop/45 deg chamfer",
    },
    "display-smooth": {
        "material": "PLA Basic / Matte (AMS 3H dried 55 C / 12H)",
        "chamber_mode": "Cooling Mode (keep chamber >=10 C below Tg)",
        "nozzle_mm": "0.4 mm body + optional 0.2 mm detail (Multi-Diameter Mode: Initial Layer Height == Layer Height)",
        "wall_order": "Inner/Outer/Inner or Classic walls + 3 wall loops + Scarf Seams",
        "infill": "Cross Hatch or Gyroid (never Grid)",
        "support": "Support for PLA interface (Top Z Distance = 0 mm) or PVA (85 C/18H pre-dry, 70 C print-while-dry, <25% RH)",
    },
    "soft-tpu-flexfeed": {
        "material": "TPU 95A HF / 90A / 85A (1.75 mm) or TPU 75A (2.85 mm slot 8)",
        "chamber_mode": "Cooling Mode; store <20% RH; AMS 3H 75 C/18H idle, 65 C/18H print-while-dry",
        "nozzle_mm": "0.4 mm+ (dedicated 2.85 mm hotend in slot 8 for 75A; cold pull before switching)",
        "wall_order": "Inner/Outer",
        "infill": "Gyroid",
        "support": "Avoid supports; keep slot 6 bypass single-color only",
    },
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--input", required=True, help=".blend, .glb/.gltf, .stl, .obj, or PartCrafter folder")
    ap.add_argument("--out-dir", required=True, help="Output directory for STLs, .3mf, and h3c_print_plan.json")
    ap.add_argument("--name", default=None, help="Base project name (default: input stem)")
    ap.add_argument("--profile", choices=sorted(PROFILES), default="display-smooth")
    ap.add_argument("--target-max-mm", type=float, default=None, help="Scale max bbox dimension to mm (for AI GLB)")
    ap.add_argument("--ground-z0", action="store_true", help="Center X/Y and drop lowest vertex to Z=0")
    ap.add_argument("--voxel-remesh-mm", type=float, default=None, help="Explicit voxel repair size in mm")
    ap.add_argument("--recalc-normals", action="store_true", help="Recalculate outward face normals before audit")
    ap.add_argument("--min-wall-mm", type=float, default=1.2, help="Fail a part whose sampled wall is thinner than this, in mm (default 1.2)")
    ap.add_argument("--max-overhang-deg", type=float, default=45.0)
    ap.add_argument("--brim-margin-mm", type=float, default=5.0)
    ap.add_argument("--blender", default=DEFAULT_BLENDER)
    return ap.parse_args(argv)


def _emit(ok: bool, exit_code: int, **payload) -> int:
    print(("AGENT_OK " if ok else "AGENT_FAIL ") + json.dumps(payload, default=str))
    return exit_code


def main(argv=None) -> int:
    args = parse_args(argv)
    inp = Path(args.input).expanduser().resolve()
    if not inp.exists():
        return _emit(False, 2, error=f"input not found: {inp}")
    blender = args.blender if Path(args.blender).is_file() else shutil.which(args.blender)
    if not blender or not os.access(blender, os.X_OK):
        return _emit(False, 2, error=f"blender binary not found or not executable: {args.blender}")

    out_dir = Path(args.out_dir).expanduser().resolve()
    stl_dir = out_dir / "stls"
    out_dir.mkdir(parents=True, exist_ok=True)
    name = args.name or inp.stem
    blender_report = out_dir / "blender_audit.json"
    blender_report.unlink(missing_ok=True)  # never read the audit of an earlier run

    cmd = [
        blender, "--factory-startup", "--disable-autoexec", "-b",
        "--python-exit-code", "3", "--python", str(BLENDER_WORKER), "--",
        "--input", str(inp), "--stl-dir", str(stl_dir), "--report", str(blender_report),
        "--min-wall-mm", str(args.min_wall_mm),
        "--max-overhang-deg", str(args.max_overhang_deg),
        "--brim-margin-mm", str(args.brim_margin_mm),
    ]
    if args.target_max_mm is not None:
        cmd += ["--target-max-mm", str(args.target_max_mm)]
    if args.ground_z0:
        cmd.append("--ground-z0")
    if args.voxel_remesh_mm is not None:
        cmd += ["--voxel-remesh-mm", str(args.voxel_remesh_mm)]
    if args.recalc_normals:
        cmd.append("--recalc-normals")

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except OSError as exc:
        return _emit(False, 2, error=f"cannot start blender {blender}: {exc.strerror}")
    if proc.returncode != 0 or not blender_report.is_file():
        tail = "\n".join((proc.stdout + proc.stderr).splitlines()[-15:])
        return _emit(False, 3, error=f"blender worker failed (exit {proc.returncode})", tail=tail)

    audit = json.loads(blender_report.read_text(encoding="utf-8"))

    # Package binary STLs into a Bambu-format .3mf bundle
    sys.path.insert(0, str(MW_TOOLS))
    from bambu_3mf_writer import write_fixture  # noqa: E402
    from stl_reader import read_stl  # noqa: E402

    stl_entries = []
    for part in audit["parts"]:
        stl_path = Path(part["stl"]["file"])
        verts, tris = read_stl(str(stl_path))
        stl_entries.append({
            "name": part["id"],
            "vertices": verts,
            "triangles": tris,
            "source_path": str(stl_path),
            "source_sha256": _sha256(stl_path),
        })

    out_3mf = out_dir / f"{name}_h3c.3mf"
    write_fixture(str(out_3mf), stl_entries, plate_count=1)

    # Validate .3mf against Bambu Lab H3C 330x320x325 bed
    val = subprocess.run(
        [sys.executable, str(MW_VALIDATOR), str(out_3mf), "--bed", "330,320,325", "--json"],
        capture_output=True, text=True, check=False,
    )
    val_json = json.loads(val.stdout) if val.stdout.strip().startswith("{") else {"raw": val.stdout, "stderr": val.stderr}
    val_ok = val.returncode == 0

    failed_parts = {p["id"]: p["failed_checks"] for p in audit["parts"] if p["failed_checks"]}

    print_plan = {
        "project": name,
        "target_printer": "Bambu Lab H3C (330x320x325 mm, SwapTek 9-tool, AMS 3H)",
        "profile": args.profile,
        "recommended_settings": PROFILES[args.profile],
        "knowledge_packs": {
            "h3c_operations": "~/Products/jang-knowledge/3d-printing/bambu-lab-h3c/",
            "design_to_print": "~/Products/jang-knowledge/3d-printing/h3c-design-to-print/",
        },
        "artifacts": {
            "bundle_3mf": str(out_3mf),
            "stl_dir": str(stl_dir),
            "blender_audit": str(blender_report),
        },
        "summary": {
            "part_count": audit["part_count"],
            "swaptek_9_tool_ok": audit["swaptek_9_tool_ok"],
            "all_manifold": audit["all_manifold"],
            "all_fit_h3c_bed": audit["all_fit_h3c_bed"],
            "bambu_3mf_valid": val_ok,
        },
        "failed_parts": failed_parts,
        "parts": [
            {
                "id": p["id"],
                "bbox_mm": p["bbox_mm"],
                "manifold_pass": p["manifold_pass"],
                "bed_fit_h3c_pass": p["bed_fit_h3c_pass"],
                "overhang_area_pct": p["overhang_area_pct"],
                "min_wall_mm_measured": p["min_wall_mm_measured"],
                "failed_checks": p["failed_checks"],
                "suggested_swaptek_slot": (i + 1) if i < 7 else (9 if i == 7 else 8),
            }
            for i, p in enumerate(audit["parts"])
        ],
        "bambu_3mf_validation": val_json,
        "human_preprint_gate": [
            "Open .3mf or stls/ in Bambu Studio (GUI) with Bambu Lab H3C profile; verify tool/material mapping",
            "Wash H3C Textured PEI plate with warm water + oil-free dish detergent (water-film test; no acetone)",
            "Dry hygroscopic filaments per AMS 3H table before slicing; set Gyroid/Cross Hatch infill (never Grid)",
            "Watch Layer 1 visually before leaving printer unattended",
        ],
    }
    plan_path = out_dir / "h3c_print_plan.json"
    plan_path.write_text(json.dumps(print_plan, indent=2) + "\n", encoding="utf-8")

    overall_ok = (
        not failed_parts
        and audit["all_manifold"]
        and audit["all_fit_h3c_bed"]
        and audit["swaptek_9_tool_ok"]
        and val_ok
    )
    return _emit(
        overall_ok, 0 if overall_ok else 1,
        plan=str(plan_path), bundle_3mf=str(out_3mf),
        summary=print_plan["summary"], failed_parts=failed_parts,
    )


if __name__ == "__main__":
    raise SystemExit(main())
