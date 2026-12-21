"""Print settings card: the one page that travels with every part (step 7).

Starting values for common materials on a 0.4 mm nozzle. Your filament maker's numbers win;
change them here or on the card.
"""
from __future__ import annotations

SETTINGS = {
    "PLA":  {"nozzle_c": "210-220", "bed_c": "55-65", "fan": "100 %", "walls": "3 (4 structural)",
             "infill": "15 % gyroid (25-40 % functional)", "brim": "no", "enclosure": "open is fine"},
    "PETG": {"nozzle_c": "240-250", "bed_c": "70-80", "fan": "30-40 %", "walls": "3-4", "infill": "25 %",
             "brim": "no", "enclosure": "open is fine"},
    "ABS":  {"nozzle_c": "250-270", "bed_c": "90-100", "fan": "0-20 %", "walls": "4", "infill": "25-40 %",
             "brim": "yes, 5 mm", "enclosure": "closed; warping risk over 150 mm footprint"},
    "ASA":  {"nozzle_c": "250-270", "bed_c": "90-100", "fan": "0-20 %", "walls": "4", "infill": "25-40 %",
             "brim": "yes, 5 mm", "enclosure": "closed"},
    "TPU":  {"nozzle_c": "220-235", "bed_c": "35-50", "fan": "50 %", "walls": "3", "infill": "15-25 %",
             "brim": "no", "enclosure": "open is fine; print slowly"},
    "PC":   {"nozzle_c": "260-290", "bed_c": "100-110", "fan": "0-20 %", "walls": "4", "infill": "25-40 %",
             "brim": "yes", "enclosure": "closed"},
    "NYLON": {"nozzle_c": "250-280", "bed_c": "70-90", "fan": "0-30 %", "walls": "4", "infill": "25-40 %",
              "brim": "yes", "enclosure": "closed; dry the filament first"},
}


def settings_card(part: str, material: str, orientation: str, supports: str, gate: dict,
                  unverified: list[str] | None = None, files: list[str] | None = None, extra: dict | None = None) -> str:
    s = SETTINGS[material.upper()]
    rows = [("Part", part), ("Material", material.upper()), ("Nozzle temperature", f"{s['nozzle_c']} °C"),
            ("Bed temperature", f"{s['bed_c']} °C"), ("Fan", s["fan"]), ("Walls", s["walls"]),
            ("Infill", s["infill"]), ("Brim", s["brim"]), ("Enclosure", s["enclosure"]),
            ("Orientation", orientation), ("Supports", supports),
            ("Gate", "PASS" if gate.get("PASS") else "FAIL"),
            ("Size (mm)", " x ".join(str(v) for v in gate.get("size_mm", []))),
            ("Volume (mm3)", str(gate.get("volume_mm3", "")))]
    rows += list((extra or {}).items())
    text = [f"# Print settings card: {part}", "", "| Setting | Value |", "|---|---|"]
    text += [f"| {k} | {v} |" for k, v in rows]
    text += ["", "## Still to measure (UNVERIFIED)", ""]
    text += [f"- {u}" for u in (unverified or ["nothing"])]
    if files:
        text += ["", "## Files", ""] + [f"- `{f}`" for f in files]
    text += ["", "Slice only with the material mapping (`python -m design.slice_check job ...`). "
             "Start a print only after the dry run and the owner's yes for this file.", ""]
    return "\n".join(text)
