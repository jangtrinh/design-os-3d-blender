"""Bed-fit preflight: does a part's measured footprint (plus brim margin) and
height fit inside a target printer's build volume, in the orientation it is
modelled?

Uses meshprep.bbox_mm (already the oracle for dimensions.py) -- no slicer, no
new geometry sampling. This is a DESIGN-TIME SCREEN, not print-success
evidence: report.standing_exclusions already states no slicer ran.
"""
from __future__ import annotations

import math
from typing import Sequence

from . import meshprep
from .report import check
from .spec import (
    A1_MINI_VOLUME_MM,
    DEFAULT_VOLUME_MM,
    H3C_VOLUME_MM,
    NOT_GATING_NOTE,
    gates_print_pose,
    resolve_print_volume_mm as _resolve_volume,
)

DEFAULT_BRIM_MARGIN_MM = 5.0


def _cross_2d(o: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _convex_hull_2d(points: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    pts = sorted({(round(float(x), 6), round(float(y), 6)) for x, y in points})
    if len(pts) <= 1:
        return pts
    lower: list[tuple[float, float]] = []
    for p in pts:
        while len(lower) >= 2 and _cross_2d(lower[-2], lower[-1], p) <= 0.0:
            lower.pop()
        lower.append(p)
    upper: list[tuple[float, float]] = []
    for p in reversed(pts):
        while len(upper) >= 2 and _cross_2d(upper[-2], upper[-1], p) <= 0.0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _point_to_segment_dist_and_outward(
    px: float,
    py: float,
    ax: float,
    ay: float,
    bx: float,
    by: float,
) -> tuple[float, tuple[float, float]]:
    dx, dy = bx - ax, by - ay
    seg_len2 = dx * dx + dy * dy
    if seg_len2 <= 1e-12:
        vx, vy = px - ax, py - ay
        d = math.hypot(vx, vy)
        return d, ((round(vx / d, 4), round(vy / d, 4)) if d > 1e-12 else (1.0, 0.0))
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg_len2))
    qx, qy = ax + t * dx, ay + t * dy
    vx, vy = px - qx, py - qy
    d = math.hypot(vx, vy)
    if d > 1e-12:
        return d, (round(vx / d, 4), round(vy / d, 4))
    seg_len = math.sqrt(seg_len2)
    return 0.0, (round(dy / seg_len, 4), round(-dx / seg_len, 4))


def compute_com_and_stability(
    verts: Sequence[Sequence[float]],
    faces: Sequence[Sequence[int]],
    z_tol: float = 0.35,
) -> dict:
    """Compute closed-mesh 3D center of mass, support-base stability margin, and tipping angle."""
    if not verts:
        return {
            "com_mm": [0.0, 0.0, 0.0],
            "com_height_mm": 0.0,
            "stability_margin_mm": 0.0,
            "tipping_angle_deg": 0.0,
            "fall_direction_xy": [0.0, 0.0],
            "base_hull_vertices": 0,
            "volume_mm3": 0.0,
        }

    ref = (float(verts[0][0]), float(verts[0][1]), float(verts[0][2]))
    z_min = min(float(v[2]) for v in verts)

    total_vol6 = 0.0
    mx6 = 0.0
    my6 = 0.0
    mz6 = 0.0
    for f in faces:
        if len(f) < 3:
            continue
        v0 = verts[f[0]]
        x0, y0, z0 = float(v0[0]) - ref[0], float(v0[1]) - ref[1], float(v0[2]) - ref[2]
        for i in range(1, len(f) - 1):
            v1 = verts[f[i]]
            v2 = verts[f[i + 1]]
            x1, y1, z1 = float(v1[0]) - ref[0], float(v1[1]) - ref[1], float(v1[2]) - ref[2]
            x2, y2, z2 = float(v2[0]) - ref[0], float(v2[1]) - ref[1], float(v2[2]) - ref[2]
            cx1 = y1 * z2 - z1 * y2
            cy1 = z1 * x2 - x1 * z2
            cz1 = x1 * y2 - y1 * x2
            v6 = x0 * cx1 + y0 * cy1 + z0 * cz1
            total_vol6 += v6
            mx6 += v6 * (x0 + x1 + x2) * 0.25
            my6 += v6 * (y0 + y1 + y2) * 0.25
            mz6 += v6 * (z0 + z1 + z2) * 0.25

    if abs(total_vol6) > 1e-6:
        cx = ref[0] + mx6 / total_vol6
        cy = ref[1] + my6 / total_vol6
        cz = ref[2] + mz6 / total_vol6
        volume_mm3 = abs(total_vol6) / 6.0
    else:
        n = float(len(verts))
        cx = sum(float(v[0]) for v in verts) / n
        cy = sum(float(v[1]) for v in verts) / n
        cz = sum(float(v[2]) for v in verts) / n
        volume_mm3 = 0.0

    base_pts = [(float(v[0]), float(v[1])) for v in verts if float(v[2]) <= z_min + z_tol]
    hull = _convex_hull_2d(base_pts)

    if len(hull) == 0:
        margin_mm = 0.0
        fall_dir = (0.0, 0.0)
    elif len(hull) == 1:
        vx, vy = cx - hull[0][0], cy - hull[0][1]
        dist = math.hypot(vx, vy)
        margin_mm = -dist
        fall_dir = (round(vx / dist, 4), round(vy / dist, 4)) if dist > 1e-12 else (1.0, 0.0)
    elif len(hull) == 2:
        dist, fall_dir = _point_to_segment_dist_and_outward(
            cx, cy, hull[0][0], hull[0][1], hull[1][0], hull[1][1]
        )
        margin_mm = -dist
    else:
        inside = True
        min_inward = float("inf")
        best_out_dir = (0.0, 0.0)
        m = len(hull)
        for i in range(m):
            ax, ay = hull[i]
            bx, by = hull[(i + 1) % m]
            dx, dy = bx - ax, by - ay
            seg_len = math.hypot(dx, dy)
            if seg_len <= 1e-12:
                continue
            signed_in = ((cx - ax) * (-dy) + (cy - ay) * dx) / seg_len
            if signed_in < -1e-9:
                inside = False
            if signed_in < min_inward:
                min_inward = signed_in
                best_out_dir = (round(dy / seg_len, 4), round(-dx / seg_len, 4))
        if inside:
            margin_mm = max(0.0, min_inward)
            fall_dir = best_out_dir
        else:
            min_out_dist = float("inf")
            for i in range(m):
                ax, ay = hull[i]
                bx, by = hull[(i + 1) % m]
                d, odir = _point_to_segment_dist_and_outward(cx, cy, ax, ay, bx, by)
                if d < min_out_dist:
                    min_out_dist = d
                    best_out_dir = odir
            margin_mm = -min_out_dist
            fall_dir = best_out_dir

    com_height_mm = max(cz - z_min, 0.0)
    tipping_angle_deg = math.degrees(math.atan2(margin_mm, max(com_height_mm, 1e-6)))
    return {
        "com_mm": [round(cx, 3), round(cy, 3), round(cz, 3)],
        "com_height_mm": round(com_height_mm, 3),
        "stability_margin_mm": round(margin_mm, 3),
        "tipping_angle_deg": round(tipping_angle_deg, 2),
        "fall_direction_xy": [fall_dir[0], fall_dir[1]],
        "base_hull_vertices": len(hull),
        "volume_mm3": round(volume_mm3, 2),
    }


def _resolve(part, spec, field, default):
    """part override > spec > default."""
    if field in part:
        return part[field], "part"
    if field in spec:
        return spec[field], "spec"
    return default, "default"


def _fits_xy(footprint_xy, usable_xy):
    """Sorted-footprint comparison: a 90 deg in-plane rotation is allowed
    (the slicer may swap X/Y), diagonal placement is not. Strict '<' so a
    footprint exactly flush with the usable edge is not called a fit."""
    fp = sorted(footprint_xy)
    us = sorted(usable_xy)
    return fp[0] < us[0] and fp[1] < us[1]


def checks(bm, part, spec, prefix=""):
    dims = meshprep.bbox_mm(bm)
    footprint_xy, height = dims[:2], dims[2]
    min_xy = min(footprint_xy)
    equiv_d = (
        math.sqrt(footprint_xy[0] * footprint_xy[1])
        if footprint_xy[0] > 0.0 and footprint_xy[1] > 0.0
        else 0.0
    )
    allow_slender = bool(part.get("allow_slender_upright"))
    gating = gates_print_pose(part, spec)

    def pose_status(ok):
        return ("pass" if ok else "fail") if gating else "info"

    def pose_note(text):
        return text if gating else "%s; %s" % (text, NOT_GATING_NOTE)

    slender_bad = (
        not allow_slender
        and height >= 25.0
        and (
            (min_xy > 0.0 and (height / min_xy) >= 8.0)
            or (equiv_d > 0.0 and (height / equiv_d) >= 5.0)
        )
    )
    slender_ok = not slender_bad
    volume, vol_source = _resolve_volume(part, spec)
    margin, _margin_source = _resolve(part, spec, "brim_margin_mm", DEFAULT_BRIM_MARGIN_MM)
    volume = [float(v) for v in volume]
    margin = float(margin)
    usable_xy = [volume[0] - 2.0 * margin, volume[1] - 2.0 * margin]
    fp_ok = _fits_xy(footprint_xy, usable_xy)
    ht_ok = height < volume[2]
    measured = {"bed_volume_mm": volume, "footprint_mm": [round(d, 4) for d in dims],
                "brim_margin_mm": margin,
                "slender_aspect": round(height / equiv_d, 4) if equiv_d > 0.0 else None}
    out = [
        check(prefix + "bed_fit_footprint_mm", "pass" if fp_ok else "fail",
              [round(d, 4) for d in footprint_xy],
              {"bed_xy_mm": volume[:2], "brim_margin_mm": margin,
               "usable_xy_mm": [round(u, 4) for u in usable_xy]},
              "sorted footprint vs sorted usable bed X/Y (bed minus 2x brim margin); "
              "90 deg in-plane rotation allowed, diagonal placement is not; "
              "no slicer ran, this is a design-time SCREEN"),
        check(prefix + "bed_fit_height_mm", "pass" if ht_ok else "fail",
              round(height, 4), {"bed_z_mm": volume[2]},
              "part height (Z axis, not swappable) vs bed Z; no slicer ran"),
        check(prefix + "bed_fit_slender_orientation", pose_status(slender_ok),
              {"height_mm": round(height, 4), "min_xy_mm": round(min_xy, 4),
               "equiv_diam_mm": round(equiv_d, 4)},
              {"max_aspect_h_over_equiv_d": 5.0, "max_aspect_h_over_min_xy": 8.0,
               "min_height_mm": 25.0, "allow_slender_upright": allow_slender},
              pose_note("disallow slender vertical pillars/blades unless allow_slender_upright=true; "
                        "rotate flat onto widest <=45 deg face")),
        check(prefix + "bed_fit_volume_source", "info", vol_source, None,
              "print_volume_mm resolved from %s (part override > spec > "
              "default %s)" % (vol_source, list(DEFAULT_VOLUME_MM))),
    ]
    a1_usable_xy = [A1_MINI_VOLUME_MM[0] - 2.0 * margin, A1_MINI_VOLUME_MM[1] - 2.0 * margin]
    a1_ok = _fits_xy(footprint_xy, a1_usable_xy) and height < A1_MINI_VOLUME_MM[2]
    out.append(check(
        prefix + "bed_fit_a1_mini_compatible", "info", a1_ok,
        {"bed_mm": list(A1_MINI_VOLUME_MM), "brim_margin_mm": margin},
        "informational only, never fails the gate: does footprint + brim "
        "margin and height fit an A1 mini (%s mm) bed"
        % (list(A1_MINI_VOLUME_MM),)))
    h3c_usable_xy = [H3C_VOLUME_MM[0] - 2.0 * margin, H3C_VOLUME_MM[1] - 2.0 * margin]
    h3c_ok = _fits_xy(footprint_xy, h3c_usable_xy) and height < H3C_VOLUME_MM[2]
    out.append(check(
        prefix + "bed_fit_h3c_compatible", "info", h3c_ok,
        {"bed_mm": list(H3C_VOLUME_MM), "brim_margin_mm": margin},
        "informational only, never fails the gate: does footprint + brim "
        "margin and height fit a Bambu Lab H3C (%s mm) bed"
        % (list(H3C_VOLUME_MM),)))

    if bm is not None and hasattr(bm, "verts") and hasattr(bm, "faces"):
        raw_verts = [tuple(float(v.co[k]) for k in range(3)) for v in bm.verts]
        raw_faces = [tuple(int(v.index) for v in f.verts) for f in bm.faces]
        com_stats = compute_com_and_stability(raw_verts, raw_faces)
        measured["com_stability"] = com_stats
        com_ok = (com_stats["stability_margin_mm"] > 0.0) and (
            allow_slender or height < 25.0 or com_stats["tipping_angle_deg"] >= 10.0
        )
        out.append(check(
            prefix + "bed_fit_com_stability",
            pose_status(com_ok),
            com_stats,
            {"min_stability_margin_mm": 0.0, "min_tipping_angle_deg_if_tall": 10.0,
             "min_height_mm": 25.0, "allow_slender_upright": allow_slender},
            pose_note("closed-mesh COM projection onto Layer-1 convex hull base; "
                      "fails on negative margin (toppling) or narrow tipping angle (<10 deg when H>=25mm)")))
    else:
        out.append(check(
            prefix + "bed_fit_com_stability", "info", "skipped_no_mesh",
            None, "COM stability skipped when caller provides bbox-only mock without verts/faces"))
    return out, measured
