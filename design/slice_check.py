"""Refuse a slice without the filament/material mapping.

Two checks, both fail closed:

1. Before slicing (`job`): the job file maps every object to a material you have on hand and to a
   filament slot or spool, and the material matches the part's settings card. A job with a
   missing or empty mapping is refused, so the slicer never falls back to whatever is loaded.

2. After slicing (`sliced`): the commands before the first layer load or select a filament.
   A sliced file whose start routine has no load command is refused: it would print with
   whatever happens to be in the nozzle. Reads .gcode, or a .3mf / .zip that holds .gcode.
   The load command and the first-layer marker come from your config (`slicer` section).

    python -m design.slice_check job    job.json    [--config my-prints/config.json]
    python -m design.slice_check sliced part.gcode  [--config my-prints/config.json]
    exit 0 = OK to slice / OK to print, 1 = refused, 2 = the input could not be read

Job file:
    {"part": "PhoneDock", "card_material": "PLA",
     "objects": ["PhoneDock"],
     "material_mapping": {"PhoneDock": {"material": "PLA", "slot": 1}}}
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

from design import config as cfgmod


def check_job(job: dict, cfg: dict) -> list[str]:
    """Problems with a slicing job. An empty list means it may be sliced."""
    problems: list[str] = []
    on_hand = {m.upper() for m in cfg["materials"]}
    objects = job.get("objects")
    mapping = job.get("material_mapping")
    if not objects or not isinstance(objects, list):
        problems.append("the job lists no objects")
        objects = []
    if not mapping or not isinstance(mapping, dict):
        return problems + ["no material mapping: refuse to slice (the slicer would use whatever is loaded)"]
    card = str(job.get("card_material", "")).upper()
    if not card:
        problems.append("card_material is missing: the settings card must name the material")
    for obj in objects:
        m = mapping.get(obj)
        if not isinstance(m, dict):
            problems.append(f"{obj!r} has no material mapping")
            continue
        mat = str(m.get("material", "")).upper()
        if not mat:
            problems.append(f"{obj!r}: no material")
        elif mat not in on_hand:
            problems.append(f"{obj!r}: {mat} is not in your materials on hand ({', '.join(sorted(on_hand))})")
        elif card and mat != card:
            problems.append(f"{obj!r}: mapped to {mat} but the settings card says {card}")
        slot = m.get("slot")
        if slot in (None, "") or (isinstance(slot, bool)):
            problems.append(f"{obj!r}: no filament slot or spool")
    for extra in sorted(set(mapping) - set(objects)):
        problems.append(f"mapping names {extra!r}, which is not an object in this job")
    return problems


def _gcode_texts(path: Path) -> dict[str, str]:
    if path.suffix.lower() in (".3mf", ".zip"):
        with zipfile.ZipFile(path) as z:
            return {n: z.read(n).decode("utf-8", "replace") for n in z.namelist() if n.lower().endswith(".gcode")}
    return {path.name: path.read_text(encoding="utf-8", errors="replace")}


def start_routine_missing(path: str | Path, cfg: dict) -> list[str]:
    """Names of the sliced plates whose start routine loads no filament. Comment lines don't count."""
    load = re.compile(cfg["slicer"]["load_command"])
    marker = re.compile(cfg["slicer"]["first_layer_marker"], re.M)
    texts = _gcode_texts(Path(path))
    if not texts:
        return [f"{Path(path).name}: no G-code inside"]
    bad = []
    for name, text in texts.items():
        m = marker.search(text)
        start = text[:m.start()] if m else text
        if not m or not any(load.match(ln) for ln in start.splitlines() if not ln.lstrip().startswith(";")):
            bad.append(name if m else f"{name} (no first-layer marker found)")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="design.slice_check", description="Refuse a slice without the material mapping.")
    ap.add_argument("what", choices=["job", "sliced"])
    ap.add_argument("file", type=Path)
    ap.add_argument("--config", type=Path)
    a = ap.parse_args(argv)
    try:
        cfg = cfgmod.load(a.config)
        if a.what == "job":
            job = json.loads(a.file.read_text(encoding="utf-8"))
            if not isinstance(job, dict):
                raise ValueError("the job file must be a JSON object")
            problems = check_job(job, cfg)
        else:
            problems = start_routine_missing(a.file, cfg)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        print(f"NOT CHECKED: {exc}", file=sys.stderr)
        return 2
    if problems:
        print(f"REFUSED: {a.file.name}")
        for p in problems:
            print(f"  - {p}")
        return 1
    print(f"OK: {a.file.name} " + ("may be sliced" if a.what == "job" else "loads a filament before the first layer"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
