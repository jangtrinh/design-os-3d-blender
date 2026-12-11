"""Independent reopened-STL fit checks for DESK NODE 120.

Input STL coordinates are the production-gate world-space millimetres. This
module deliberately does not import the product builder or its geometry helpers.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


REQUIRED_PARTS = (
    "DN120_BODY",
    "DN120_LID",
    "DN120_TRAY",
    "DN120_FOOT_1",
    "DN120_FOOT_2",
    "DN120_FOOT_3",
    "DN120_FOOT_4",
)
FIT_TOL_MM = 0.05
INTERSECTION_TOL_MM3 = 0.001
RAY_EPS_MM = 0.002


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class _Params:
    def __init__(self, raw):
        self.raw = raw.get("parameters", raw)
        self.flat_scale = None
        if self.raw and all(not isinstance(v, dict) for v in self.raw.values()):
            width = float(self.raw.get("width", 120.0))
            self.flat_scale = 1000.0 if abs(width) < 2.0 else 1.0

    def mm(self, key):
        value = self.raw[key]
        if not isinstance(value, dict):
            return float(value) * self.flat_scale
        if "values_si" in value:
            return float(value["values_si"]["value"]) * 1000.0
        unit = value.get("unit", "mm")
        scale = 1000.0 if unit == "m" else 1.0
        return float(value["value"]) * scale


def _check(ident, passed, measured, target=None, note=None):
    return {
        "id": ident,
        "status": "pass" if passed else "fail",
        "measured": measured,
        "target": target,
        "note": note,
    }


def _near(value, target, tol=FIT_TOL_MM):
    return abs(float(value) - float(target)) <= tol + 1e-6


def _import_stl(name, path):
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    before = {o.as_pointer() for o in bpy.data.objects}
    result = bpy.ops.wm.stl_import(
        filepath=str(path),
        global_scale=1.0,
        use_scene_unit=False,
        forward_axis="Y",
        up_axis="Z",
    )
    new = [o for o in bpy.data.objects if o.as_pointer() not in before]
    meshes = [o for o in new if o.type == "MESH"]
    if result != {"FINISHED"} or len(meshes) != 1:
        raise RuntimeError(f"{name}: STL import produced {len(meshes)} mesh objects: {result}")
    obj = meshes[0]
    obj.name = name
    return obj


def _world_vertices(obj):
    matrix = obj.matrix_world
    return [matrix @ v.co for v in obj.data.vertices]


def _bbox(obj):
    verts = _world_vertices(obj)
    lo = [min(v[i] for v in verts) for i in range(3)]
    hi = [max(v[i] for v in verts) for i in range(3)]
    return {"min_mm": lo, "max_mm": hi, "dims_mm": [hi[i] - lo[i] for i in range(3)]}


def _bvh(obj):
    verts = _world_vertices(obj)
    faces = [tuple(poly.vertices) for poly in obj.data.polygons]
    return BVHTree.FromPolygons(verts, faces, all_triangles=True)


def _ray(tree, origin, direction, max_dist=500.0):
    direction = Vector(direction).normalized()
    hit, normal, face, dist = tree.ray_cast(Vector(origin), direction, max_dist)
    if hit is None:
        return None
    return {"point": list(hit), "normal": list(normal), "face": face, "distance_mm": float(dist)}


def _ray_hits(tree, origin, direction, max_dist=500.0, limit=16):
    direction = Vector(direction).normalized()
    cursor = Vector(origin)
    traveled = 0.0
    hits = []
    for _ in range(limit):
        hit, _normal, _face, dist = tree.ray_cast(cursor, direction, max_dist - traveled)
        if hit is None:
            break
        total = traveled + float(dist)
        if not hits or abs(total - hits[-1]) > RAY_EPS_MM:
            hits.append(total)
        step = float(dist) + RAY_EPS_MM
        cursor += direction * step
        traveled += step
        if traveled >= max_dist:
            break
    return hits


def _basis(axis):
    if axis == "z":
        return Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
    if axis == "y":
        return Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0))
    raise ValueError(axis)


def _bore(tree, nominal_center, axis="z"):
    center = Vector(nominal_center)
    e1, e2, u = _basis(axis)
    rays = {}
    for label, direction in (("e1+", e1), ("e1-", -e1), ("e2+", e2), ("e2-", -e2)):
        hit = _ray(tree, center, direction, 50.0)
        rays[label] = None if hit is None else hit["distance_mm"]
    if any(v is None for v in rays.values()):
        return {"valid": False, "rays_mm": rays}
    d1 = rays["e1+"] + rays["e1-"]
    d2 = rays["e2+"] + rays["e2-"]
    shift = e1 * ((rays["e1+"] - rays["e1-"]) / 2.0)
    shift += e2 * ((rays["e2+"] - rays["e2-"]) / 2.0)
    actual = center + shift
    axial_plus = _ray(tree, center, u, 250.0)
    axial_minus = _ray(tree, center, -u, 250.0)
    return {
        "valid": True,
        "rays_mm": rays,
        "diameters_mm": [d1, d2],
        "diameter_mean_mm": (d1 + d2) / 2.0,
        "center_mm": list(actual),
        "center_offset_mm": shift.length,
        "through_axis_clear": axial_plus is None and axial_minus is None,
    }


def _pitch(px, py):
    return [(sx * px / 2.0, sy * py / 2.0) for sy in (-1, 1) for sx in (-1, 1)]


def _measure_bore_set(checks, prefix, obj, centers, z, target_d):
    tree = _bvh(obj)
    measured = []
    for index, (x, y) in enumerate(centers):
        result = _bore(tree, (x, y, z), "z")
        measured.append(result)
        ok = result.get("valid", False)
        if ok:
            ok = (
                all(_near(d, target_d) for d in result["diameters_mm"])
                and result["center_offset_mm"] <= FIT_TOL_MM
                and result["through_axis_clear"]
            )
        checks.append(_check(
            f"{prefix}_{index}_bore",
            ok,
            result,
            {"center_mm": [x, y, z], "diameter_mm": target_d, "tol_mm": FIT_TOL_MM, "through": True},
            "radial first-hit bore measurement on the reopened STL; axial ray must stay clear",
        ))
    return measured


def _body_bosses(checks, body, centers, z, bore_r, boss_r, minimum_wall):
    tree = _bvh(body)
    rows = []
    for index, (x, y) in enumerate(centers):
        inward = Vector((-x, -y, 0)).normalized()
        hits = _ray_hits(tree, (x, y, z), inward, 30.0, 6)
        outer = hits[1] if len(hits) >= 2 else None
        wall = None if outer is None else outer - hits[0]
        ok = outer is not None and _near(hits[0], bore_r) and _near(outer, boss_r) and wall >= minimum_wall
        row = {"ray_hits_mm": hits, "measured_outer_radius_mm": outer, "radial_wall_mm": wall}
        rows.append(row)
        checks.append(_check(
            f"body_main_boss_{index}", ok, row,
            {"bore_radius_mm": bore_r, "boss_radius_mm": boss_r, "min_wall_mm": minimum_wall},
            "second mesh crossing toward the cavity measures the restored R6 post, not a source constant",
        ))
    return rows


def _rail_clearance(checks, body, lid, p):
    body_tree, lid_tree = _bvh(body), _bvh(lid)
    z = p.mm("body_height") - p.mm("lip_depth") / 2.0
    expected = p.mm("fit_clearance")
    rows = {}
    for axis, vector in (("x", Vector((1, 0, 0))), ("y", Vector((0, 1, 0)))):
        for sign in (-1, 1):
            direction = vector * sign
            body_hits = _ray_hits(body_tree, (0, 0, z), direction, 100.0, 4)
            lid_hits = _ray_hits(lid_tree, (0, 0, z), direction, 100.0, 4)
            gap = None
            if body_hits and len(lid_hits) >= 2:
                gap = body_hits[0] - lid_hits[1]
            key = f"{axis}{'+' if sign > 0 else '-'}"
            rows[key] = {"body_hits_mm": body_hits, "lid_hits_mm": lid_hits, "gap_mm": gap}
            checks.append(_check(
                f"lid_body_clearance_{key}",
                gap is not None and _near(gap, expected),
                rows[key], {"gap_mm": expected, "tol_mm": FIT_TOL_MM},
                "cross-section rays at the installed lip height measure actual rail-to-cavity clearance",
            ))
    return rows


def _intersection_volume(a, b):
    a2 = a.copy(); a2.data = a.data.copy(); bpy.context.scene.collection.objects.link(a2)
    b2 = b.copy(); b2.data = b.data.copy(); bpy.context.scene.collection.objects.link(b2)
    try:
        mod = a2.modifiers.new("FIT_EXACT_INTERSECTION", "BOOLEAN")
        mod.operation = "INTERSECT"
        mod.solver = "EXACT"
        mod.object = b2
        dg = bpy.context.evaluated_depsgraph_get()
        ev = a2.evaluated_get(dg)
        mesh = ev.to_mesh()
        bm = bmesh.new()
        try:
            bm.from_mesh(mesh)
            bm.normal_update()
            volume = abs(float(bm.calc_volume(signed=True))) if bm.faces else 0.0
            faces = len(bm.faces)
        finally:
            bm.free()
            ev.to_mesh_clear()
        return {"volume_mm3": volume, "faces": faces}
    finally:
        for obj in (a2, b2):
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if data.users == 0:
                bpy.data.meshes.remove(data)


def _pair_intersections(checks, objects):
    rows = []
    names = list(REQUIRED_PARTS)
    for i, first in enumerate(names):
        for second in names[i + 1:]:
            result = _intersection_volume(objects[first], objects[second])
            ok = result["volume_mm3"] <= INTERSECTION_TOL_MM3
            row = {"parts": [first, second], **result}
            rows.append(row)
            checks.append(_check(
                f"solid_intersection_{first}_{second}", ok, result,
                {"max_positive_volume_mm3": INTERSECTION_TOL_MM3},
                "EXACT Boolean intersection on disposable mesh duplicates; coplanar contact may create faces but not positive solid volume",
            ))
    return rows


def _foot_pockets(checks, feet, p, lid_bbox):
    target_af = p.mm("nut_pocket_af")
    nut_af = 5.5
    nut_thickness = 2.4
    screw_length = 45.0
    rows = []
    for name, foot in feet.items():
        bbox = _bbox(foot)
        cx = (bbox["min_mm"][0] + bbox["max_mm"][0]) / 2.0
        cy = (bbox["min_mm"][1] + bbox["max_mm"][1]) / 2.0
        bottom, top = bbox["min_mm"][2], bbox["max_mm"][2]
        sample_z = bottom + 2.5
        tree = _bvh(foot)
        radial = []
        for i in range(72):
            ang = 2 * math.pi * i / 72.0
            hit = _ray(tree, (cx, cy, sample_z), (math.cos(ang), math.sin(ang), 0), 20.0)
            if hit is not None:
                radial.append(hit["distance_mm"])
        measured_af = 2.0 * min(radial) if radial else None
        ceiling_hit = _ray(tree, (cx + 2.30, cy, bottom - 1.0), (0, 0, 1), 30.0)
        ceiling = None if ceiling_hit is None else ceiling_hit["point"][2]
        roof = None if ceiling is None else top - ceiling
        tip = lid_bbox["max_mm"][2] - screw_length
        nut_bottom = None if ceiling is None else ceiling - nut_thickness
        protrusion = None if nut_bottom is None else nut_bottom - tip
        ground_clearance = tip - bottom
        per_flat_clearance = None if measured_af is None else (measured_af - nut_af) / 2.0
        row = {
            "bbox": bbox,
            "pocket_af_mm": measured_af,
            "pocket_ceiling_z_mm": ceiling,
            "foot_roof_mm": roof,
            "nut_af_mm": nut_af,
            "nut_clearance_per_flat_mm": per_flat_clearance,
            "screw_tip_z_mm": tip,
            "nut_bottom_z_mm": nut_bottom,
            "thread_protrusion_mm": protrusion,
            "ground_clearance_mm": ground_clearance,
        }
        rows.append({"part": name, **row})
        ok = (
            measured_af is not None and _near(measured_af, target_af)
            and ceiling is not None and _near(ceiling, p.mm("nut_pocket_top"))
            and roof is not None and _near(roof, 5.0)
            and protrusion is not None and protrusion > 0
            and ground_clearance > 0
        )
        checks.append(_check(
            f"{name}_nut_pocket_stack", ok, row,
            {"pocket_af_mm": target_af, "ceiling_z_mm": p.mm("nut_pocket_top"), "roof_mm": 5.0,
             "min_thread_protrusion_mm": 0.0, "min_ground_clearance_mm": 0.0},
            "AF and ceiling are measured from the reopened foot mesh; screw/nut stack uses the frozen M3x45 + 2.4 mm nut envelope",
        ))
    return rows


def _cable_port(checks, body, p):
    tree = _bvh(body)
    y = p.mm("depth") / 2.0 - p.mm("wall") / 2.0
    center = (0.0, y, p.mm("cable_height"))
    result = _bore(tree, center, "y")
    front = _ray(tree, (0, -p.mm("depth") / 2.0 - 5.0, p.mm("cable_height")), (0, 1, 0), 100.0)
    rear = _ray(tree, (0, p.mm("depth") / 2.0 + 5.0, p.mm("cable_height")), (0, -1, 0), 150.0)
    front_y = None if front is None else front["point"][1]
    rear_first_y = None if rear is None else rear["point"][1]
    row = {"cross_section": result, "front_first_hit_y_mm": front_y, "rear_first_hit_y_mm": rear_first_y}
    expected_front = -p.mm("depth") / 2.0
    expected_rear_skip_to = -(p.mm("depth") / 2.0 - p.mm("wall"))
    ok = (
        result.get("valid", False)
        and all(_near(d, p.mm("cable_diameter")) for d in result.get("diameters_mm", []))
        and _near(front_y, expected_front)
        and _near(rear_first_y, expected_rear_skip_to)
    )
    checks.append(_check(
        "rear_cable_port_local_wall", ok, row,
        {"diameter_mm": p.mm("cable_diameter"), "front_outer_y_mm": expected_front,
         "rear_opening_skips_to_front_inner_y_mm": expected_rear_skip_to},
        "rear-side axial ray must pass through the rear wall opening but still hit the intact front inner wall",
    ))
    return row


def _vents(checks, lid, p):
    tree = _bvh(lid)
    top = _bbox(lid)["max_mm"][2]
    pitch = p.mm("vent_pitch")
    centers = [(-4.5 + i) * pitch for i in range(10)]
    rows = []
    for index, x in enumerate(centers):
        vertical = _ray(tree, (x, 0, top + 5.0), (0, 0, -1), 100.0)
        px = _ray(tree, (x, 0, top - 2.0), (1, 0, 0), 20.0)
        nx = _ray(tree, (x, 0, top - 2.0), (-1, 0, 0), 20.0)
        py = _ray(tree, (x, 0, top - 2.0), (0, 1, 0), 30.0)
        ny = _ray(tree, (x, 0, top - 2.0), (0, -1, 0), 30.0)
        width = None if px is None or nx is None else px["distance_mm"] + nx["distance_mm"]
        length = None if py is None or ny is None else py["distance_mm"] + ny["distance_mm"]
        row = {"x_mm": x, "through": vertical is None, "width_mm": width, "length_mm": length}
        rows.append(row)
        ok = vertical is None and width is not None and length is not None
        ok = ok and _near(width, p.mm("vent_width")) and _near(length, p.mm("vent_length"))
        checks.append(_check(
            f"vent_{index}", ok, row,
            {"through": True, "width_mm": p.mm("vent_width"), "length_mm": p.mm("vent_length")},
            "vertical ray proves the slot is open through the lid; in-plane rays measure its exported width and length",
        ))
    lands = []
    for index in range(9):
        x = (centers[index] + centers[index + 1]) / 2.0
        hit = _ray(tree, (x, 0, top + 5.0), (0, 0, -1), 20.0)
        z = None if hit is None else hit["point"][2]
        lands.append({"x_mm": x, "top_hit_z_mm": z})
    land_ok = all(row["top_hit_z_mm"] is not None and _near(row["top_hit_z_mm"], top) for row in lands)
    checks.append(_check(
        "vent_separating_lands", land_ok, lands, {"count": 9, "top_z_mm": top},
        "solid midpoint rays distinguish ten separate slots from one merged opening",
    ))
    return {"slots": rows, "lands": lands}


def _bearing_ring(tree, center, top_z, radius):
    hits = []
    for i in range(16):
        ang = 2 * math.pi * i / 16.0
        x = center[0] + radius * math.cos(ang)
        y = center[1] + radius * math.sin(ang)
        hit = _ray(tree, (x, y, top_z + 5.0), (0, 0, -1), 20.0)
        hits.append(None if hit is None else hit["point"][2])
    return hits


def _tool_and_head_access(checks, lid, tray, body, main_centers, tray_centers, p):
    lid_tree, tray_tree, body_tree = _bvh(lid), _bvh(tray), _bvh(body)
    lid_top = _bbox(lid)["max_mm"][2]
    tray_top = _bbox(tray)["max_mm"][2]
    head_radius = 5.5 / 2.0
    rows = {"main": [], "tray": []}
    for index, (x, y) in enumerate(main_centers):
        bearing = _bearing_ring(lid_tree, (x, y), lid_top, head_radius - 0.05)
        corridor_hits = []
        for i in range(8):
            ang = 2 * math.pi * i / 8.0
            point = (x + 1.5 * math.cos(ang), y + 1.5 * math.sin(ang), lid_top + 0.05)
            corridor_hits.append(any(_ray(_bvh(obj), point, (0, 0, 1), 20.0) is not None
                                     for obj in (lid, body, tray)))
        ok = all(z is not None and _near(z, lid_top) for z in bearing) and not any(corridor_hits)
        row = {"bearing_ring_z_mm": bearing, "tool_corridor_obstructed": corridor_hits}
        rows["main"].append(row)
        checks.append(_check(
            f"main_head_tool_access_{index}", ok, row,
            {"head_diameter_mm": 5.5, "vertical_tool_corridor_radius_mm": 1.5},
            "actual top-face support is sampled under the ISO 4762 head envelope; no imported part may occupy the driver corridor above",
        ))
    for index, (x, y) in enumerate(tray_centers):
        bearing = _bearing_ring(tray_tree, (x, y), tray_top, head_radius - 0.05)
        corridor = []
        for i in range(8):
            ang = 2 * math.pi * i / 8.0
            point = (x + 1.5 * math.cos(ang), y + 1.5 * math.sin(ang), tray_top + 0.05)
            corridor.append(_ray(body_tree, point, (0, 0, 1), p.mm("body_height") - tray_top) is not None)
        pcb_clear = abs(x) > p.mm("pcb_width") / 2.0 or abs(y) > p.mm("pcb_depth") / 2.0
        ok = all(z is not None and _near(z, tray_top) for z in bearing) and not any(corridor) and pcb_clear
        row = {"bearing_ring_z_mm": bearing, "body_tool_corridor_obstructed": corridor,
               "retention_axis_outside_pcb_xy_envelope": pcb_clear}
        rows["tray"].append(row)
        checks.append(_check(
            f"tray_head_tool_access_{index}", ok, row,
            {"head_diameter_mm": 5.5, "service_state": "lid removed", "pcb_xy_envelope_mm": [60, 40]},
            "service ray is checked with lid intentionally removed; no PCB height claim is made because no board is modeled",
        ))
    return rows


def _pattern_check(checks, prefix, bores, expected_px, expected_py):
    centers = [row.get("center_mm") for row in bores if row.get("valid")]
    if len(centers) != 4:
        measured = {"valid_centers": len(centers)}
        checks.append(_check(prefix, False, measured, {"pitch_mm": [expected_px, expected_py]}))
        return measured
    xs = sorted(c[0] for c in centers)
    ys = sorted(c[1] for c in centers)
    pitch_x = ((xs[2] + xs[3]) / 2.0) - ((xs[0] + xs[1]) / 2.0)
    pitch_y = ((ys[2] + ys[3]) / 2.0) - ((ys[0] + ys[1]) / 2.0)
    measured = {"pitch_x_mm": pitch_x, "pitch_y_mm": pitch_y, "centers_mm": centers}
    checks.append(_check(prefix, _near(pitch_x, expected_px) and _near(pitch_y, expected_py), measured,
                         {"pitch_x_mm": expected_px, "pitch_y_mm": expected_py, "tol_mm": FIT_TOL_MM},
                         "pattern is calculated from measured reopened-STL bore centers"))
    return measured


def run(out: Path, artifacts: dict, parameters: dict) -> dict:
    """Import exact form-gate STLs, measure fit predicates, write and return JSON data."""
    out = Path(out)
    missing = [name for name in REQUIRED_PARTS if name not in artifacts]
    if missing:
        raise ValueError(f"missing required STL artifacts: {missing}")
    p = _Params(parameters)
    objects, pins = {}, {}
    for name in REQUIRED_PARTS:
        path = Path(artifacts[name]).resolve()
        objects[name] = _import_stl(name, path)
        pins[name] = {"path": str(path), "sha256": _sha(path), "bbox": _bbox(objects[name])}

    checks = []
    body, lid, tray = objects["DN120_BODY"], objects["DN120_LID"], objects["DN120_TRAY"]
    main_centers = _pitch(p.mm("main_pitch_x"), p.mm("main_pitch_y"))
    tray_centers = _pitch(p.mm("tray_pitch_x"), p.mm("tray_pitch_y"))
    pcb_centers = _pitch(p.mm("pcb_pitch_x"), p.mm("pcb_pitch_y"))
    m3 = p.mm("m3_clearance")

    body_main = _measure_bore_set(checks, "body_main", body, main_centers, p.mm("body_height") / 2.0, m3)
    lid_main = _measure_bore_set(checks, "lid_main", lid, main_centers,
                                 p.mm("body_height") + p.mm("lid_thickness") / 2.0, m3)
    feet_main = []
    for index, name in enumerate(REQUIRED_PARTS[3:]):
        center = main_centers[index]
        row = _measure_bore_set(checks, f"foot_{index+1}", objects[name], [center], -2.5, m3)[0]
        feet_main.append(row)
    for index in range(4):
        centers = [body_main[index].get("center_mm"), lid_main[index].get("center_mm"), feet_main[index].get("center_mm")]
        valid = all(c is not None for c in centers)
        spread = None
        if valid:
            spread = max((Vector(a) - Vector(b)).length for a in centers for b in centers)
        checks.append(_check(
            f"main_axis_alignment_{index}", valid and spread <= FIT_TOL_MM,
            {"measured_centers_mm": centers, "max_center_spread_mm": spread},
            {"max_center_spread_mm": FIT_TOL_MM},
            "body, lid and corresponding foot axes are independently measured from the reopened STLs",
        ))

    body_tray = _measure_bore_set(checks, "body_tray", body, tray_centers, p.mm("tray_seat") / 2.0, m3)
    tray_retain = _measure_bore_set(checks, "tray_retain", tray, tray_centers,
                                    p.mm("tray_seat") + p.mm("tray_thickness") / 2.0, m3)
    tray_pcb = _measure_bore_set(checks, "tray_pcb", tray, pcb_centers,
                                 p.mm("tray_seat") + p.mm("tray_thickness") / 2.0, m3)
    _pattern_check(checks, "tray_retention_pattern", tray_retain, p.mm("tray_pitch_x"), p.mm("tray_pitch_y"))
    pcb_pattern = _pattern_check(checks, "pcb_50x30_pattern", tray_pcb, p.mm("pcb_pitch_x"), p.mm("pcb_pitch_y"))
    body_tray_pattern = _pattern_check(checks, "body_tray_support_pattern", body_tray, p.mm("tray_pitch_x"), p.mm("tray_pitch_y"))
    for index in range(4):
        bc, tc = body_tray[index].get("center_mm"), tray_retain[index].get("center_mm")
        spread = None if bc is None or tc is None else (Vector(bc) - Vector(tc)).length
        checks.append(_check(
            f"tray_axis_alignment_{index}", spread is not None and spread <= FIT_TOL_MM,
            {"body_center_mm": bc, "tray_center_mm": tc, "center_spread_mm": spread},
            {"max_center_spread_mm": FIT_TOL_MM},
            "body support bore and tray retention bore are measured independently",
        ))

    boss_rows = _body_bosses(checks, body, main_centers, p.mm("body_height") / 2.0,
                             m3 / 2.0, p.mm("main_boss_radius"), 2.0)
    rail_rows = _rail_clearance(checks, body, lid, p)
    intersections = _pair_intersections(checks, objects)
    feet = {name: objects[name] for name in REQUIRED_PARTS[3:]}
    foot_rows = _foot_pockets(checks, feet, p, _bbox(lid))
    cable = _cable_port(checks, body, p)
    vents = _vents(checks, lid, p)
    access = _tool_and_head_access(checks, lid, tray, body, main_centers, tray_centers, p)

    # PCB is a design envelope only. Quantify separation using measured hole centers,
    # but do not invent a board thickness or component-height clearance.
    retain_centers = [r.get("center_mm") for r in tray_retain if r.get("center_mm")]
    pcb_holes = [r.get("center_mm") for r in tray_pcb if r.get("center_mm")]
    edge_clearances = []
    for a in retain_centers:
        for b in pcb_holes:
            edge_clearances.append((Vector(a) - Vector(b)).length - m3)
    pcb_hole_edge_clearance = min(edge_clearances) if edge_clearances else None
    checks.append(_check(
        "pcb_hole_to_retention_hole_clearance", pcb_hole_edge_clearance is not None and pcb_hole_edge_clearance > 2.0,
        {"minimum_edge_to_edge_mm": pcb_hole_edge_clearance}, {"minimum_mm": 2.0},
        "clearance is between actual reopened-tray bore centers minus two M3 clearance radii; PCB itself is not modeled",
    ))

    failures = [c["id"] for c in checks if c["status"] != "pass"]
    report = {
        "schema": 1,
        "checker": "desk-node-120 reopened-STL fit checker",
        "status": "pass" if not failures else "fail",
        "manufacture": "BLOCKED",
        "coordinate_contract": {
            "stl_coordinates": "world-space millimetres",
            "import": "bpy.ops.wm.stl_import global_scale=1 use_scene_unit=False Y-forward Z-up",
            "measurement_tolerance_mm": FIT_TOL_MM,
            "solid_intersection_tolerance_mm3": INTERSECTION_TOL_MM3,
        },
        "artifact_pins": pins,
        "checks": checks,
        "failed": failures,
        "measurements": {
            "lid_body_clearance": rail_rows,
            "body_main_bosses": boss_rows,
            "solid_intersections": intersections,
            "foot_nut_pockets_and_clamp_stack": foot_rows,
            "rear_cable_port": cable,
            "vents": vents,
            "head_and_tool_access": access,
            "pcb_pattern": pcb_pattern,
            "body_tray_pattern": body_tray_pattern,
            "pcb_hole_min_edge_clearance_mm": pcb_hole_edge_clearance,
        },
        "coverage": {
            "measured_from_exported_meshes": [
                "0.35 mm-per-side lid rail/body cavity fit",
                "main body/lid/foot M3 bore diameter and axis alignment",
                "body R6 main-column radial material",
                "body/tray retention bore alignment at +/-34 x +/-19 mm",
                "tray PCB 50 x 30 mm through-hole pattern",
                "all 21 cross-part positive solid intersections using EXACT booleans",
                "AF5.9 foot nut pockets, pocket ceiling, roof, M3x45 protrusion and ground clearance",
                "rear-only 8 mm cable-port geometry",
                "ten separate through vents and solid separating lands",
                "M3 socket-head bearing footprints and vertical service/tool access rays",
            ],
            "design_envelope_only": ["60 x 40 mm PCB XY envelope; no PCB solid exists in this sample"],
        },
        "limits": [
            "This is digital geometry evidence from exact production-gate STL bytes, not a physical fit trial.",
            "No PCB thickness, component height or connector keepout is specified; lid-to-electronics Z clearance is not claimed.",
            "M3 preload, PETG bearing stress, creep, torque and thread friction are not evaluated.",
            "EXACT Boolean volume checks prove no positive solid overlap at the installed pose; they are not continuous-motion collision proof.",
            "Vent and foot-pocket bridge behavior depends on slicing/process settings and is not certified here.",
            "The engineering design target is nominal minimum wall 2.0 mm while spec.json currently screens 1.8 mm; this checker does not rewrite either contract.",
            "Tray free-nut assembly is evaluated geometrically only; service ergonomics and in-place wrench access are not claimed.",
        ],
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, allow_nan=False)
    return report
