"""Fail-closed delivery gate: no file leaves the design step unless every check passes.

Checks, on the part in its print orientation:
    one_solid          the mesh is exactly the expected number of separate bodies (default 1)
    watertight         every edge is shared by two triangles, in opposite directions; no flat triangles
    volume_positive    the enclosed volume is more than 0 (normals point outwards)
    fits_bed           each side is at most the bed size minus the margin on both sides
    sits_on_bed        the lowest point is at Z = 0, so the slicer doesn't drop or float it
    min_wall_declared  the script declared its thinnest wall, and it is at least two nozzle widths

A missing input counts as a FAIL. gate() raises GateError on any failure, so nothing is
exported or delivered unless it returns.

    python -m design.gate part.stl --name PhoneDock --min-wall 8 [--config my-prints/config.json] [--out report.json]
    exit 0 = PASS, 1 = FAIL, 2 = the input could not be read
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from design import config as cfgmod
from design import mesh


class GateError(AssertionError):
    def __init__(self, message: str, report: dict | None = None):
        super().__init__(message)
        self.report = report


def gate(part, name: str, min_wall_mm: float | None, cfg: dict | None = None,
         expected_bodies: int = 1, out_json: str | Path | None = None, raise_on_fail: bool = True) -> dict:
    """part = an STL path or a list of triangles in print orientation."""
    if not name:
        raise GateError("gate: a part name is required")
    cfg = cfg or cfgmod.load()
    limits = cfgmod.build_limits(cfg)
    wall_floor = cfgmod.min_wall(cfg)
    checks: dict[str, bool] = {}
    report: dict = {"name": name}
    try:
        tris = mesh.read_stl(part) if isinstance(part, (str, Path)) else list(part or [])
        if not tris:
            raise mesh.MeshError("the mesh has no triangles")
        edges = mesh.edge_report(tris)
        vol = mesh.volume(tris)
        lo, hi = mesh.bbox(tris)
        size = [hi[k] - lo[k] for k in range(3)]
        n_bodies = mesh.bodies(tris)
    except (OSError, mesh.MeshError) as exc:
        report.update({"PASS": False, "error": str(exc)})
        return _finish(report, out_json, raise_on_fail)

    checks["one_solid"] = n_bodies == expected_bodies
    checks["watertight"] = (edges["open_edges"] == 0 and edges["flipped_or_shared_edges"] == 0
                            and edges["degenerate_triangles"] == 0)
    checks["volume_positive"] = vol > 0
    checks["fits_bed"] = all(0 < s <= lim + 1e-6 for s, lim in zip(size, limits))
    checks["sits_on_bed"] = abs(lo[2]) <= 0.01
    checks["min_wall_declared"] = isinstance(min_wall_mm, (int, float)) and min_wall_mm >= wall_floor
    report.update({
        "checks": checks,
        "PASS": all(checks.values()),
        "volume_mm3": round(vol, 2),
        "size_mm": [round(s, 2) for s in size],
        "build_limit_mm": limits,
        "bed_mm": cfg["printer"]["bed_mm"],
        "margin_mm": cfg["printer"]["margin_mm"],
        "bodies": n_bodies,
        "min_wall_mm": min_wall_mm,
        "min_wall_floor_mm": wall_floor,
        "edges": edges,
        "triangles": len(tris),
    })
    return _finish(report, out_json, raise_on_fail)


def check_stage(stage: str, tris, expected_volume: float, expected_size: list[float],
                tol_pct: float = 0.5, tol_mm: float = 0.05) -> dict:
    """Measure one build stage against the numbers worked out by hand from the parameters.

    A cut that leaves the volume unchanged has missed; a join that adds a body didn't touch.
    Raises GateError when the volume is off by more than tol_pct percent or a side by more than tol_mm."""
    vol = mesh.volume(tris)
    lo, hi = mesh.bbox(tris)
    size = [hi[k] - lo[k] for k in range(3)]
    rec = {"stage": stage, "volume_mm3": round(vol, 2), "expected_volume_mm3": round(expected_volume, 2),
           "size_mm": [round(s, 3) for s in size], "expected_size_mm": [round(s, 3) for s in expected_size],
           "bodies": mesh.bodies(tris)}
    off_pct = abs(vol - expected_volume) / expected_volume * 100 if expected_volume else float("inf")
    bad_size = [k for k in range(3) if abs(size[k] - expected_size[k]) > tol_mm]
    if off_pct > tol_pct or bad_size or rec["bodies"] != 1:
        raise GateError(f"stage {stage!r} does not measure as expected: {rec}", rec)
    return rec


def _finish(report: dict, out_json, raise_on_fail: bool) -> dict:
    if out_json:
        Path(out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(out_json).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if raise_on_fail and not report["PASS"]:
        raise GateError(summary(report), report)
    return report


def summary(report: dict) -> str:
    if report.get("error"):
        return f"{report['name']}: gate FAILED, input unusable ({report['error']}). Do not export or deliver."
    if report["PASS"]:
        return f"{report['name']}: gate PASS, {report['size_mm']} mm, {report['volume_mm3']} mm3"
    failed = [k for k, v in report["checks"].items() if not v]
    why = []
    if "fits_bed" in failed:
        why.append(f"size {report['size_mm']} mm is over the limit {report['build_limit_mm']} mm "
                   f"(bed {report['bed_mm']} minus {report['margin_mm']} mm each side)")
    if "min_wall_declared" in failed:
        why.append(f"declared wall {report['min_wall_mm']} mm, needs at least {report['min_wall_floor_mm']} mm")
    if "one_solid" in failed:
        why.append(f"{report['bodies']} separate bodies")
    if "watertight" in failed:
        why.append(f"mesh not closed: {report['edges']}")
    return (f"{report['name']}: gate FAILED {failed}" + (f" - {'; '.join(why)}" if why else "")
            + ". Do not export or deliver.")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="design.gate", description="Fail-closed delivery gate for an STL.")
    ap.add_argument("stl", type=Path)
    ap.add_argument("--name", required=True)
    ap.add_argument("--min-wall", type=float, help="the thinnest wall the part models, in mm")
    ap.add_argument("--bodies", type=int, default=1, help="separate bodies expected (print-in-place parts)")
    ap.add_argument("--config", type=Path, help="your config.json (default: 256 mm bed, 2 mm margin, 0.4 nozzle)")
    ap.add_argument("--out", type=Path, help="write the report JSON here")
    a = ap.parse_args(argv)
    try:
        cfg = cfgmod.load(a.config)
    except cfgmod.ConfigError as exc:
        print(f"NOT CHECKED: {exc}", file=sys.stderr)
        return 2
    report = gate(a.stl, a.name, a.min_wall, cfg, a.bodies, a.out, raise_on_fail=False)
    print(("PASS: " if report["PASS"] else "FAIL: ") + summary(report))
    if report.get("error"):
        return 2
    return 0 if report["PASS"] else 1


if __name__ == "__main__":
    sys.exit(main())
