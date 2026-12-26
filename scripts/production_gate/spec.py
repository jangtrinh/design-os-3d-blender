"""Build-spec loading and validation (host side, stdlib only).

The JSON Schema file is the single source of truth for shape. This module is a
small interpreter for the subset of JSON Schema used there (type, required,
properties, items, enum, minimum/exclusiveMinimum, minItems/maxItems, $ref,
anyOf), plus the semantic rules the schema cannot express.
Any violation is a CONTRACT error -> the gate exits 2.
"""
from __future__ import annotations

import json
import math
import os
import re

from .feature_probes import MIN_DIR_LENGTH, PROBE_FIELDS, finite_vector

_SCHEMA_NAME = "build-spec.schema.json"
_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
# Copy shipped beside the package (a synced repo) wins; the generator repo keeps
# the schema in specs/ two levels up.
SCHEMA_PATH = next(
    (path for path in (os.path.join(_PACKAGE_DIR, _SCHEMA_NAME),
                       os.path.join(os.path.dirname(os.path.dirname(_PACKAGE_DIR)), "specs", _SCHEMA_NAME))
     if os.path.isfile(path)),
    os.path.join(_PACKAGE_DIR, _SCHEMA_NAME))

_TYPES = {"object": dict, "array": list, "string": str, "integer": int,
          "number": (int, float), "boolean": bool}

DEFAULT_VOLUME_MM = (256.0, 256.0, 256.0)
A1_MINI_VOLUME_MM = (180.0, 180.0, 180.0)
H3C_VOLUME_MM = (330.0, 320.0, 325.0)
# One row per printer preset: its build volume and whether it opts into
# print-pose gating (the Z-up checks for centre-of-mass stability, slender
# upright parts and floating cantilevers). A preset that does not opt in still
# has those checks measured, but they never fail a part.
PRINTER_PRESETS = {
    "bambu-x1c-p1s-a1": {"volume_mm": DEFAULT_VOLUME_MM, "gates_print_pose": False},
    "bambu-a1-mini": {"volume_mm": A1_MINI_VOLUME_MM, "gates_print_pose": False},
    "bambu-lab-h3c": {"volume_mm": H3C_VOLUME_MM, "gates_print_pose": True},
}
PRINTER_PRESETS_MM = {name: row["volume_mm"] for name, row in PRINTER_PRESETS.items()}
NOT_GATING_NOTE = "not gating: no print-pose preset declared"


class SpecError(Exception):
    """Raised for any contract violation. Callers map this to exit code 2."""


def _known_preset(name):
    """The preset name, or a SpecError: an unknown name is never read as "no preset"."""
    if not isinstance(name, str) or name not in PRINTER_PRESETS:
        raise SpecError("printer_preset %r is not a known preset (known: %s)"
                        % (name, ", ".join(sorted(PRINTER_PRESETS))))
    return name


def resolve_printer_preset(part, spec):
    """part printer_preset > spec printer_preset; None when neither declares one.
    A declared but unknown name raises SpecError instead of turning gating off."""
    for source in (part, spec):
        if "printer_preset" in source:
            return _known_preset(source["printer_preset"])
    return None


def gates_print_pose(part, spec):
    """True only when the resolved printer preset opts into print-pose gating."""
    name = resolve_printer_preset(part, spec)
    return bool(name and PRINTER_PRESETS[name]["gates_print_pose"])


def resolve_print_volume_mm(part, spec):
    """part print_volume_mm > part printer_preset > spec print_volume_mm > spec printer_preset > default."""
    if "print_volume_mm" in part:
        return list(part["print_volume_mm"]), "part"
    if "printer_preset" in part:
        name = _known_preset(part["printer_preset"])
        return list(PRINTER_PRESETS_MM[name]), "part_preset:%s" % name
    if "print_volume_mm" in spec:
        return list(spec["print_volume_mm"]), "spec"
    if "printer_preset" in spec:
        name = _known_preset(spec["printer_preset"])
        return list(PRINTER_PRESETS_MM[name]), "spec_preset:%s" % name
    return list(DEFAULT_VOLUME_MM), "default"


def _resolve(root, node):
    while "$ref" in node:
        ref = node["$ref"]
        if not ref.startswith("#/"):
            raise SpecError("unsupported $ref %r" % ref)
        cur = root
        for part in ref[2:].split("/"):
            cur = cur[part]
        node = cur
    return node


def _validate(root, node, value, path, errors):
    node = _resolve(root, node)
    if "anyOf" in node:
        closest = None
        for sub in node["anyOf"]:
            trial = []
            _validate(root, sub, value, path, trial)
            if not trial:
                return
            if closest is None or len(trial) < len(closest):
                closest = trial
        errors.append("%s: matches none of the allowed forms (closest form: %s)"
                      % (path, "; ".join(closest or [])))
        return
    t = node.get("type")
    if t:
        py = _TYPES[t]
        ok = isinstance(value, py) and not (t != "boolean" and isinstance(value, bool))
        if t == "number" and isinstance(value, bool):
            ok = False
        if not ok:
            errors.append("%s: expected %s, got %s" % (path, t, type(value).__name__))
            return
    if "enum" in node and value not in node["enum"]:
        errors.append("%s: %r not one of %s" % (path, value, node["enum"]))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in node and value < node["minimum"]:
            errors.append("%s: %s < minimum %s" % (path, value, node["minimum"]))
        if "exclusiveMinimum" in node and value <= node["exclusiveMinimum"]:
            errors.append("%s: %s must be > %s" % (path, value, node["exclusiveMinimum"]))
    if isinstance(value, list):
        if "minItems" in node and len(value) < node["minItems"]:
            errors.append("%s: needs at least %d items" % (path, node["minItems"]))
        if "maxItems" in node and len(value) > node["maxItems"]:
            errors.append("%s: allows at most %d items" % (path, node["maxItems"]))
        item = node.get("items")
        if item:
            for i, v in enumerate(value):
                _validate(root, item, v, "%s[%d]" % (path, i), errors)
    if isinstance(value, dict):
        for key in node.get("required", []):
            if key not in value:
                errors.append("%s: missing required field %r" % (path, key))
        props = node.get("properties", {})
        for key, v in value.items():
            if key in props:
                _validate(root, props[key], v, "%s.%s" % (path, key), errors)


_UNIT_SUFFIXES = {"mm", "deg", "pct", "up"}


def _spellings(name):
    """Forms under which two field names count as one: case, separators, a unit
    suffix and a plural "s" are ignored."""
    words = re.findall(r"[a-z0-9]+", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower())
    stem = words[:]
    while len(stem) > 1 and stem[-1] in _UNIT_SUFFIXES:
        stem.pop()
    return {"".join(words), "".join(stem).rstrip("s")} - {""}


def _known_fields(root, node, value):
    """Fields of the form this value matches; of every allowed form if it matches none."""
    node = _resolve(root, node)
    known = dict(node.get("properties", {}))
    forms = node.get("anyOf", [])
    matching = []
    for form in forms:
        errors = []
        _validate(root, form, value, "", errors)
        if not errors:
            matching.append(form)
    for form in matching or forms:
        known.update(_known_fields(root, form, value))
    return known


def _unknown_fields(root, node, value, path):
    """Yield (path, field, intended) for each field the schema does not name.
    intended is the absent known field it was most likely meant to be, or None."""
    node = _resolve(root, node)
    if isinstance(value, list) and node.get("items"):
        for i, item in enumerate(value):
            yield from _unknown_fields(root, node["items"], item, "%s[%d]" % (path, i))
    known = _known_fields(root, node, value)
    if not isinstance(value, dict) or not known:
        return
    for key, child in value.items():
        if key in known:
            yield from _unknown_fields(root, known[key], child, "%s.%s" % (path, key))
        elif not key.startswith("$"):
            meant = [k for k in known if k not in value and _spellings(k) & _spellings(key)]
            yield path, key, meant[0] if meant else None


def unread_fields(spec, schema=None):
    """Paths of the extra fields a valid spec carries and no check reads."""
    schema = schema or load_schema()
    return ["%s.%s" % (path, key) for path, key, _ in _unknown_fields(schema, schema, spec, "spec")]


def _non_finite(node, path, errors):
    """Every NaN or +-Infinity anywhere in the spec is a contract error: a probe that
    carries one would otherwise be classified as plain empty space."""
    if isinstance(node, float):
        if not math.isfinite(node):
            errors.append("%s: %r is not a finite number" % (path, node))
    elif isinstance(node, dict):
        for key, value in node.items():
            _non_finite(value, "%s.%s" % (path, key), errors)
    elif isinstance(node, list):
        for i, value in enumerate(node):
            _non_finite(value, "%s[%d]" % (path, i), errors)


def _reject_constant(text):
    raise ValueError("invalid JSON constant %s: coordinates and limits must be finite numbers" % text)


def _finite_float(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("number %s is outside the finite range" % text)
    return value


def load_schema(path=SCHEMA_PATH):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def validate(spec, schema=None):
    """Return the spec, or raise SpecError listing every violation found."""
    schema = schema or load_schema()
    errors = []
    if not isinstance(spec, dict):
        raise SpecError("spec root must be a JSON object")
    _non_finite(spec, "spec", errors)
    _validate(schema, schema, spec, "spec", errors)
    errors.extend("%s: unknown field %r, did you mean %r?" % found
                  for found in _unknown_fields(schema, schema, spec, "spec") if found[2])
    ids = set()
    for i, part in enumerate(spec.get("parts", []) if isinstance(spec.get("parts"), list) else []):
        if not isinstance(part, dict):
            continue
        pid = part.get("id")
        if pid in ids:
            errors.append("spec.parts[%d]: duplicate part id %r" % (i, pid))
        ids.add(pid)
        dims = part.get("target_dims_mm")
        if dims is None:
            errors.append("spec.parts[%d] (%s): no target_dims_mm; a part without target "
                          "dimensions cannot be gated" % (i, pid))
        fids = set()
        for j, feat in enumerate(part.get("features", []) or []):
            if not isinstance(feat, dict):
                continue
            fid = feat.get("id") or "f%d" % j
            if fid in fids:
                errors.append("spec.parts[%d].features[%d]: duplicate feature id %r" % (i, j, fid))
            fids.add(fid)
            where = "spec.parts[%d].features[%d]" % (i, j)
            if feat.get("type") == "probe" and not any(feat.get(k) for k in PROBE_FIELDS):
                errors.append("%s: type 'probe' needs at least one of %s"
                              % (where, ", ".join(PROBE_FIELDS)))
            for k, wall in enumerate(feat.get("wall_at") or []):
                if not isinstance(wall, dict):
                    continue
                lo, hi, direction = wall.get("min_mm"), wall.get("max_mm"), wall.get("dir")
                if isinstance(lo, (int, float)) and isinstance(hi, (int, float)) and lo > hi:
                    errors.append("%s.wall_at[%d]: min_mm %s is above max_mm %s" % (where, k, lo, hi))
                vector = finite_vector(direction)
                if vector is not None and math.hypot(*vector) < MIN_DIR_LENGTH:
                    errors.append("%s.wall_at[%d]: dir must not be a zero-length vector" % (where, k))
    if errors:
        raise SpecError("; ".join(errors))
    return spec


def load(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = fh.read()
    except OSError as exc:
        raise SpecError("cannot read spec: %s" % exc)
    try:
        spec = json.loads(raw, parse_constant=_reject_constant, parse_float=_finite_float)
    except ValueError as exc:
        raise SpecError("spec is not valid JSON: %s" % exc)
    return validate(spec)


def select_parts(spec, wanted):
    """wanted: list of part ids or None. Unknown id -> SpecError (exit 2)."""
    parts = spec["parts"]
    if not wanted:
        return parts
    by_id = {p["id"]: p for p in parts}
    missing = [w for w in wanted if w not in by_id]
    if missing:
        raise SpecError("--parts names ids absent from the spec: %s" % ", ".join(missing))
    return [by_id[w] for w in wanted]
