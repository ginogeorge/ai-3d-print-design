"""Sample part: an upright desk dock for a phone. Invented for this guide; runs offline.

    python examples/phone_dock.py                         # build, gate, use-path check, files in out/phone_dock/
    python examples/phone_dock.py --set width=300         # too wide for the bed: the gate refuses
    python examples/phone_dock.py --phone-thickness 13    # a thicker case: the use-path check refuses

It follows templates/part_template.py: every size is a named parameter at the top, each build
stage is measured against the volume and size worked out by hand, and nothing is written
unless the gate passes. The phone sizes are made up and marked UNVERIFIED: measure your own.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from design import config as cfgmod  # noqa: E402
from design import gate as gatemod  # noqa: E402
from design import mesh, use_path  # noqa: E402
from design.card import settings_card  # noqa: E402

NAME = "PhoneDock"
VERSION = "v1"
MATERIAL = "PLA"

# ---------------------------------------------------------------- parameters (mm)
# name: (value, why). The geometry below uses only these names.
PARAMS = {
    "width":       (80.0, "X: dock width, a little wider than the phone"),
    "base_depth":  (70.0, "Y: footprint front to back, for stability"),
    "base_h":      (10.0, "Z: floor thickness under the slot"),
    "lip_t":       (8.0,  "front lip thickness (structural wall)"),
    "lip_h":       (22.0, "front lip height from the bed"),
    "phone_t":     (11.0, "phone thickness in its case - UNVERIFIED, measure yours"),
    "clearance":   (0.5,  "loose fit per side (design rules: 0.40-0.50 mm)"),
    "back_t":      (8.0,  "back support thickness"),
    "back_h":      (90.0, "back support height from the bed"),
    "brace":       (15.0, "45 degree brace behind the back support (no ledge in mid-air)"),
}
# The phone itself, for the use-path check. All UNVERIFIED example sizes.
PHONE = {"width": 75.0, "height": 150.0, "bump_from_top": 5.0, "bump_len": 25.0, "bump_t": 1.5}
UNVERIFIED = ["phone thickness in its case (phone_t)", "phone width and height", "camera bump size and position"]


def values(overrides: dict | None = None) -> dict:
    p = {k: v for k, (v, _) in PARAMS.items()}
    for k, v in (overrides or {}).items():
        if k not in p:
            raise SystemExit(f"unknown parameter {k!r}; choose from {', '.join(p)}")
        p[k] = float(v)
    p["slot_w"] = p["phone_t"] + 2 * p["clearance"]
    p["back_y"] = p["lip_t"] + p["slot_w"]                  # front face of the back support
    if p["back_y"] + p["back_t"] + p["brace"] > p["base_depth"]:
        raise SystemExit("the brace runs past the end of the base: make base_depth bigger")
    return p


def min_wall(p: dict) -> float:
    return min(p["lip_t"], p["back_t"], p["base_h"])


# ---------------------------------------------------------------- geometry, in stages
def stages(p: dict) -> list[tuple[str, list, float, list]]:
    """(stage, side profile in Y-Z, expected volume, expected size [x, y, z]). Expected numbers are
    worked out by hand from the parameters, not measured from the profile."""
    W, D, bh = p["width"], p["base_depth"], p["base_h"]
    lt, lh, by, bt, bkh, br = p["lip_t"], p["lip_h"], p["back_y"], p["back_t"], p["back_h"], p["brace"]
    base = [(0, 0), (D, 0), (D, bh), (0, bh)]
    with_lip = [(0, 0), (D, 0), (D, bh), (lt, bh), (lt, lh), (0, lh)]
    full = [(0, 0), (D, 0), (D, bh), (by + bt + br, bh), (by + bt, bh + br), (by + bt, bkh),
            (by, bkh), (by, bh), (lt, bh), (lt, lh), (0, lh)]
    v_base = D * bh * W
    v_lip = v_base + lt * (lh - bh) * W
    v_full = v_lip + bt * (bkh - bh) * W + 0.5 * br * br * W
    return [("base", base, v_base, [W, D, bh]),
            ("base + front lip", with_lip, v_lip, [W, D, lh]),
            ("base + lip + back support + brace", full, v_full, [W, D, bkh])]


def build(p: dict, log=print) -> list:
    tris = None
    for stage, profile, expected_v, expected_size in stages(p):
        tris = mesh.extrude_profile(profile, p["width"])
        rec = gatemod.check_stage(stage, tris, expected_v, expected_size)
        log(f"  stage {stage}: {rec['volume_mm3']} mm3 (expected {rec['expected_volume_mm3']}), size {rec['size_mm']}")
    return tris  # already in print orientation: base on the bed, Z up


# ---------------------------------------------------------------- use-path check
def pathcheck_spec(p: dict, stl_name: str, phone_t: float | None = None) -> dict:
    """The phone drops straight down into the slot, from 100 mm above to seated on the floor."""
    t = p["phone_t"] if phone_t is None else phone_t
    x0 = (p["width"] - PHONE["width"]) / 2
    y0 = p["lip_t"] + p["clearance"]
    z0 = p["base_h"]
    top = z0 + PHONE["height"]
    return {
        "name": f"{NAME}_{VERSION} phone path" + ("" if phone_t is None else f" (case {t} mm)"),
        "part_stl": stl_name,
        "tolerance_mm": 0.05, "step_mm": 1.0,
        "envelope": [
            {"name": "phone_body", "min": [x0, y0, z0], "max": [x0 + PHONE["width"], y0 + t, top],
             "source": "UNVERIFIED example size"},
            {"name": "camera_bump", "min": [x0 + 5, y0 + t, top - PHONE["bump_from_top"] - PHONE["bump_len"]],
             "max": [x0 + 30, y0 + t + PHONE["bump_t"], top - PHONE["bump_from_top"]],
             "source": "UNVERIFIED example size"}],
        "obstacles": [{"name": "desk", "min": [-200, -200, -50], "max": [300, 300, 0], "source": "the desk top"}],
        "waypoints": [[0, 0, 100], [0, 0, 0]],
        "not_modelled": ["charging cable plug (the dock has no cable cut-out in v1)"],
    }


# ---------------------------------------------------------------- run
def run(out_dir: Path, overrides: dict | None = None, phone_t: float | None = None,
        cfg: dict | None = None, log=print) -> dict:
    """Build, gate, path-check and write the files. Returns a summary; writes nothing if the gate fails."""
    cfg = cfg or cfgmod.load()
    p = values(overrides)
    stem = f"{NAME}_{VERSION}"
    log(f"{stem}: building")
    tris = build(p, log)
    report = gatemod.gate(tris, stem, min_wall(p), cfg, raise_on_fail=False)
    log(("  " if report["PASS"] else "  REFUSED: ") + gatemod.summary(report))
    if not report["PASS"]:
        return {"gate": report, "files": []}

    out_dir.mkdir(parents=True, exist_ok=True)
    stl = mesh.write_stl(tris, out_dir / f"{stem}.stl")
    mesh.write_3mf(tris, out_dir / f"{stem}.3mf", stem)
    (out_dir / f"{stem}_validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    spec = pathcheck_spec(p, stl.name, phone_t)
    spec_path = out_dir / f"{stem}_pathcheck_spec.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    path_report, path_json = use_path.run_spec(spec_path)
    log(("  " if path_report["PASS"] else "  REFUSED: ") + use_path.summary(path_report))

    files = [f"{stem}.stl", f"{stem}.3mf", f"{stem}_validation.json", spec_path.name, path_json.name]
    if path_report["PASS"]:
        card = settings_card(stem, MATERIAL, "base flat on the bed, as modelled", "none (no overhang over 45 degrees)",
                             report, UNVERIFIED, files + [f"{stem}_card.md"],
                             {"STEP": "from your CAD program (the build123d template writes one)"})
        (out_dir / f"{stem}_card.md").write_text(card, encoding="utf-8")
        job = {"part": stem, "card_material": MATERIAL, "objects": [stem],
               "material_mapping": {stem: {"material": MATERIAL, "slot": 1}}}
        (out_dir / f"{stem}_job.json").write_text(json.dumps(job, indent=2) + "\n", encoding="utf-8")
        files += [f"{stem}_card.md", f"{stem}_job.json"]
    return {"gate": report, "path": path_report, "files": files, "dir": out_dir}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=ROOT / "out" / "phone_dock")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="change a parameter")
    ap.add_argument("--phone-thickness", type=float, help="check a different phone or case in the same dock")
    ap.add_argument("--config", type=Path, help="your config.json (bed size, margin, nozzle)")
    a = ap.parse_args(argv)
    overrides = dict(s.split("=", 1) for s in a.set)
    result = run(a.out, overrides, a.phone_thickness, cfgmod.load(a.config))
    ok = result["gate"]["PASS"] and result.get("path", {}).get("PASS", False)
    if ok:
        print(f"wrote {a.out.as_posix()}/: {', '.join(result['files'])}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
