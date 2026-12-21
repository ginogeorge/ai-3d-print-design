"""Records for step 9: a decision per delivered part, a print-and-report task, metrics, fit lessons.

Plain CSV files in your records folder, so a spreadsheet opens them as they are.

    python -m design.records init     --dir my-prints/records
    python -m design.records decision --dir my-prints/records --part PhoneDock_v1 --choice "..." --why "..."
    python -m design.records task     --dir my-prints/records --part PhoneDock_v1 --title "Print and report PhoneDock_v1"
    python -m design.records metric   --dir my-prints/records --part PhoneDock_v1 --name print_success --value 1
    python -m design.records lesson   --dir my-prints/records --part PhoneDock_v1 --text "0.25 mm a side was tight in PETG"
"""
from __future__ import annotations

import argparse
import csv
import sys
from datetime import date
from pathlib import Path

FILES = {
    "decisions.csv": ["id", "date", "part", "choice", "why", "unverified", "status", "outcome", "supersedes"],
    "tasks.csv": ["id", "date", "part", "title", "owner", "status"],
    "metrics.csv": ["date", "part", "name", "value", "unit", "source"],
    "lessons.csv": ["date", "part", "lesson"],
}
METRICS = {"print_success": "bool", "print_time_min": "min", "filament_g": "g", "fit_clearance_mm": "mm"}


class RecordError(ValueError):
    pass


def init(folder: Path) -> list[str]:
    folder.mkdir(parents=True, exist_ok=True)
    made = []
    for name, cols in FILES.items():
        f = folder / name
        if not f.exists():
            with open(f, "w", newline="", encoding="utf-8") as fh:
                csv.writer(fh).writerow(cols)
            made.append(name)
    return made


def _rows(f: Path) -> list[dict]:
    with open(f, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _append(folder: Path, name: str, row: dict) -> dict:
    init(folder)
    f = folder / name
    if "id" in FILES[name]:
        row = {"id": str(len(_rows(f)) + 1), **row}
    missing = [c for c in FILES[name] if c not in row]
    for c in missing:
        row[c] = ""
    with open(f, "a", newline="", encoding="utf-8") as fh:
        csv.DictWriter(fh, FILES[name]).writerow({c: row[c] for c in FILES[name]})
    return row


def check_metric(row: dict) -> dict:
    for k in ("date", "part", "name", "value", "unit"):
        if row.get(k) in (None, ""):
            raise RecordError(f"metric: {k} is missing")
    if row["name"] not in METRICS:
        raise RecordError(f"metric: unknown name {row['name']!r}; use one of {', '.join(METRICS)}")
    if row["unit"] != METRICS[row["name"]]:
        raise RecordError(f"metric: {row['name']} is measured in {METRICS[row['name']]!r}")
    try:
        value = float(row["value"])
    except (TypeError, ValueError):
        raise RecordError("metric: value must be a number")
    if METRICS[row["name"]] == "bool" and value not in (0, 1):
        raise RecordError(f"metric: {row['name']} must be 0 or 1")
    return row


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="design.records", description="Add a row to your print records.")
    ap.add_argument("kind", choices=["init", "decision", "task", "metric", "lesson"])
    ap.add_argument("--dir", type=Path, default=Path("records"))
    ap.add_argument("--part", default="")
    ap.add_argument("--choice", default="")
    ap.add_argument("--why", default="")
    ap.add_argument("--unverified", default="")
    ap.add_argument("--supersedes", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--owner", default="owner")
    ap.add_argument("--name", default="")
    ap.add_argument("--value", default="")
    ap.add_argument("--source", default="owner's report")
    ap.add_argument("--text", default="")
    a = ap.parse_args(argv)
    today = date.today().isoformat()
    try:
        if a.kind == "init":
            print(f"records in {a.dir}: made {', '.join(init(a.dir)) or 'nothing (already there)'}")
            return 0
        if not a.part:
            raise RecordError("--part is required (name and version, e.g. PhoneDock_v1)")
        if a.kind == "decision":
            if not (a.choice and a.why):
                raise RecordError("a decision needs --choice and --why")
            row = _append(a.dir, "decisions.csv", {"date": today, "part": a.part, "choice": a.choice, "why": a.why,
                                                   "unverified": a.unverified, "status": "delivered",
                                                   "supersedes": a.supersedes})
        elif a.kind == "task":
            row = _append(a.dir, "tasks.csv", {"date": today, "part": a.part,
                                               "title": a.title or f"Print and report {a.part}",
                                               "owner": a.owner, "status": "open"})
        elif a.kind == "metric":
            row = _append(a.dir, "metrics.csv", check_metric({"date": today, "part": a.part, "name": a.name,
                                                              "value": a.value, "unit": METRICS.get(a.name, ""),
                                                              "source": a.source}))
        else:
            if not a.text:
                raise RecordError("a lesson needs --text")
            row = _append(a.dir, "lessons.csv", {"date": today, "part": a.part, "lesson": a.text})
    except RecordError as exc:
        print(f"NOT SAVED: {exc}", file=sys.stderr)
        return 2
    print(f"saved {a.kind}: {row}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
