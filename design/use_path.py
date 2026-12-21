"""Use-path check: move the real object along its path in and out, and report anything it hits.

A part can pass every geometry check and still be useless: the slot is right, but a nozzle,
handle or latch on the object hits the wall on the way in, because only the part that touches
the slot was modelled. This check moves the WHOLE object's envelope along its path.

    ENVELOPE   axis-aligned boxes (min/max xyz in part coordinates, usually in the seated pose)
               that together cover the object: body, handles, latches, nozzles, overhangs.
               Leave OUT the feature that is meant to run in the slot (a rail, a lip, a neck):
               it is inside the part by design.
    OBSTACLES  axis-aligned boxes: the wall behind the part, a shelf above, a neighbour.
    PART       the exported STL mesh itself.
    PATH       waypoints = offsets of the envelope from the pose the boxes are given in.
               [[0, 0, 80], [0, 0, 0]] = start 80 mm above the seated pose, end seated.
               The envelope is stepped along each straight segment every step_mm or finer.

Overlap up to tolerance_mm (default 0.05 mm) counts as touching, not a hit, so faces that sit on
each other pass. Depth is exact for box against box and an estimate for box against the mesh.

    python -m design.use_path spec.json          writes <spec stem minus _spec>_pathcheck.json
    exit 0 = PASS, 1 = the object hits something or the spec is invalid (fails closed)

Spec file (JSON; relative paths resolve against the spec's folder; other keys such as
"sources" or "not_modelled" are carried into the report):
    {"name": "...", "part_stl": "part.stl", "tolerance_mm": 0.05, "step_mm": 1.0,
     "envelope":  [{"name": "body", "min": [x, y, z], "max": [x, y, z], "source": "measured"}],
     "obstacles": [{"name": "wall", "min": [...], "max": [...]}],
     "waypoints": [[0, 0, 80], [0, 0, 0]]}

Standard library only.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from design import mesh

DEFAULT_TOL_MM = 0.05
DEFAULT_STEP_MM = 1.0


class PathCheckError(Exception):
    def __init__(self, message: str, report: dict | None = None):
        super().__init__(message)
        self.report = report


# ---------------------------------------------------------------- vector helpers

def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


_AXES = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def tri_box_overlap(tri, bmin, bmax) -> bool:
    """Separating-axis test: does the triangle touch the closed box?"""
    c = tuple((bmin[k] + bmax[k]) / 2 for k in range(3))
    h = tuple((bmax[k] - bmin[k]) / 2 for k in range(3))
    v = [_sub(p, c) for p in tri]
    for k in range(3):
        if min(p[k] for p in v) > h[k] or max(p[k] for p in v) < -h[k]:
            return False
    e = (_sub(v[1], v[0]), _sub(v[2], v[1]), _sub(v[0], v[2]))
    n = _cross(e[0], e[1])
    if abs(_dot(n, v[0])) > sum(abs(n[k]) * h[k] for k in range(3)):
        return False
    for edge in e:
        for ax in _AXES:
            a = _cross(edge, ax)
            p = [_dot(q, a) for q in v]
            r = sum(abs(a[k]) * h[k] for k in range(3))
            if min(p) > r or max(p) < -r:
                return False
    return True


def point_in_mesh(tris, p) -> bool:
    """Ray-cast parity test along +x, tilted a little to miss edges."""
    d = (1.0, 1.234e-4, 2.718e-4)
    hits = 0
    for v0, v1, v2 in tris:
        e1, e2 = _sub(v1, v0), _sub(v2, v0)
        pv = _cross(d, e2)
        det = _dot(e1, pv)
        if abs(det) < 1e-12:
            continue
        inv = 1.0 / det
        tv = _sub(p, v0)
        u = _dot(tv, pv) * inv
        if u < 0 or u > 1:
            continue
        qv = _cross(tv, e1)
        w = _dot(d, qv) * inv
        if w < 0 or u + w > 1:
            continue
        if _dot(e2, qv) * inv > 0:
            hits += 1
    return hits % 2 == 1


class Part:
    def __init__(self, tris):
        self.tris = tris
        self.lo = [tuple(min(p[k] for p in t) for k in range(3)) for t in tris]
        self.hi = [tuple(max(p[k] for p in t) for k in range(3)) for t in tris]

    def _touches(self, smin, smax) -> bool:
        for t, lo, hi in zip(self.tris, self.lo, self.hi):
            if all(hi[k] >= smin[k] and lo[k] <= smax[k] for k in range(3)) and tri_box_overlap(t, smin, smax):
                return True
        return point_in_mesh(self.tris, tuple((smin[k] + smax[k]) / 2 for k in range(3)))

    def hit(self, bmin, bmax, tol):
        """(hit, approx depth). The box shrunk by tol on every side is tested; depth is the largest
        extra shrink that still touches, found by bisection."""
        half = min(bmax[k] - bmin[k] for k in range(3)) / 2
        shrink = lambda e: (tuple(b + e for b in bmin), tuple(b - e for b in bmax))  # noqa: E731
        if tol >= half or not self._touches(*shrink(tol)):
            return False, 0.0
        lo, hi = tol, half
        for _ in range(14):
            mid = (lo + hi) / 2
            if self._touches(*shrink(mid)):
                lo = mid
            else:
                hi = mid
        return True, lo


def box_vs_box(amin, amax, bmin, bmax, tol):
    ov = [min(amax[k], bmax[k]) - max(amin[k], bmin[k]) for k in range(3)]
    return all(o > tol for o in ov), min(ov)


def sample_path(waypoints, step_mm):
    """[(distance, offset)] along straight segments, every step_mm or finer; the end is exact."""
    pts = [tuple(float(c) for c in w) for w in waypoints]
    out = [(0.0, pts[0])]
    dist = 0.0
    for a, b in zip(pts, pts[1:]):
        seg = math.dist(a, b)
        if seg == 0:
            continue
        n = max(1, math.ceil(seg / step_mm - 1e-9))
        for i in range(1, n + 1):
            out.append((dist + seg * i / n, tuple(a[k] + (b[k] - a[k]) * i / n for k in range(3))))
        dist += seg
    return out


def _parse_box(b, kind):
    try:
        lo = tuple(float(v) for v in b["min"])
        hi = tuple(float(v) for v in b["max"])
        assert len(lo) == len(hi) == 3 and all(h > l for l, h in zip(lo, hi))
    except Exception:
        raise PathCheckError(f"{kind} {b.get('name', '?') if isinstance(b, dict) else b!r}: "
                             "needs min and max [x, y, z] with max > min")
    return {"name": b.get("name", kind), "min": lo, "max": hi, "source": b.get("source")}


def path_check(part_stl, envelope, obstacles, waypoints, tolerance=DEFAULT_TOL_MM, step=DEFAULT_STEP_MM,
               out_json=None, name=None, extra=None, raise_on_fail=True) -> dict:
    try:
        if not envelope:
            raise PathCheckError("envelope is empty: nothing would be checked (fails closed)")
        if not waypoints or len(waypoints) < 2:
            raise PathCheckError("need at least 2 waypoints (start pose and end pose)")
        if not (tolerance >= 0 and step > 0):
            raise PathCheckError("tolerance must be 0 or more and step more than 0")
        boxes = [_parse_box(b, "envelope") for b in envelope]
        obs = [_parse_box(b, "obstacle") for b in (obstacles or [])]
        tris = mesh.read_stl(part_stl) if isinstance(part_stl, (str, Path)) else list(part_stl)
        part = Part(tris)
        samples = sample_path(waypoints, step)
    except (PathCheckError, OSError, mesh.MeshError, KeyError, TypeError, ValueError) as exc:
        report = {"name": name, "PASS": False, "error": str(exc), **(extra or {})}
        return _finish(report, out_json, raise_on_fail)

    first = None
    pairs: dict[str, dict] = {}
    for i, (dist, off) in enumerate(samples):
        for bx in boxes:
            bmin = tuple(bx["min"][k] + off[k] for k in range(3))
            bmax = tuple(bx["max"][k] + off[k] for k in range(3))
            targets = [("part", *part.hit(bmin, bmax, tolerance))]
            targets += [(ob["name"], *box_vs_box(bmin, bmax, ob["min"], ob["max"], tolerance)) for ob in obs]
            for target, hit, depth in targets:
                if not hit:
                    continue
                rec = pairs.setdefault(f"{bx['name']} -> {target}", {
                    "envelope_box": bx["name"], "hit": target, "first_step": i,
                    "first_distance_mm": round(dist, 3), "first_offset_mm": [round(v, 3) for v in off],
                    "max_depth_mm": 0.0, "steps_in_collision": 0, "depth_is_estimate": target == "part"})
                rec["steps_in_collision"] += 1
                rec["max_depth_mm"] = max(rec["max_depth_mm"], round(depth, 3))
                if first is None:
                    first = {"step": i, "distance_mm": round(dist, 3), "offset_mm": [round(v, 3) for v in off],
                             "envelope_box": bx["name"], "hit": target, "overlap_depth_mm": round(depth, 3),
                             "depth_is_estimate": target == "part", "start_pose_already_colliding": i == 0}
    report = {
        "name": name, "PASS": first is None, "tolerance_mm": tolerance, "step_mm": step,
        "steps_checked": len(samples), "path_length_mm": round(samples[-1][0], 3),
        "waypoints": [[float(c) for c in w] for w in waypoints],
        "first_collision": first, "collisions_by_pair": list(pairs.values()),
        "envelope": [{**b, "min": list(b["min"]), "max": list(b["max"])} for b in boxes],
        "obstacles": [{**b, "min": list(b["min"]), "max": list(b["max"])} for b in obs],
        "part_triangles": len(tris), **(extra or {})}
    return _finish(report, out_json, raise_on_fail)


def _finish(report, out_json, raise_on_fail):
    if out_json:
        Path(out_json).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if raise_on_fail and not report["PASS"]:
        raise PathCheckError(summary(report), report)
    return report


def summary(report) -> str:
    if report.get("error"):
        return f"path check FAILED (invalid input): {report['error']}"
    if report["PASS"]:
        return f"path check PASS: {report['steps_checked']} steps, no collisions"
    f = report["first_collision"]
    return (f"path check FAILED: {f['envelope_box']!r} hits {f['hit']!r} at step {f['step']} "
            f"({f['distance_mm']} mm along the path, offset {f['offset_mm']}), overlap {f['overlap_depth_mm']} mm")


def run_spec(spec_path, raise_on_fail=False):
    spec_path = Path(spec_path).resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    stl = Path(spec["part_stl"])
    stl = stl if stl.is_absolute() else spec_path.parent / stl
    stem = spec_path.stem[:-len("_spec")] if spec_path.stem.endswith("_spec") else spec_path.stem
    out_json = spec_path.parent / (stem + ("" if stem.endswith("_pathcheck") else "_pathcheck") + ".json")
    known = {"name", "part_stl", "tolerance_mm", "step_mm", "envelope", "obstacles", "waypoints"}
    extra = {k: v for k, v in spec.items() if k not in known}
    extra["spec_file"] = spec_path.name
    report = path_check(stl, spec.get("envelope"), spec.get("obstacles"), spec.get("waypoints"),
                        tolerance=spec.get("tolerance_mm", DEFAULT_TOL_MM), step=spec.get("step_mm", DEFAULT_STEP_MM),
                        out_json=out_json, name=spec.get("name"), extra=extra, raise_on_fail=raise_on_fail)
    return report, out_json


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 1
    try:
        report, out_json = run_spec(argv[0])
    except (OSError, ValueError, KeyError) as exc:
        print(f"FAIL: path check could not read the spec: {exc}", file=sys.stderr)
        return 1
    print(("PASS: " if report["PASS"] else "FAIL: ") + summary(report))
    print(f"report: {out_json}")
    for p in report.get("collisions_by_pair", []):
        print(f"  {p['envelope_box']} -> {p['hit']}: first at step {p['first_step']} "
              f"(offset {p['first_offset_mm']}), max depth {p['max_depth_mm']} mm, {p['steps_in_collision']} steps")
    return 0 if report["PASS"] else 1


if __name__ == "__main__":
    sys.exit(main())
