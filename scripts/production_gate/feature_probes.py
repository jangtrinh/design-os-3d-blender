"""Probe-based measurement of cutouts the gate has no recogniser for, plus the
rules for a declared feature that has no measurement at all.

A pocket, slot or bay is measured by what the spec says must be empty
(void_points_mm), what must be material (solid_points_mm) and how thick the
material between two voids must be (wall_at). Coordinates are the same frame as
center_mm of hole features: the scene's world space, in millimetres.

Inside/outside is decided here, on the evaluated and triangulated mesh, by ray
parity along several fixed non-axis-aligned directions with a majority vote. A
point closer to the surface than probe_surface_tol_mm is never classified: it
fails with a request to move it, so a probe cannot pass by luck.

What it proves: the listed points are empty / solid and the listed walls have
that thickness at those lines. What it does NOT prove: anything between the
probes, printed shrinkage, or that a real connector fits.

Idea credit only, no code copied: pzfreo/build123d-mcp (Apache-2.0)
material_at_point / wall_thickness_at.

The pure helpers (names, waiver rules) import neither bpy nor mathutils so the
host-side coverage audit can use them.
"""
from __future__ import annotations

import math

from .report import check

PROBE_FIELDS = ("void_points_mm", "solid_points_mm", "wall_at")
DEFAULT_SURFACE_TOL_MM = 0.05
PARITY_DIRECTIONS = (
    (0.2673, 0.5345, 0.8018),
    (-0.6030, 0.3015, 0.7372),
    (0.7071, -0.5000, 0.5000),
    (-0.3714, -0.7428, 0.5571),
    (0.5025, 0.8040, -0.3216),
)
DEFAULT_ENTRY_MAX_MM = 5.0
MIN_DIR_LENGTH = 1e-9
SOLID_ANCHOR_NOTE = ("void-only probe set: add a solid point just outside the opening "
                     "or a wall_at line")
TOL_NOTE = "spec error: probe_surface_tol_mm must be a finite number above 0"
STEP_PAST_SURFACE_MM = 1e-4
BOUND_SLACK_MM = 1e-6
MAX_CROSSINGS = 100000


def has_probes(feat):
    return any(feat.get(name) for name in PROBE_FIELDS)


def finite_number(value):
    """True for a real, finite int or float (never a bool, NaN, Infinity or an int too big for a float)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def finite_vector(raw):
    """[x, y, z] as floats, or None when raw is not three finite numbers."""
    if not isinstance(raw, (list, tuple)) or len(raw) != 3:
        return None
    if not all(finite_number(c) for c in raw):
        return None
    try:
        return [float(c) for c in raw]
    except OverflowError:
        return None


def needs_solid_anchor(feat):
    """A feature the probes alone measure (anything but a hole) must be anchored to material."""
    return feat.get("type") != "hole" and has_probes(feat)


def anchor_check_name(tag):
    return tag + "solid_anchor"


def anchor_check(tag, feat):
    """Void points prove only that space is empty. A solid point or a wall line is what ties
    the probe set to the part, so a set without one proves nothing about it."""
    solids = len(feat.get("solid_points_mm") or [])
    walls = len(feat.get("wall_at") or [])
    value = {"solid_points": solids, "wall_at": walls}
    limit = {"need": "at least one solid_points_mm entry or one wall_at entry"}
    if solids or walls:
        return check(anchor_check_name(tag), "pass", value, limit,
                     "the probe set is anchored to material")
    return check(anchor_check_name(tag), "fail", value, limit, SOLID_ANCHOR_NOTE)


def probe_check_names(feat, tag):
    names = set()
    for key, label in (("void_points_mm", "void"), ("solid_points_mm", "solid"),
                       ("wall_at", "wall")):
        names.update("%s%s[%d]" % (tag, label, i) for i in range(len(feat.get(key) or [])))
    return names


def waiver_state(feat):
    """(valid, reason). Absent waiver -> (False, None); malformed -> (False, why)."""
    waiver = feat.get("waiver")
    if waiver is None:
        return False, None
    if not isinstance(waiver, dict):
        return False, "waiver must be an object with non-empty time and owner_words"
    bad = [k for k in ("time", "owner_words")
           if not (isinstance(waiver.get(k), str) and waiver[k].strip())]
    if bad:
        return False, ("waiver is invalid: %s must be a non-empty string" % " and ".join(bad))
    return True, None


def unmeasured_check(tag, fid, feat):
    """The check for a declared feature that no probe or recogniser measures."""
    ftype = feat.get("type")
    valid, reason = waiver_state(feat)
    name = tag + "measured"
    if valid:
        waiver = feat["waiver"]
        return check(name, "waived",
                     {"feature": fid, "type": ftype, "time": waiver["time"],
                      "owner_words": waiver["owner_words"]}, None,
                     "declared but not measured; waived by the owner at %s "
                     "(a waiver is never a pass)" % waiver["time"])
    note = ("no measurement exists for feature %r of type %r: add probes "
            "(void_points_mm, solid_points_mm, wall_at) or record a waiver "
            '{"time", "owner_words"} on the feature' % (fid, ftype))
    if reason:
        note += " | " + reason
    return check(name, "fail", ftype, None, note)


def is_closed_solid(bm):
    """Every edge borders exactly two faces: inside/outside is then well defined."""
    bad = [e for e in bm.edges if len(e.link_faces) != 2]
    return (bool(bm.faces) and not bad), len(bad)


class Prober:
    """Inside/outside and wall queries on one triangulated mesh."""

    def __init__(self, bm, tri, tree):
        from mathutils import Vector
        self._vec = Vector
        self.tree = tree
        self.closed, self.open_edges = is_closed_solid(bm)
        lo = [min(v.co[k] for v in tri.verts) for k in range(3)]
        hi = [max(v.co[k] for v in tri.verts) for k in range(3)]
        self.ray_len = 2.0 * sum((h - l) ** 2 for l, h in zip(lo, hi)) ** 0.5 + 10.0
        self.dirs = [Vector(d).normalized() for d in PARITY_DIRECTIONS]

    def crossings(self, origin, d):
        count, o, left = 0, origin, self.ray_len
        while count < MAX_CROSSINGS:
            hit, _n, _i, dist = self.tree.ray_cast(o, d, left)
            if hit is None:
                break
            count += 1
            step = dist + STEP_PAST_SURFACE_MM
            o = hit + d * STEP_PAST_SURFACE_MM
            left -= step
            if left <= 0.0:
                break
        return count

    def classify(self, point):
        """(inside, votes_inside, voters, distance_to_surface_mm)."""
        loc, _n, _i, dist = self.tree.find_nearest(point)
        dist = float("inf") if loc is None else dist
        votes = sum(1 for d in self.dirs if self.crossings(point, d) % 2 == 1)
        return votes * 2 > len(self.dirs), votes, len(self.dirs), dist

    def not_closed_note(self):
        return ("the part mesh is not a closed solid (%d edge(s) do not border exactly "
                "two faces): inside/outside is undefined, so no probe can be decided"
                % self.open_edges)


def _text_vector(raw):
    """A JSON-safe echo of a coordinate list that may hold NaN/Infinity."""
    try:
        return [str(c) for c in raw]
    except TypeError:
        return [str(raw)]


def _invalid(name, value, limit, why):
    return check(name, "fail", value, limit, why)


def _point_check(prober, tag, label, i, raw, want_inside, tol):
    name = "%s%s[%d]" % (tag, label, i)
    limit = {"expect": "inside the solid" if want_inside else "outside the solid (void)",
             "surface_tol_mm": tol}
    pt = finite_vector(raw)
    if pt is None:
        return _invalid(name, {"point_mm": _text_vector(raw)}, limit,
                        "spec error: the point must be three finite numbers (no NaN or Infinity)")
    if tol is None:
        return _invalid(name, {"point_mm": pt}, limit, TOL_NOTE)
    if not prober.closed:
        return check(name, "fail", {"point_mm": pt}, limit, prober.not_closed_note())
    inside, votes, of, dist = prober.classify(prober._vec(pt))
    value = {"point_mm": pt, "inside_solid": inside, "votes_inside": votes,
             "voters": of, "surface_distance_mm": round(dist, 4)}
    if dist < tol:
        return check(name, "fail", value, limit,
                     "point is on the surface (%.4f mm from it, probe_surface_tol_mm %.3f): "
                     "move it" % (dist, tol))
    ok = inside == want_inside
    return check(name, "pass" if ok else "fail", value, limit,
                 "%s point is %s the solid" % ("void" if not want_inside else "solid",
                                               "inside" if inside else "outside"))



def _wall_spec_problem(spec):
    """(from, dir, lo, hi, entry_max) as floats, or (None, reason)."""
    start = finite_vector(spec.get("from_mm"))
    direction = finite_vector(spec.get("dir"))
    if start is None:
        return None, "spec error: from_mm must be three finite numbers (no NaN or Infinity)"
    if direction is None:
        return None, "spec error: dir must be three finite numbers (no NaN or Infinity)"
    if math.hypot(*direction) < MIN_DIR_LENGTH:
        return None, "spec error: dir must not be a zero-length vector"
    lo, hi = spec.get("min_mm"), spec.get("max_mm")
    if not (finite_number(lo) and finite_number(hi)):
        return None, "spec error: min_mm and max_mm must be finite numbers"
    if lo > hi:
        return None, "spec error: min_mm %s is above max_mm %s" % (lo, hi)
    entry_max = spec.get("entry_max_mm", DEFAULT_ENTRY_MAX_MM)
    if not finite_number(entry_max) or entry_max <= 0:
        return None, "spec error: entry_max_mm must be a finite number above 0"
    return (start, direction, float(lo), float(hi), float(entry_max)), None


def _wall_check(prober, tag, i, spec, tol):
    name = "%swall[%d]" % (tag, i)
    if not isinstance(spec, dict):
        return _invalid(name, None, None, "spec error: a wall_at entry must be an object")
    parsed, why = _wall_spec_problem(spec)
    if parsed is None:
        return _invalid(name, {"from_mm": _text_vector(spec.get("from_mm")),
                               "dir": _text_vector(spec.get("dir")), "thickness_mm": None},
                        {"min_mm": str(spec.get("min_mm")), "max_mm": str(spec.get("max_mm"))}, why)
    start, raw_dir, lo, hi, entry_max = parsed
    d = prober._vec(raw_dir).normalized()
    limit = {"min_mm": lo, "max_mm": hi, "entry_max_mm": entry_max}
    value = {"from_mm": start, "dir": [round(c, 6) for c in d], "thickness_mm": None}
    if tol is None:
        return _invalid(name, value, limit, TOL_NOTE)
    if not prober.closed:
        return check(name, "fail", value, limit, prober.not_closed_note())
    origin = prober._vec(start)
    inside, _v, _of, dist = prober.classify(origin)
    if dist < tol:
        return check(name, "fail", value, limit,
                     "from_mm is on the surface (%.4f mm from it): move it into the void" % dist)
    if inside:
        return check(name, "fail", value, limit,
                     "from_mm is inside the solid; it must lie in the void")
    first, _n, _i, d1 = prober.tree.ray_cast(origin, d, prober.ray_len)
    if first is None:
        return check(name, "fail", value, limit,
                     "no surface hit along dir: there is no wall on this line")
    value["entry_distance_mm"] = round(d1, 4)
    if d1 > entry_max + BOUND_SLACK_MM:
        return check(name, "fail", value, limit,
                     "no wall within entry_max_mm: the first surface is %.4f mm from from_mm "
                     "(entry_max_mm %.4f); move from_mm next to the wall or raise entry_max_mm"
                     % (d1, entry_max))
    past = first + d * STEP_PAST_SURFACE_MM
    second, _n, _i, _d2 = prober.tree.ray_cast(past, d, prober.ray_len)
    if second is None:
        return check(name, "fail", value, limit,
                     "the ray entered the solid but found no exit surface")
    thick = (second - first).length
    value["thickness_mm"] = round(thick, 4)
    if thick > 4.0 * tol:
        mid_inside = prober.classify((first + second) * 0.5)[0]
        if not mid_inside:
            return check(name, "fail", value, limit,
                         "the segment between the two hits is not solid (grazing hit): "
                         "choose another line")
    ok = lo - BOUND_SLACK_MM <= thick <= hi + BOUND_SLACK_MM
    return check(name, "pass" if ok else "fail", value, limit,
                 "thickness between the first surface hit and the next, along dir")


def evaluate(prober, feat, tag):
    """Probe checks for one feature (any type)."""
    tol = feat.get("probe_surface_tol_mm", DEFAULT_SURFACE_TOL_MM)
    tol = float(tol) if finite_number(tol) and tol > 0 else None
    out = []
    for i, pt in enumerate(feat.get("void_points_mm") or []):
        out.append(_point_check(prober, tag, "void", i, pt, False, tol))
    for i, pt in enumerate(feat.get("solid_points_mm") or []):
        out.append(_point_check(prober, tag, "solid", i, pt, True, tol))
    for i, spec in enumerate(feat.get("wall_at") or []):
        out.append(_wall_check(prober, tag, i, spec, tol))
    if needs_solid_anchor(feat):
        out.append(anchor_check(tag, feat))
    return out
