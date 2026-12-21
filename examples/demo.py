"""The whole pipeline on the sample part, offline, in a few seconds. Python 3.11+, standard library only.

    python examples/demo.py              # works in a temporary folder and cleans up after itself
    python examples/demo.py --keep out/demo   # keep the files to look at

Shows every gate passing on a good part, and refusing where it should:
  1. build the phone dock in measured stages, gate it (PASS), check the phone's path in (PASS)
  2. the same dock made too wide for the bed: the gate refuses and writes nothing
  3. a phone in a thicker case: the use-path check refuses
  4. a slicing job without the material mapping: refused; with it: OK
  5. a sliced file whose start routine loads no filament: refused
  6. print gate: dry run, no approval refused, approval cleared once, the same approval again refused
  7. records: a decision, a print-and-report task, the result
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "examples"))

import phone_dock  # noqa: E402
from design import config as cfgmod  # noqa: E402
from design import print_gate, records, slice_check  # noqa: E402

GOOD_GCODE = "; sliced for the demo\n; filament: PLA\nG28\nM104 S215\nT0\n;LAYER_CHANGE\nG1 Z0.2\n"
BAD_GCODE = "; sliced for the demo\n; T0 is only mentioned in a comment\nG28\nM104 S215\n;LAYER_CHANGE\nG1 Z0.2\n"


def say(n: int, text: str) -> None:
    print(f"\n{n}. {text}")


def expect(ok: bool, what: str) -> None:
    print(f"   {'ok' if ok else 'UNEXPECTED'}: {what}")
    if not ok:
        raise SystemExit(f"demo stopped: {what}")


def run(work: Path) -> None:
    cfg = cfgmod.load()
    log = lambda s: print("   " + s.strip())  # noqa: E731

    say(1, "Build the sample dock in stages, gate it, check the phone's path into the slot")
    good = phone_dock.run(work / "PhoneDock", cfg=cfg, log=log)
    expect(good["gate"]["PASS"] and good["path"]["PASS"], "gate PASS and use-path PASS; files written")

    say(2, "The same dock at 300 mm wide on a 256 mm bed")
    wide = phone_dock.run(work / "PhoneDock_wide", {"width": 300}, cfg=cfg, log=log)
    expect(not wide["gate"]["PASS"] and not (work / "PhoneDock_wide").exists(), "gate refused, nothing written")

    say(3, "A phone in a 13 mm case in the 11 mm phone's dock")
    thick = phone_dock.run(work / "PhoneDock_thick", phone_t=13.0, cfg=cfg, log=log)
    expect(thick["gate"]["PASS"] and not thick["path"]["PASS"], "the part is fine, but the phone hits it on the way in")

    say(4, "Slicing job without, then with, the material mapping")
    job = json.loads((work / "PhoneDock" / "PhoneDock_v1_job.json").read_text(encoding="utf-8"))
    no_map = slice_check.check_job({**job, "material_mapping": {}}, cfg)
    print(f"   without: {no_map}")
    expect(bool(no_map), "refused to slice")
    expect(slice_check.check_job(job, cfg) == [], "with the mapping: OK to slice")

    say(5, "Sliced files: one loads a filament before the first layer, one doesn't")
    gcode = work / "PhoneDock" / "PhoneDock_v1.gcode"
    gcode.write_text(GOOD_GCODE, encoding="utf-8")
    bad = work / "PhoneDock" / "PhoneDock_v1_noload.gcode"
    bad.write_text(BAD_GCODE, encoding="utf-8")
    expect(slice_check.start_routine_missing(gcode, cfg) == [], "good file passes")
    expect(slice_check.start_routine_missing(bad, cfg) != [], "no load command: refused")

    say(6, "Print gate: dry run, then one print per yes")
    dry = print_gate.dry_run(gcode, cfg)
    print(f"   dry run: {dry['file']}, {dry['bytes']} bytes, sha256 {dry['sha256'][:12]}...")
    log_file = work / "records" / "print_log.json"
    approval = work / "approval.json"
    try:
        print_gate.clear(gcode, approval, log_file, cfg)
        expect(False, "a print cleared with no approval")
    except print_gate.PrintGateError as exc:
        expect(True, f"no approval: {exc}")
    approval.write_text(json.dumps({"file": dry["file"], "sha256": dry["sha256"], "approved_by": "owner",
                                    "note": "one print, PLA, slot 1"}), encoding="utf-8")
    entry = print_gate.clear(gcode, approval, log_file, cfg)
    expect(entry["file"] == gcode.name, "cleared for one print; send it with your printer's own tool")
    try:
        print_gate.clear(gcode, approval, log_file, cfg)
        expect(False, "the same approval cleared a second print")
    except print_gate.PrintGateError as exc:
        expect(True, f"same approval again: {exc}")

    say(7, "Records")
    rec = work / "records"
    with contextlib.redirect_stdout(io.StringIO()):
        records.main(["decision", "--dir", str(rec), "--part", "PhoneDock_v1", "--choice", "upright dock, 0.5 mm a side",
                      "--why", "gate and path check PASS", "--unverified", "phone size"])
        records.main(["task", "--dir", str(rec), "--part", "PhoneDock_v1"])
        records.main(["metric", "--dir", str(rec), "--part", "PhoneDock_v1", "--name", "print_success", "--value", "1"])
    expect(all((rec / f).exists() for f in records.FILES), "decision, task and metric saved as CSV")

    print("\ndemo finished: every gate passed and refused where it should")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run the pipeline on the sample part.")
    ap.add_argument("--keep", type=Path, help="write the files here instead of a temporary folder")
    a = ap.parse_args(argv)
    if a.keep:
        a.keep.mkdir(parents=True, exist_ok=True)
        if any(a.keep.iterdir()):
            print(f"{a.keep} is not empty; choose an empty folder", file=sys.stderr)
            return 2
        run(a.keep)
        print(f"files kept in {a.keep.as_posix()}/")
    else:
        with tempfile.TemporaryDirectory() as tmp:
            run(Path(tmp))
    return 0


if __name__ == "__main__":
    sys.exit(main())
