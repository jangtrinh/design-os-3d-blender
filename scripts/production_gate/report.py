"""Report assembly for the part gate (frozen schema)."""
from __future__ import annotations

import datetime
import hashlib
import os
from pathlib import Path

from . import CHECKER_VERSION

SCHEMA_VERSION = 1
# "waived" = a declared feature the owner chose not to measure (spec waiver).
# It never fails the gate, is never a pass, and is listed under report["waivers"].
STATUS_ORDER = {"fail": 0, "pass": 1, "info": 2, "skip": 3, "waived": 4}
REPO_ROOT = Path(__file__).resolve().parents[2]


def infer_product_dir(*paths) -> Path | None:
    for raw in paths:
        if not raw:
            continue
        p = Path(raw).resolve()
        for anc in [p] + list(p.parents):
            if (anc / "manifest.json").is_file() or ((anc / "cad").is_dir() and (anc / "qa").is_dir()):
                return anc
            if anc == REPO_ROOT:
                break
    return None


def display_relpath(path, product_dir: Path | None = None, repo_root: Path | None = REPO_ROOT) -> str:
    p = Path(path).resolve()
    if product_dir is not None:
        try:
            return p.relative_to(product_dir.resolve()).as_posix()
        except ValueError:
            pass
    if repo_root is not None:
        try:
            return p.relative_to(repo_root.resolve()).as_posix()
        except ValueError:
            pass
    try:
        rel = os.path.relpath(str(p), os.getcwd()).replace("\\", "/")
        if ("/" + "Users/") not in rel:
            return rel
    except ValueError:
        pass
    return p.name


def check(name, status, value=None, limit=None, note=""):
    """The one shape every predicate returns."""
    assert status in STATUS_ORDER, status
    return {"name": name, "status": status, "value": value, "limit": limit, "note": note}


def tol_check(name, value, target, tol, note=""):
    ok = value is not None and abs(value - target) <= tol
    return check(name, "pass" if ok else "fail", value,
                 {"target": target, "tol": tol}, note)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def part_status(checks):
    return "fail" if any(c["status"] == "fail" for c in checks) else "pass"


def collect_waivers(parts):
    """Every waived check of every part, with the owner's recorded words."""
    out = []
    for p in parts:
        for c in p["checks"]:
            if c["status"] == "waived":
                val = c.get("value") or {}
                out.append({"part": p["id"], "feature": val.get("feature"),
                            "check": c["name"], "time": val.get("time"),
                            "owner_words": val.get("owner_words")})
    return out


def assemble(scene, spec_path, spec, parts, units, blender_version, exclusions,
             unchecked, started, scene_sha=None, spec_sha=None):
    """parts: list of per-part dicts already carrying id/object/measured/checks."""
    for p in parts:
        p["status"] = part_status(p["checks"])
    failed = [p["id"] for p in parts if p["status"] == "fail"]
    checked = sorted({c["name"] for p in parts for c in p["checks"]
                      if c["status"] in ("pass", "fail")})
    waivers = collect_waivers(parts)
    waived_names = {w["check"] for w in waivers}
    required = spec.get("required_checks") or []
    # A waived required check is an owner decision, not a missing run; it stays
    # visible under "waivers" instead of failing the gate a second time.
    missing_required = [r for r in required if r not in checked and r not in waived_names]
    for name in missing_required:
        unchecked.append("required_check %r never ran" % name)
    product_dir = infer_product_dir(spec_path, scene)
    return {
        "schema_version": SCHEMA_VERSION,
        "inputs": {
            "scene": display_relpath(scene, product_dir=product_dir) if scene else None,
            "spec": display_relpath(spec_path, product_dir=product_dir),
            "scene_sha256": scene_sha or (sha256_file(scene) if scene and os.path.exists(scene) else None),
            "spec_sha256": spec_sha or sha256_file(spec_path),
        },
        "checker": {"version": CHECKER_VERSION, "blender": blender_version},
        "units": units,
        "parts": parts,
        "failed": failed,
        "required_checks_missing": missing_required,
        "waivers": waivers,
        "exclusions": exclusions,
        "coverage": {"checked": checked, "unchecked": sorted(set(unchecked))},
        "duration_s": round(_now() - started, 3),
        "timestamp": datetime.datetime.now(datetime.timezone.utc)
                     .replace(microsecond=0).isoformat().replace("+00:00", "Z"),
    }


def standing_exclusions(spec):
    """What the gate structurally does NOT prove, made visible in every report."""
    out = [
        "load capacity: not evaluated (no FEA, no coupon test)",
        "print success: not evaluated (no slicer run, no support/adhesion analysis)",
        "assembly fit: not evaluated (no mating-part interference study)",
        "thermal / creep behaviour: not evaluated",
        "surface finish and printer-specific shrinkage: not evaluated",
        "wall-thickness and overhang results are RAY SCREENS, not exhaustive proofs",
    ]
    for lc in spec.get("load_cases") or []:
        out.append("declared load_case not evaluated: %s" % lc)
    for ev in spec.get("physical_evidence") or []:
        out.append("physical evidence still owed: %s" % ev)
    return out


def _now():
    import time
    return time.time()
