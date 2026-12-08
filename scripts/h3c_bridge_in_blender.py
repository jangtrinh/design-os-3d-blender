"""Blender-side worker for scripts/prepare-for-h3c.py.

Imports .blend, .glb/.gltf, .stl, .obj, or a PartCrafter multi-part folder,
optionally normalizes scale/grounding/repair, runs production_gate topology,
overhang, wall, and H3C (330x320x325 mm) bed-fit predicates, and writes binary
millimetre STLs per mesh part. Never modifies source files in place.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

from production_gate import (  # noqa: E402
    bed_fit,
    export_roundtrip,
    meshprep,
    topology,
    walls_overhang,
)


def parse_args(argv):
    ap = argparse.ArgumentParser(prog="h3c-bridge(blender)")
    ap.add_argument("--input", required=True)
    ap.add_argument("--stl-dir", required=True)
    ap.add_argument("--report", required=True)
    ap.add_argument("--target-max-mm", type=float, default=None)
    ap.add_argument("--ground-z0", action="store_true")
    ap.add_argument("--voxel-remesh-mm", type=float, default=None)
    ap.add_argument("--recalc-normals", action="store_true")
    ap.add_argument("--min-wall-mm", type=float, default=None)
    ap.add_argument("--max-overhang-deg", type=float, default=45.0)
    ap.add_argument("--brim-margin-mm", type=float, default=5.0)
    return ap.parse_args(argv)


def _clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0


def _import_one(path):
    ext = os.path.splitext(path)[1].lower()
    before = set(bpy.data.objects)
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".stl":
        bpy.ops.wm.stl_import(filepath=path, global_scale=0.001)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path)
    else:
        raise ValueError("Unsupported mesh format: %s" % ext)
    added = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    stem = os.path.splitext(os.path.basename(path))[0]
    if len(added) == 1:
        added[0].name = stem
    return added


def _load_inputs(src_path):
    if os.path.isdir(src_path):
        _clear_scene()
        entries = sorted(
            f for f in os.listdir(src_path)
            if os.path.splitext(f)[1].lower() in (".glb", ".gltf", ".stl", ".obj")
            and not f.endswith("_parts.glb")
        )
        if not entries:
            raise ValueError("No mesh files found in directory: %s" % src_path)
        for name in entries:
            _import_one(os.path.join(src_path, name))
    elif src_path.lower().endswith(".blend"):
        bpy.ops.wm.open_mainfile(filepath=src_path)
    else:
        _clear_scene()
        _import_one(src_path)
    return sorted(
        [o for o in bpy.data.objects if o.type == "MESH" and not o.hide_viewport],
        key=lambda o: o.name,
    )


def _world_bbox_m(objs):
    mins = Vector((float("inf"), float("inf"), float("inf")))
    maxs = Vector((float("-inf"), float("-inf"), float("-inf")))
    deps = bpy.context.evaluated_depsgraph_get()
    for obj in objs:
        ev = obj.evaluated_get(deps)
        for corner in ev.bound_box:
            wc = ev.matrix_world @ Vector(corner)
            for i in range(3):
                mins[i] = min(mins[i], wc[i])
                maxs[i] = max(maxs[i], wc[i])
    return mins, maxs


def _normalize_assembly(objs, target_max_mm, ground_z0):
    if not objs:
        return
    mins, maxs = _world_bbox_m(objs)
    span_m = max(maxs.x - mins.x, maxs.y - mins.y, maxs.z - mins.z)
    if target_max_mm is not None and span_m > 0.0:
        factor = (target_max_mm / 1000.0) / span_m
        for obj in objs:
            obj.scale = obj.scale * factor
            obj.location = obj.location * factor
        bpy.context.view_layer.update()
        mins, maxs = _world_bbox_m(objs)
    if ground_z0:
        cx = (mins.x + maxs.x) * 0.5
        cy = (mins.y + maxs.y) * 0.5
        dz = -mins.z
        for obj in objs:
            obj.location.x -= cx
            obj.location.y -= cy
            obj.location.z += dz
        bpy.context.view_layer.update()


def _repair_mesh(obj, voxel_remesh_mm, recalc_normals):
    if voxel_remesh_mm is not None:
        mod = obj.modifiers.new(name="H3C_VoxelRepair", type="REMESH")
        mod.mode = "VOXEL"
        mod.voxel_size = voxel_remesh_mm / 1000.0
        mod.use_smooth_shade = False
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=mod.name)
    if recalc_normals:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()


def _slug(name):
    s = re.sub(r"[^a-zA-Z0-9_-]+", "_", name).strip("_")
    return s or "part"


def _tris_from_bm(bm):
    tri = meshprep.triangulated(bm)
    out = [(f.verts[0].co.copy(), f.verts[1].co.copy(), f.verts[2].co.copy())
           for f in tri.faces if len(f.verts) == 3]
    tri.free()
    return out


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parse_args(argv)
    os.makedirs(args.stl_dir, exist_ok=True)
    objs = _load_inputs(args.input)
    if not objs:
        raise RuntimeError("No visible mesh objects found in %s" % args.input)

    _normalize_assembly(objs, args.target_max_mm, args.ground_z0)

    spec = {"printer_preset": "bambu-lab-h3c", "brim_margin_mm": args.brim_margin_mm}
    parts_out = []
    used_slugs = set()

    for idx, obj in enumerate(objs):
        if args.voxel_remesh_mm is not None or args.recalc_normals:
            _repair_mesh(obj, args.voxel_remesh_mm, args.recalc_normals)
        bm = meshprep.evaluated_mm_bmesh(obj)
        topo_c, topo_m = topology.evaluate(bm, expected_shells=1)
        bed_c, bed_m = bed_fit.checks(bm, {}, spec)
        wall_c, wall_m = walls_overhang.wall_checks(bm, args.min_wall_mm)
        oh_c, oh_m = walls_overhang.overhang_checks(bm, "+z", args.max_overhang_deg, None)

        slug = _slug(obj.name)
        if slug in used_slugs:
            slug = "%s_%02d" % (slug, idx)
        used_slugs.add(slug)
        stl_path = os.path.join(args.stl_dir, slug + ".stl")
        stl_info = export_roundtrip.write_stl(_tris_from_bm(bm), stl_path)
        bm.free()

        all_checks = topo_c + bed_c + wall_c + oh_c
        failed = [c["name"] for c in all_checks if c["status"] == "fail"]
        parts_out.append({
            "id": slug,
            "object": obj.name,
            "stl": stl_info,
            "bbox_mm": bed_m["footprint_mm"],
            "manifold_pass": not any(c["status"] == "fail" for c in topo_c),
            "bed_fit_h3c_pass": not any(c["status"] == "fail" for c in bed_c),
            "overhang_area_pct": oh_m.get("overhang_area_pct"),
            "min_wall_mm_measured": wall_m.get("min_wall_mm"),
            "failed_checks": failed,
            "checks": all_checks,
        })

    result = {
        "input": os.path.abspath(args.input),
        "part_count": len(parts_out),
        "swaptek_9_tool_ok": len(parts_out) <= 9,
        "all_manifold": all(p["manifold_pass"] for p in parts_out),
        "all_fit_h3c_bed": all(p["bed_fit_h3c_pass"] for p in parts_out),
        "parts": parts_out,
    }
    with open(args.report, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)
    print("AGENT_OK " + json.dumps({"parts": len(parts_out), "all_manifold": result["all_manifold"],
                                    "all_fit_h3c_bed": result["all_fit_h3c_bed"]}))


if __name__ == "__main__":
    main()
