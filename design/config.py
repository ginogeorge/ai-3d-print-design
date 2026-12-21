"""The reader's printer and workshop settings (written by `python -m design.setup`).

Every check reads its numbers from here, so nothing assumes one printer. Without a config file
the defaults below are used: a 256 x 256 x 256 mm bed, 2 mm margin, 0.4 mm nozzle.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

KNOWN_MATERIALS = ("PLA", "PETG", "ABS", "ASA", "TPU", "PC", "NYLON")
APPROVAL_ITEMS = ("start-print", "publish", "delete-files", "buy-filament")

DEFAULTS = {
    "printer": {"name": "Example printer", "bed_mm": [256.0, 256.0, 256.0], "margin_mm": 2.0, "nozzle_mm": 0.4},
    "units": "mm",
    "cad": "build123d",
    "materials": ["PLA"],
    "approvals": list(APPROVAL_ITEMS),
    "records": {"kind": "folder", "path": "records"},
    "agent": "claude-code",
    "slicer": {
        # A sliced file must load or select a filament before the first layer.
        # T0, T1 ... select a tool or filament on most firmware; change it if your slicer writes another command.
        "load_command": r"^\s*T\d+\b",
        "first_layer_marker": r"^;\s*(LAYER_CHANGE|CHANGE_LAYER|LAYER:\s*0)",
    },
}


class ConfigError(ValueError):
    """The config can't be used. The message says which value to fix."""


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def validate(cfg: dict) -> dict:
    p = cfg.get("printer", {})
    bed = p.get("bed_mm")
    if not (isinstance(bed, list) and len(bed) == 3 and all(isinstance(v, (int, float)) and v > 0 for v in bed)):
        raise ConfigError("printer.bed_mm must be three positive numbers [x, y, z]")
    margin = p.get("margin_mm")
    if not isinstance(margin, (int, float)) or margin < 0 or any(2 * margin >= v for v in bed):
        raise ConfigError("printer.margin_mm must be 0 or more and leave room on the bed")
    nozzle = p.get("nozzle_mm")
    if not isinstance(nozzle, (int, float)) or not 0.1 <= nozzle <= 2.0:
        raise ConfigError("printer.nozzle_mm must be between 0.1 and 2.0")
    mats = cfg.get("materials")
    if not mats or not all(isinstance(m, str) and m.upper() in KNOWN_MATERIALS for m in mats):
        raise ConfigError(f"materials must list one or more of {', '.join(KNOWN_MATERIALS)}")
    if "start-print" not in cfg.get("approvals", []):
        raise ConfigError("approvals must include start-print: a print never starts without a yes")
    return cfg


def load(path: str | Path | None = None) -> dict:
    """Defaults, overlaid with the reader's config file when one is given."""
    if path is None:
        return validate(copy.deepcopy(DEFAULTS))
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"cannot read config {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError("the config file must be a JSON object")
    return validate(_merge(DEFAULTS, data))


def build_limits(cfg: dict) -> list[float]:
    """Largest part size per axis: bed minus the margin on both sides."""
    p = cfg["printer"]
    return [round(v - 2 * p["margin_mm"], 4) for v in p["bed_mm"]]


def min_wall(cfg: dict) -> float:
    """Thinnest wall that prints reliably: two lines of the nozzle (0.8 mm for a 0.4 mm nozzle)."""
    return round(2 * cfg["printer"]["nozzle_mm"], 4)
