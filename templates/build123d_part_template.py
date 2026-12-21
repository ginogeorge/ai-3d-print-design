"""Part template for build123d, a free Python CAD library (https://github.com/gumyr/build123d).

    pip install build123d
    python templates/build123d_part_template.py --out out/PhoneDock_b123d [--config my-prints/config.json]

Builds the sample phone dock with real CAD features (boxes joined stage by stage and a cable
hole cut through the floor of the slot), measures each stage against the volume worked
out by hand, then exports STL, 3MF and STEP (the STEP opens in SolidWorks, AutoCAD, Fusion or
FreeCAD) and runs the same fail-closed gate on the exported STL. Files are written only on PASS.

The same steps work when an AI drives SolidCraft, Autodesk Fusion or SolidWorks through its own
connector or add-in: named parameters, a measured stage after each feature, the gate on the export.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from design import config as cfgmod  # noqa: E402
from design import gate as gatemod  # noqa: E402

NAME = "PhoneDock"
VERSION = "v1_b123d"

# ---------------------------------------------------------------- parameters (mm)
PARAMS = {
    "width":      (80.0, "X: dock width"),
    "base_depth": (70.0, "Y: footprint"),
    "base_h":     (10.0, "Z: floor"),
    "lip_t":      (8.0,  "front lip thickness"),
    "lip_h":      (22.0, "front lip height"),
    "phone_t":    (11.0, "phone thickness in its case - UNVERIFIED"),
    "clearance":  (0.5,  "loose fit per side"),
    "back_t":     (8.0,  "back support thickness"),
    "back_h":     (90.0, "back support height"),
    "cable_d":    (8.0,  "cable hole through the floor of the slot"),
}


def values() -> dict:
    p = {k: v for k, (v, _) in PARAMS.items()}
    p["slot_w"] = p["phone_t"] + 2 * p["clearance"]
    p["back_y"] = p["lip_t"] + p["slot_w"]
    return p


def stage_check(stage: str, part, expected_v: float, rel: float = 0.005) -> None:
    """build123d measures the B-rep; compare it with the number worked out by hand."""
    v = part.volume
    print(f"  stage {stage}: {v:.1f} mm3 (expected {expected_v:.1f})")
    if abs(v - expected_v) > rel * expected_v:
        raise gatemod.GateError(f"stage {stage!r}: volume {v:.1f} mm3, expected {expected_v:.1f}")


def build(p: dict):
    from build123d import Box, Cylinder, Pos, Align  # imported here so the module loads without it

    W, D, bh = p["width"], p["base_depth"], p["base_h"]
    corner = (Align.MIN, Align.MIN, Align.MIN)
    part = Box(W, D, bh, align=corner)
    stage_check("base", part, W * D * bh)

    part += Pos(0, 0, bh) * Box(W, p["lip_t"], p["lip_h"] - bh, align=corner)
    v = W * D * bh + W * p["lip_t"] * (p["lip_h"] - bh)
    stage_check("front lip", part, v)

    part += Pos(0, p["back_y"], bh) * Box(W, p["back_t"], p["back_h"] - bh, align=corner)
    v += W * p["back_t"] * (p["back_h"] - bh)
    stage_check("back support", part, v)

    hole = Pos(W / 2, p["lip_t"] + p["slot_w"] / 2, 0) * Cylinder(p["cable_d"] / 2, bh,
                                                                   align=(Align.CENTER, Align.CENTER, Align.MIN))
    part -= hole
    v -= math.pi * (p["cable_d"] / 2) ** 2 * bh
    stage_check("cable hole", part, v)
    return part


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build the dock in build123d, gate it, export STL/3MF/STEP.")
    ap.add_argument("--out", type=Path, default=ROOT / "out" / "PhoneDock_b123d")
    ap.add_argument("--config", type=Path)
    a = ap.parse_args(argv)
    try:
        from build123d import export_step, export_stl, Mesher
    except ImportError:
        print("build123d is not installed: pip install build123d (or use templates/part_template.py)")
        return 2
    cfg = cfgmod.load(a.config)
    p = values()
    part = build(p)
    a.out.mkdir(parents=True, exist_ok=True)
    stem = f"{NAME}_{VERSION}"
    stl = a.out / f"{stem}.stl"
    export_stl(part, str(stl))
    min_wall = min(p["lip_t"], p["back_t"], p["base_h"])
    report = gatemod.gate(stl, stem, min_wall, cfg, raise_on_fail=False)
    print(gatemod.summary(report))
    if not report["PASS"]:
        stl.unlink()          # remove the file this run just wrote, so nothing ungated is left behind
        return 1
    export_step(part, str(a.out / f"{stem}.step"))
    m = Mesher()
    m.add_shape(part)
    m.write(str(a.out / f"{stem}.3mf"))
    (a.out / f"{stem}_validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {a.out.as_posix()}/{stem}.stl, .step, .3mf and _validation.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
