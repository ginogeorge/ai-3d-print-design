"""Part template, standard library only. Copy it, rename it, fill in the parameters.

    python templates/part_template.py --out out/MyPart [--config my-prints/config.json]

The pattern, whatever CAD tool builds the shape:
  1. Every size is a named parameter at the top, with the reason next to it. No raw numbers in
     the geometry: a size that must follow a parameter is written from the parameter names.
  2. Work out the expected volume and size of each build stage by hand, from the parameters.
  3. Build stage by stage and measure each one against those numbers (gate.check_stage).
     A cut that leaves the volume unchanged has missed; a join that adds a body didn't touch.
  4. Run the fail-closed gate on the part in print orientation. Write files only after PASS.

This template builds shapes that are one side profile pushed out to a width (design.mesh
.extrude_profile): brackets, docks, rails, clips, spacers. For holes, fillets and anything not
a straight extrusion, use a CAD program: templates/build123d_part_template.py shows the same
steps in build123d (free), and the same steps work when an AI drives SolidCraft, Autodesk
Fusion or SolidWorks through its own connector or add-in.

The example below is a 40 x 20 x 10 mm block with a 45 degree chamfer on one top edge.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from design import config as cfgmod  # noqa: E402
from design import gate as gatemod  # noqa: E402
from design import mesh  # noqa: E402

NAME = "ExamplePart"
VERSION = "v1"

# ---------------------------------------------------------------- parameters (mm)
PARAMS = {
    "length":  (40.0, "X: extrusion width"),
    "depth":   (20.0, "Y: front to back"),
    "height":  (10.0, "Z: on the bed"),
    "chamfer": (4.0,  "45 degree chamfer on the back top edge"),
}


def values() -> dict:
    return {k: v for k, (v, _) in PARAMS.items()}


def min_wall(p: dict) -> float:
    return min(p["depth"], p["height"]) - p["chamfer"]     # thinnest section through the chamfer


def stages(p: dict):
    """(stage, side profile in Y-Z, expected volume, expected size [x, y, z]), worked out by hand."""
    L, D, H, c = p["length"], p["depth"], p["height"], p["chamfer"]
    block = [(0, 0), (D, 0), (D, H), (0, H)]
    chamfered = [(0, 0), (D, 0), (D, H - c), (D - c, H), (0, H)]
    return [("block", block, L * D * H, [L, D, H]),
            ("block - chamfer", chamfered, L * D * H - 0.5 * c * c * L, [L, D, H])]


def build(p: dict) -> list:
    tris = None
    for stage, profile, expected_v, expected_size in stages(p):
        tris = mesh.extrude_profile(profile, p["length"])
        rec = gatemod.check_stage(stage, tris, expected_v, expected_size)
        print(f"  stage {stage}: {rec['volume_mm3']} mm3 (expected {rec['expected_volume_mm3']})")
    return tris


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build, gate and export one part.")
    ap.add_argument("--out", type=Path, default=Path("out") / NAME)
    ap.add_argument("--config", type=Path)
    a = ap.parse_args(argv)
    cfg = cfgmod.load(a.config)
    p = values()
    stem = f"{NAME}_{VERSION}"
    tris = build(p)
    report = gatemod.gate(tris, stem, min_wall(p), cfg, raise_on_fail=False)
    print(gatemod.summary(report))
    if not report["PASS"]:
        return 1
    mesh.write_stl(tris, a.out / f"{stem}.stl")
    mesh.write_3mf(tris, a.out / f"{stem}.3mf", stem)
    (a.out / f"{stem}_validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {a.out.as_posix()}/{stem}.stl, .3mf and _validation.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
