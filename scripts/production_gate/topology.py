"""Manifold / shell / volume predicates.

Promoted from knowledge/60-pipeline/3d-printing.md print_audit (non-manifold,
non-contiguous, wire, loose, zero-area, BVH self-intersection, shell flood fill,
signed volume) and builds/robot-arm-print-assembly/scripts/audit-meshes.py
(component walk). Kept non-destructive: the source mesh is never rewritten, and
no clean-up ops run before counting, so a defect cannot be silently repaired.
"""
from __future__ import annotations

import math

from . import meshprep
from .report import check

ZERO_AREA_MM2 = 1e-8  # mm^2; a triangle this small is degenerate at print scale
MIN_SHELL_VOLUME_MM3 = 1e-6  # mm^3; below this the sign of a shell volume is rounding noise
INSIDE_STEP_MM = 1e-3  # mm; far above float32 rounding, far below any printable wall


def _self_intersection_pairs(bm, limit=200):
    tri = meshprep.triangulated(bm)
    tree = meshprep.bvh(tri)
    pairs = set()
    for i, j in tree.overlap(tree):
        if i == j:
            continue
        a, b = (i, j) if i < j else (j, i)
        if (a, b) in pairs:
            continue
        fa, fb = tri.faces[a], tri.faces[b]
        if {v.index for v in fa.verts} & {v.index for v in fb.verts}:
            continue  # face-adjacent pairs always "overlap"; not a defect
        pairs.add((a, b))
        if len(pairs) >= limit:
            break
    tri.free()
    return sorted(pairs)


def _shells(bm):
    """Faces grouped by edge connectivity, one list per separate surface."""
    seen, shells = set(), []
    for f in bm.faces:
        if f.index in seen:
            continue
        shell = [f]
        seen.add(f.index)
        for cur in shell:
            for e in cur.edges:
                for nf in e.link_faces:
                    if nf.index not in seen:
                        seen.add(nf.index)
                        shell.append(nf)
        shells.append(shell)
    return shells


def _signed_volume(tris):
    import numpy as np
    a, b, c = np.moveaxis(tris - tris[0, 0], 1, 0)
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def _winding_number(tris, point):
    """1 inside an outward-facing closed surface, 0 outside, -1 inside a reversed one."""
    import numpy as np
    a, b, c = np.moveaxis(tris - point, 1, 0)
    la, lb, lc = (np.linalg.norm(v, axis=1) for v in (a, b, c))
    dot = lambda u, v: np.einsum("ij,ij->i", u, v)
    solid = np.arctan2(dot(a, np.cross(b, c)),
                       la * lb * lc + dot(a, b) * lc + dot(b, c) * la + dot(c, a) * lb)
    return float(solid.sum() / (2.0 * math.pi))


def _point_inside_reversed(tris):
    """A point just behind the largest triangle, whose normal points into the shell."""
    import numpy as np
    normals = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    lengths = np.linalg.norm(normals, axis=1)
    k = int(lengths.argmax())
    return tris[k].mean(axis=0) + normals[k] / lengths[k] * INSIDE_STEP_MM


def _inside_out_shells(bm, shells):
    """Count reversed closed shells that are not the wall of a cavity.

    A cavity wall is reversed too, but solid material surrounds it. The total
    signed volume cannot tell the two apart once another body outweighs it.
    """
    import numpy as np
    shell_of = {f.index: i for i, shell in enumerate(shells) for f in shell}
    corners = [[] for _ in shells]
    for loops in bm.calc_loop_triangles():
        corners[shell_of[loops[0].face.index]].append([loop.vert.co[:] for loop in loops])
    closed = [np.array(tris, dtype=float) for tris, shell in zip(corners, shells)
              if tris and all(e.is_manifold for f in shell for e in f.edges)]
    count = 0
    for own in closed:
        if _signed_volume(own) > -MIN_SHELL_VOLUME_MM3:
            continue
        point = _point_inside_reversed(own)
        around = sum(_winding_number(tris, point) for tris in closed if tris is not own
                     and (tris.min(axis=(0, 1)) <= point).all()
                     and (point <= tris.max(axis=(0, 1))).all())
        count += around < 0.5
    return int(count)


def evaluate(bm, expected_shells=1, prefix=""):
    """-> (checks, measured). bm must already be world-space mm."""
    non_manifold = [e.index for e in bm.edges if not e.is_manifold]
    non_contig = [e.index for e in bm.edges if e.is_manifold and not e.is_contiguous]
    wire_e = [e.index for e in bm.edges if e.is_wire]
    loose_v = [v.index for v in bm.verts if not v.link_edges]
    zero_area = [f.index for f in bm.faces if f.calc_area() <= ZERO_AREA_MM2]
    pairs = _self_intersection_pairs(bm)
    shell_faces = _shells(bm)
    shells = len(shell_faces)
    inside_out = _inside_out_shells(bm, shell_faces)
    volume = bm.calc_volume(signed=True)  # mm^3
    area = sum(f.calc_area() for f in bm.faces)
    measured = {
        "non_manifold_edges": len(non_manifold), "non_contiguous_edges": len(non_contig),
        "wire_edges": len(wire_e), "loose_verts": len(loose_v),
        "zero_area_faces": len(zero_area), "self_intersection_pairs": len(pairs),
        "shells": shells, "inside_out_shells": inside_out, "signed_volume_mm3": volume, "surface_area_mm2": area,
        "triangle_estimate": len(bm.faces),
        "sample_non_manifold_edges": non_manifold[:10],
        "sample_self_intersections": [list(p) for p in pairs[:10]],
    }
    z = lambda name, n, note: check(prefix + name, "pass" if n == 0 else "fail", n, 0, note)
    checks = [
        z("non_manifold_edges", len(non_manifold),
          "edges not shared by exactly two faces; the solid is not watertight"),
        z("non_contiguous_edges", len(non_contig),
          "manifold edges whose two faces disagree on winding: inverted normals"),
        z("wire_edges", len(wire_e), "edges with no face"),
        z("loose_verts", len(loose_v), "vertices with no edge"),
        z("zero_area_faces", len(zero_area),
          "faces at or below %g mm^2" % ZERO_AREA_MM2),
        z("self_intersection_pairs", len(pairs),
          "non-adjacent triangle pairs whose bounds overlap (BVH); capped at 200"),
        check(prefix + "shells", "pass" if shells == expected_shells else "fail",
              shells, expected_shells, "separate closed surfaces"),
        check(prefix + "signed_volume_positive",
              "pass" if volume > 0 and not inside_out else "fail",
              volume, {"min_exclusive": 0.0},
              "%d of %d shells face inward with no solid around them" % (inside_out, shells)
              if inside_out else
              "negative or zero volume means the surface is inverted or open"),
    ]
    return checks, measured
