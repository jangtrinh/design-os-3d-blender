"""Wall thickness and overhang SCREENS.

Wall screen promoted from builds/robot-arm-print-assembly/scripts/audit-meshes.py
(ray from each face centroid along -normal, accepted only when the hit normal
opposes the source normal). Overhang promoted from
scripts/verify-3dprint-tolerances.py analyze_3dprint_geometry (face-area share
whose normal falls within max_overhang_deg of the build-down direction).

NEITHER IS A PROOF. The wall screen samples face centroids above an area
threshold, so a thin region with no sampled centroid is invisible to it, and a
narrow rib can read thicker than its true minimum. The overhang figure is a
geometric share of area, not a printability verdict; bridging, supports and
slicer settings are outside this gate entirely.
"""
from __future__ import annotations

import math

from . import meshprep
from .report import check
from .spec import NOT_GATING_NOTE

MIN_FACE_AREA_MM2 = 0.3   # same threshold as the promoted audit
MAX_RAY_MM = 50.0
EPS_MM = 1e-4


def _wall_sample_details(bm):
    tri = meshprep.triangulated(bm)
    positive = []
    primary = []
    for f in tri.faces:
        area = f.calc_area()
        if area <= 0.0 or f.normal.length_squared == 0.0:
            continue
        positive.append(f)
        if area >= MIN_FACE_AREA_MM2:
            primary.append(f)

    if primary:
        selected = primary
        mode = "area-threshold"
        active_threshold = MIN_FACE_AREA_MM2
    elif positive:
        # Bounded fallback for finely faceted but non-degenerate closed surfaces:
        # use the exact same opposing-normal ray predicate on every positive-area
        # triangle only when the primary area threshold selected none.
        selected = positive
        mode = "all-positive-faces-fallback"
        active_threshold = 0.0
    else:
        selected = []
        mode = "no-positive-faces"
        active_threshold = None

    out = []
    if selected:
        from mathutils import Vector
        min_x = min(v.co.x for v in tri.verts)
        max_x = max(v.co.x for v in tri.verts)
        min_y = min(v.co.y for v in tri.verts)
        max_y = max(v.co.y for v in tri.verts)
        min_z = min(v.co.z for v in tri.verts)
        max_z = max(v.co.z for v in tri.verts)
        center = Vector(((min_x + max_x) * 0.5, (min_y + max_y) * 0.5, (min_z + max_z) * 0.5))
        for v in tri.verts:
            v.co -= center
        tree = meshprep.bvh(tri)
        for f in selected:
            n = f.normal
            pt = f.calc_center_median()
            hit, hn, _idx, dist = tree.ray_cast(pt - n * EPS_MM, -n, MAX_RAY_MM)
            if hit is not None and hn.dot(n) < -0.5:
                out.append(dist + EPS_MM)
    details = {
        "wall_sampling_mode": mode,
        "wall_primary_face_area_threshold_mm2": MIN_FACE_AREA_MM2,
        "wall_face_area_threshold_mm2": active_threshold,
        "wall_triangulated_faces": len(tri.faces),
        "wall_positive_area_faces": len(positive),
        "wall_candidate_faces": len(selected),
        "wall_sampling_frame": "bbox-centered-mm",
    }
    tri.free()
    out.sort()
    return out, details


def wall_samples(bm):
    """Backward-compatible list-only wall sample API."""
    return _wall_sample_details(bm)[0]


def wall_checks(bm, min_wall_mm, prefix=""):
    samples, sampling = _wall_sample_details(bm)
    measured = {"wall_ray_samples": len(samples),
                "wall_min_mm": samples[0] if samples else None,
                "wall_p01_mm": samples[int(len(samples) * 0.01)] if samples else None}
    measured.update(sampling)
    if min_wall_mm is None:
        return [check(prefix + "wall_thickness_screen", "skip", measured, None,
                      "spec declares no min_wall_mm")], measured
    if not samples:
        return [check(prefix + "wall_thickness_screen", "fail", measured, min_wall_mm,
                      "no opposing-face ray hit; thickness could not be sampled at all "
                      "(mode=%s, active face-area threshold=%s mm^2, primary=%g mm^2)"
                      % (sampling["wall_sampling_mode"],
                         sampling["wall_face_area_threshold_mm2"], MIN_FACE_AREA_MM2)
                      )], measured
    ok = measured["wall_min_mm"] >= min_wall_mm
    if sampling["wall_sampling_mode"] == "all-positive-faces-fallback":
        note = ("SCREEN fallback: no nondegenerate triangle met the primary %g mm^2 "
                "threshold; centroid rays sampled all positive-area triangles using "
                "the same opposing-normal predicate (active threshold > 0 mm^2). "
                "Not an exhaustive thickness proof." % MIN_FACE_AREA_MM2)
    else:
        note = ("SCREEN: centroid ray sampling of faces >= %g mm^2, not an exhaustive "
                "thickness proof" % MIN_FACE_AREA_MM2)
    return [check(prefix + "wall_thickness_screen", "pass" if ok else "fail",
                  {"min_mm": round(measured["wall_min_mm"], 4),
                   "p01_mm": round(measured["wall_p01_mm"], 4),
                   "samples": len(samples),
                   "mode": sampling["wall_sampling_mode"],
                   "face_area_threshold_mm2": sampling["wall_face_area_threshold_mm2"]},
                  {"min_wall_mm": min_wall_mm}, note)], measured


def overhang_checks(bm, orientation_up="+z", max_overhang_deg=45.0,
                    max_area_pct=None, prefix=""):
    up = meshprep.axis_vector(orientation_up)
    down = -up
    cos_t = math.cos(math.radians(max_overhang_deg))
    total = over = 0.0
    for f in bm.faces:
        a = f.calc_area()
        total += a
        n = f.normal
        if n.length_squared and n.normalized().dot(down) > cos_t:
            over += a
    pct = (over / total * 100.0) if total > 0 else 0.0
    measured = {"overhang_area_pct": pct, "orientation_up": orientation_up,
                "max_overhang_deg": max_overhang_deg}
    note = ("SCREEN: share of surface area whose normal is within %g deg of the "
            "build-down direction. Not a printability verdict." % max_overhang_deg)
    if max_area_pct is None:
        return [check(prefix + "overhang_area_pct", "info", round(pct, 3), None,
                      note + " No max_overhang_area_pct declared, so informational only."
                      )], measured
    return [check(prefix + "overhang_area_pct", "pass" if pct <= max_area_pct else "fail",
                  round(pct, 3), {"max_pct": max_area_pct}, note)], measured


def floating_cantilever_checks(
    bm,
    orientation_up="+z",
    allow_floating_inlay_z_mm=None,
    max_floating_edges=0,
    prefix="",
    gating=True,
):
    """Detect unsupported horizontal/near-horizontal convex downward lip edges.

    Triangulates a non-destructive copy of bm so n-gon side walls cannot hide
    cutout lips, then checks manifold edges with:
      - length >= 1.5 mm
      - edge midpoint print height Z_print in [0.4 mm, zspan - 0.25 mm)
      - average adjacent face normal nz < -0.15 along orientation_up
      - all adjacent face vertices >= edge_z - 0.05 mm
      - convex dihedral edge (both adjacent faces lie inward of the other)
      - downward BVH raycast air_below > 0.4 mm
    Multi-color SwapTek backing seams at allow_floating_inlay_z_mm (+-0.12 mm)
    are excluded when configured.
    """
    up = meshprep.axis_vector(orientation_up)
    down = -up
    tri = meshprep.triangulated(bm)
    floating_edges = []
    inlay_seam_edges = []
    zspan = 0.0

    if tri.verts:
        zs_all = [v.co.dot(up) for v in tri.verts]
        zmin = min(zs_all)
        zspan = max(zs_all) - zmin
        tree = meshprep.bvh(tri)
        ray_max = max(zspan + 5.0, 500.0)

        for e in tri.edges:
            if not e.is_manifold or len(e.link_faces) != 2:
                continue
            elen = e.calc_length()
            if elen < 1.5:
                continue
            v0, v1 = e.verts
            z0 = v0.co.dot(up) - zmin
            z1 = v1.co.dot(up) - zmin
            edge_z = 0.5 * (z0 + z1)
            if edge_z < 0.4 or edge_z >= zspan - 0.25:
                continue

            f0, f1 = e.link_faces
            n0, n1 = f0.normal, f1.normal
            if n0.length_squared == 0.0 or n1.length_squared == 0.0:
                continue
            n0u, n1u = n0.normalized(), n1.normalized()
            avg_nz = 0.5 * (n0u + n1u).dot(up)
            if avg_nz >= -0.15:
                continue

            if any((v.co.dot(up) - zmin) < edge_z - 0.05 for f in e.link_faces for v in f.verts):
                continue

            mid = 0.5 * (v0.co + v1.co)
            c0, c1 = f0.calc_center_median(), f1.calc_center_median()
            if not ((c1 - mid).dot(n0u) < -1e-4 and (c0 - mid).dot(n1u) < -1e-4):
                continue

            h_out = (n0u + n1u) - (n0u + n1u).dot(up) * up
            h_in = -h_out.normalized() * 0.05 if h_out.length > 1e-6 else (up * 0.0)
            hit_a = tree.ray_cast(mid + down * 0.06, down, ray_max)
            air_a = hit_a[3] + 0.06 if hit_a[0] is not None else edge_z
            hit_b = tree.ray_cast(mid + h_in + down * 0.06, down, ray_max)
            air_b = hit_b[3] + 0.06 if hit_b[0] is not None else edge_z
            air_below = min(edge_z, air_a, air_b)
            if air_below <= 0.4:
                continue

            rec = {
                "length_mm": round(elen, 3),
                "z_print_mm": round(edge_z, 3),
                "avg_nz": round(avg_nz, 3),
                "air_below_mm": round(air_below, 3),
                "mid_mm": [round(mid.x, 2), round(mid.y, 2), round(mid.z, 2)],
            }
            if (
                allow_floating_inlay_z_mm is not None
                and abs(edge_z - float(allow_floating_inlay_z_mm)) <= 0.12
            ):
                inlay_seam_edges.append(rec)
            else:
                floating_edges.append(rec)

    tri.free()
    measured = {
        "floating_cantilever_edges": len(floating_edges),
        "floating_cantilever_inlay_seam_edges_excluded": len(inlay_seam_edges),
        "floating_cantilever_samples": floating_edges[:10],
    }
    note = (
        "Convex downward lip edges >=1.5mm at Z_print>=0.4mm (excluding top "
        "0.25mm) with avg nz<-0.15, all adj verts >= edge_z-0.05, and "
        "downward BVH air_below>0.4mm."
    )
    if allow_floating_inlay_z_mm is not None:
        note += " Excluded %d multi-color inlay seam edge(s) near Z_print=%.2f mm." % (
            len(inlay_seam_edges), float(allow_floating_inlay_z_mm)
        )
    if not gating:
        limit = None if max_floating_edges is None else {"max_edges": int(max_floating_edges)}
        return [check(prefix + "floating_cantilever", "info", len(floating_edges), limit,
                      "%s %s" % (note, NOT_GATING_NOTE))], measured
    if max_floating_edges is None:
        return [check(prefix + "floating_cantilever", "info", len(floating_edges), None,
                      note + " Informational only (allow_floating_cantilever set)."
                      )], measured
    ok = len(floating_edges) <= int(max_floating_edges)
    return [check(prefix + "floating_cantilever", "pass" if ok else "fail",
                  len(floating_edges), {"max_edges": int(max_floating_edges)},
                  note)], measured
