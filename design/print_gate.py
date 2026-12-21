"""Print gate: a read-only dry run, then one print per yes that names the file.

Nothing here talks to a printer. It decides whether ONE sliced file may be sent, once, by
your own printer tool (the printer's app, its connector, or you at the printer).

    python -m design.print_gate dry-run --file part.gcode [--config c.json] [--log records/print_log.json]
        Reads only. Checks the file exists, its start routine loads a filament (design.slice_check),
        and prints name, size and sha256. Writes <file>.dryrun.json next to the file.

    python -m design.print_gate clear --file part.gcode --approval approval.json [--log records/print_log.json]
        Exit 0 only when the approval names this exact file (name and sha256 from the dry run),
        says who approved it, and has not been used before. Then it records the approval as
        used, so the same yes can't start a second print. Send the file with your tool after this.

approval.json, written by the person (never by the agent):
    {"file": "PhoneDock_PLA.gcode", "sha256": "<from the dry run>", "approved_by": "owner",
     "note": "one print, PLA, slot 1"}
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from design import config as cfgmod
from design import slice_check


class PrintGateError(Exception):
    pass


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def dry_run(path: Path, cfg: dict) -> dict:
    if not path.is_file():
        raise PrintGateError(f"{path.name}: file not found")
    missing = slice_check.start_routine_missing(path, cfg)
    report = {"file": path.name, "bytes": path.stat().st_size, "sha256": sha256(path),
              "start_routine_ok": not missing, "problems": missing,
              "next": "write approval.json naming this file and sha256, then run `clear`" if not missing
              else "slice again with the material mapping; this file must not be printed"}
    (path.parent / (path.name + ".dryrun.json")).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def _load_log(log: Path) -> list:
    if not log.exists():
        return []
    data = json.loads(log.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise PrintGateError(f"{log}: the print log must be a JSON list")
    return data


def clear(path: Path, approval: Path, log: Path, cfg: dict, now: datetime | None = None) -> dict:
    if not approval.is_file():
        raise PrintGateError("no approval file: a print needs the owner's yes for this exact file")
    a = json.loads(approval.read_text(encoding="utf-8"))
    if not isinstance(a, dict):
        raise PrintGateError("the approval must be a JSON object")
    if not path.is_file():
        raise PrintGateError(f"{path.name}: file not found")
    if a.get("file") != path.name:
        raise PrintGateError(f"the approval names {a.get('file')!r}, not {path.name!r}")
    digest = sha256(path)
    if a.get("sha256") != digest:
        raise PrintGateError("the file changed since the dry run (sha256 differs): dry-run it again and ask again")
    if not str(a.get("approved_by", "")).strip():
        raise PrintGateError("the approval doesn't say who approved it")
    if slice_check.start_routine_missing(path, cfg):
        raise PrintGateError("the start routine loads no filament: slice again with the material mapping")
    entries = _load_log(log)
    approval_id = hashlib.sha256(json.dumps(a, sort_keys=True).encode()).hexdigest()[:16]
    if any(e.get("approval_id") == approval_id for e in entries):
        raise PrintGateError("this approval was already used for a print: one print per yes")
    entry = {"approval_id": approval_id, "file": path.name, "sha256": digest, "approved_by": a["approved_by"],
             "cleared_at": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"), "note": a.get("note", "")}
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(json.dumps(entries + [entry], indent=2) + "\n", encoding="utf-8")
    return entry


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="design.print_gate", description="Dry run, then one print per yes.")
    ap.add_argument("action", choices=["dry-run", "clear"])
    ap.add_argument("--file", type=Path, required=True)
    ap.add_argument("--approval", type=Path)
    ap.add_argument("--log", type=Path, default=Path("records/print_log.json"))
    ap.add_argument("--config", type=Path)
    a = ap.parse_args(argv)
    try:
        cfg = cfgmod.load(a.config)
        if a.action == "dry-run":
            r = dry_run(a.file, cfg)
            print(json.dumps(r, indent=2))
            return 0 if r["start_routine_ok"] else 1
        if a.approval is None:
            raise PrintGateError("clear needs --approval")
        e = clear(a.file, a.approval, a.log, cfg)
        print(f"CLEARED for one print: {e['file']} (approved by {e['approved_by']}). Send it with your printer tool now.")
        return 0
    except (PrintGateError, cfgmod.ConfigError, OSError, ValueError) as exc:
        print(f"NOT CLEARED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
