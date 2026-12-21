"""Guided setup: answer one question at a time, get a starter folder and your own plan.

    python -m design.setup                              # asks you, writes my-prints/
    python -m design.setup --answers answers.json       # no questions: use a saved answers file
    python -m design.setup --questions                  # list the questions and stop

It writes only to the output folder (git ignores my-prints/): config.json (your printer, bed,
margin, nozzle, materials and what needs your yes), design-rules.md (the rules with your
printer's numbers), spec-table.md (the table to fill in before CAD), records/ (decisions, tasks,
metrics, lessons), parts/, setup_answers.json and SETUP_PLAN.md, your checklist with the exact
commands. It never connects to a printer and never asks for an access code, address or password.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from design import config as cfgmod
from design import records

DEFAULT_OUT = "my-prints"
ROOT = Path(__file__).resolve().parents[1]
LOOKS_LIKE_ADDRESS = re.compile(r"\d+\.\d+\.\d+\.\d+|@|://|\b[0-9A-Fa-f]{8,}\b")


class AnswerError(ValueError):
    """The answer can't be used. The message says what to type instead."""


CAD = {
    "build123d": "build123d, a free Python CAD library (the template in this repo runs it)",
    "cadquery": "CadQuery, a free Python CAD library",
    "solidcraft": "SolidCraft, driven by the AI through its connector",
    "fusion": "Autodesk Fusion, driven by the AI through an add-in or connector",
    "solidworks": "SolidWorks, driven by the AI through its API",
    "other": "another CAD program that exports STL (and ideally STEP)",
}

QUESTIONS = [
    {"key": "printer", "ask": "Which printer will you print on, and how big is its bed?",
     "why": "The gate refuses any part that doesn't fit, so it needs the real bed size in millimetres.",
     "format": "Name: X x Y x Z, in mm. Example: Workshop printer: 256 x 256 x 256",
     "choices": None, "default": None},
    {"key": "margin", "ask": "How much space should a part leave at each edge of the bed?",
     "why": "A part right at the edge can hit the clips or the purge area. 2 mm is a safe start.",
     "format": "a number of millimetres, 0 to 20", "choices": None, "default": "2"},
    {"key": "nozzle", "ask": "Which nozzle is on the printer?",
     "why": "The thinnest wall that prints well is two nozzle widths; the gate checks it.",
     "choices": {"0.4": "0.4 mm, the usual one", "0.2": "0.2 mm, fine detail",
                 "0.6": "0.6 mm, strong and fast", "0.8": "0.8 mm, big and fast"},
     "default": "0.4"},
    {"key": "cad", "ask": "Which CAD program will build the parts?",
     "why": "The steps are the same in every program; the plan names the files and commands for yours.",
     "choices": CAD, "default": "build123d"},
    {"key": "units", "ask": "Which units do you measure in?",
     "why": "Slicers read STL files as millimetres, so the models stay in mm. Inches get converted at the start.",
     "choices": {"mm": "millimetres", "inch": "inches (the plan adds the conversion step)"}, "default": "mm"},
    {"key": "materials", "ask": "Which filaments do you have on hand?",
     "why": "A slice is refused unless every object maps to a material you actually have.",
     "format": "names separated by commas, from: " + ", ".join(cfgmod.KNOWN_MATERIALS) + ". Example: PLA, PETG",
     "choices": None, "default": "PLA"},
    {"key": "approvals", "ask": "What needs your yes before it happens?",
     "why": "The AI does the design work; these actions wait for you. Starting a print always does.",
     "format": "all, or several of: " + ", ".join(cfgmod.APPROVAL_ITEMS) + ". Example: start-print, delete-files",
     "choices": None, "default": "all"},
    {"key": "records", "ask": "Where should the records live?",
     "why": "Each part gets a decision, a print-and-report task, a result and its fit lessons, so the next part starts smarter.",
     "choices": {"folder": "CSV files in a folder (records/)",
                 "spreadsheet": "a spreadsheet (the plan gives you the columns; the CSV files import as they are)"},
     "default": "folder"},
    {"key": "agent", "ask": "Who will run the steps?",
     "why": "The scripts work without AI. With an agent, it measures, drafts, builds and checks, and you approve.",
     "choices": {"claude-code": "Claude Code with the print-design plugin in this repo",
                 "other-agent": "another AI coding agent (you copy the skill's steps into it)",
                 "scripts": "just me, running the scripts"},
     "default": "claude-code"},
]


# ---------------------------------------------------------------- checking answers

def parse_printer(text: str) -> dict:
    name, sep, size = text.rpartition(":")
    name = name.strip()
    if not sep or not name:
        raise AnswerError("write it as Name: X x Y x Z, for example Workshop printer: 256 x 256 x 256")
    if LOOKS_LIKE_ADDRESS.search(name):
        raise AnswerError("that looks like an address or a code; give the printer a plain nickname instead")
    nums = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[xX*]\s*(\d+(?:\.\d+)?)\s*[xX*]\s*(\d+(?:\.\d+)?)\s*(mm)?\s*", size)
    if not nums:
        raise AnswerError("give the bed as three numbers in mm, like 256 x 256 x 256")
    bed = [float(v) for v in nums.groups()[:3]]
    if not all(50 <= v <= 2000 for v in bed):
        raise AnswerError("each bed size should be between 50 and 2000 mm; check the printer's spec sheet")
    return {"name": name, "bed_mm": bed}


def parse_margin(text: str) -> float:
    try:
        v = float(text)
    except ValueError:
        raise AnswerError("give a number of millimetres, like 2")
    if not 0 <= v <= 20:
        raise AnswerError("pick a margin from 0 to 20 mm")
    return v


def parse_materials(text: str) -> list[str]:
    items = [m.strip().upper() for m in re.split(r"[,\n]", text) if m.strip()]
    unknown = [m for m in items if m not in cfgmod.KNOWN_MATERIALS]
    if unknown or not items:
        raise AnswerError(f"choose from {', '.join(cfgmod.KNOWN_MATERIALS)} (not {', '.join(unknown) or 'nothing'})")
    return list(dict.fromkeys(items))


def parse_approvals(text: str) -> list[str]:
    if text.strip().lower() == "all":
        return list(cfgmod.APPROVAL_ITEMS)
    items = [m.strip().lower() for m in re.split(r"[,\n]", text) if m.strip()]
    unknown = [m for m in items if m not in cfgmod.APPROVAL_ITEMS]
    if unknown:
        raise AnswerError(f"choose from {', '.join(cfgmod.APPROVAL_ITEMS)}, or all")
    if "start-print" not in items:
        raise AnswerError("starting a print always needs your yes in this guide; keep start-print in the list")
    return [a for a in cfgmod.APPROVAL_ITEMS if a in items]


def check(key: str, value, so_far: dict):
    """Return the parsed answer, or raise AnswerError."""
    q = next(q for q in QUESTIONS if q["key"] == key)
    if not isinstance(value, str):
        raise AnswerError("the answer must be text")
    value = value.strip() or (q["default"] or "")
    if q["choices"]:
        names = list(q["choices"])
        if value.isdigit() and 1 <= int(value) <= len(names) and value not in names:
            return names[int(value) - 1]
        if value.lower() in names:
            return value.lower()
        raise AnswerError(f"choose one of: {', '.join(names)}")
    if not value:
        raise AnswerError("this one needs an answer")
    if key == "printer":
        return parse_printer(value)
    if key == "margin":
        margin = parse_margin(value)
        if "printer" in so_far and any(2 * margin >= v for v in so_far["printer"]["bed_mm"]):
            raise AnswerError("that margin leaves no room on the bed")
        return margin
    if key == "materials":
        return parse_materials(value)
    return parse_approvals(value)


def check_all(raw: dict) -> dict:
    unknown = set(raw) - {q["key"] for q in QUESTIONS}
    if unknown:
        raise AnswerError(f"unknown answers: {', '.join(sorted(unknown))}")
    parsed: dict = {}
    for q in QUESTIONS:
        try:
            parsed[q["key"]] = check(q["key"], raw.get(q["key"], ""), parsed)
        except AnswerError as exc:
            raise AnswerError(f"{q['key']}: {exc}") from exc
    return parsed


# ---------------------------------------------------------------- the files

def make_config(p: dict) -> dict:
    cfg = {
        "printer": {"name": p["printer"]["name"], "bed_mm": p["printer"]["bed_mm"], "margin_mm": p["margin"],
                    "nozzle_mm": float(p["nozzle"])},
        "units": p["units"], "cad": p["cad"], "materials": p["materials"], "approvals": p["approvals"],
        "records": {"kind": p["records"], "path": "records"}, "agent": p["agent"],
        "slicer": dict(cfgmod.DEFAULTS["slicer"]),
    }
    return cfgmod.validate(cfg)


def _n(v: float) -> str:
    return f"{v:g}"


def design_rules(cfg: dict) -> str:
    text = (ROOT / "docs" / "design-rules.md").read_text(encoding="utf-8")
    pr = cfg["printer"]
    lim = cfgmod.build_limits(cfg)
    block = "\n".join([
        "## Your printer", "", "| Setting | Value |", "|---|---|",
        f"| Printer | {pr['name']} |",
        f"| Bed (X x Y x Z) | {' x '.join(_n(v) for v in pr['bed_mm'])} mm |",
        f"| Margin at the bed edge | {_n(pr['margin_mm'])} mm each side |",
        f"| Largest part the gate accepts | {' x '.join(_n(v) for v in lim)} mm |",
        f"| Nozzle | {_n(pr['nozzle_mm'])} mm |",
        f"| Thinnest wall the gate accepts | {_n(cfgmod.min_wall(cfg))} mm (two nozzle widths) |",
        f"| Materials on hand | {', '.join(cfg['materials'])} |",
        f"| Needs your yes | {', '.join(cfg['approvals'])} |",
        "", "Written by `python -m design.setup`. The gate reads these numbers from `config.json`, not from this table."])
    a, b = text.index("<!-- printer:start -->"), text.index("<!-- printer:end -->") + len("<!-- printer:end -->")
    return text[:a] + block + text[b:]


SPEC_TABLE = """# Spec table: <Part name> v1

Fill this in, and get it OK'd with the drawings, before any CAD. Sizes in mm{units_note}.

| Item | Value | Source or reason |
|---|---|---|
| What it does | | the sentence you started from |
| Object it holds or touches | | |
| Object sizes the path touches | | measured / published / **UNVERIFIED** |
| Part outside size (X x Y x Z) | | must fit {limit} mm |
| Material | {materials} | on hand |
| Thinnest wall | | at least {wall} mm |
| Fit and clearance per side | | design rules, section 5 |
| Print orientation | | largest flat face down, load path in XY |
| Supports | none / where | no ledge in mid-air |
| Use check | the path in words, and the clearance to the wall or nearest obstacle along it | |
| Path check needed? | yes if it holds or guides something | |
| Drawings OK'd | date and who | 3D view in use + dimensioned section |

## UNVERIFIED (to measure)

-
"""


def plan_steps(p: dict, cfg: dict, out: str) -> list[tuple[str, str, str]]:
    """(title, what to do, the check) for each step that fits the answers."""
    cfgp = f"{out}/config.json"
    lim = " x ".join(_n(v) for v in cfgmod.build_limits(cfg))
    steps = [("Run the sample part",
              "```\npython examples/demo.py\n```\n\nIt builds the sample phone dock, gates it, checks the phone's path into "
              "the slot, then shows each gate refusing: a dock too wide for the bed, a phone in a thicker case, a slice "
              "with no material mapping, and a print with no yes.",
              "the demo ends with `demo finished: every gate passed and refused where it should`.")]
    steps.append(("Check the gate uses your printer",
                  f"```\npython examples/phone_dock.py --config {cfgp} --out {out}/parts/PhoneDock\n```",
                  f"the gate's build limit shows {lim} mm, and a dock wider than that is refused "
                  f"(`--set width=...` with a bigger number)."))
    if p["units"] == "inch":
        steps.append(("Convert measurements to millimetres",
                      "Measure in inches if you like, but write the spec table and the parameters in mm "
                      "(inches x 25.4). Slicers read STL files as millimetres, so a part modelled in inches prints "
                      "25.4 times too small.",
                      "the sample's sizes look right in your slicer: an 80 mm wide dock is about 3.15 inches."))
    steps.append(("Start your first part with the facts",
                  f"Pick something small that holds an object. Write the sentence, then measure the object (every size its "
                  f"path touches, with a source) into a copy of `{out}/spec-table.md` in `{out}/parts/<Part>/`. "
                  "Mark anything you couldn't measure UNVERIFIED.",
                  "no size in the table is a guess."))
    steps.append(("Drawings first",
                  "Have the AI draw the part in use and a dimensioned cross section of the fit, before any CAD. "
                  "Look at them and OK them, or ask for changes.",
                  "you have said OK to the drawings themselves, not to an idea in words."))
    if p["cad"] == "build123d":
        cad = ("```\npip install build123d\npython templates/build123d_part_template.py --config " + cfgp +
               f" --out {out}/parts/PhoneDock_b123d\n```\n\nThen copy the template for your part and change the "
               "parameters and stages. If build123d won't install, `templates/part_template.py` needs nothing but Python.")
    elif p["cad"] == "cadquery":
        cad = ("`pip install cadquery`, then copy `templates/build123d_part_template.py` and swap the build123d calls for "
               "CadQuery's (`cq.Workplane().box(...)`, `.cut(...)`, `cq.exporters.export(...)`). Keep the parameters at the "
               "top, the measured stages and the gate at the end.")
    elif p["cad"] in ("solidcraft", "fusion", "solidworks"):
        name = {"solidcraft": "SolidCraft", "fusion": "Autodesk Fusion", "solidworks": "SolidWorks"}[p["cad"]]
        cad = (f"Connect {name} to your AI tool (its connector, add-in or API). Ask the AI to keep every size as a named "
               f"parameter, measure the volume and size after each feature against numbers worked out by hand, and export "
               f"STL and STEP to `{out}/parts/<Part>/`. Then run the gate on the STL (next step). This guide isn't "
               f"affiliated with {name}.")
    else:
        cad = ("Use your CAD program with the same habits: named parameters, a measured stage after each feature, and an "
               f"STL export to `{out}/parts/<Part>/`. `templates/part_template.py` shows the pattern in plain Python.")
    steps.append(("Model it from a template", cad,
                  "every size in the model is a named parameter, and each stage measured what you expected."))
    steps.append(("Run the gate",
                  f"```\npython -m design.gate {out}/parts/<Part>/<Part>_v1.stl --name <Part>_v1 --min-wall <thinnest wall> "
                  f"--config {cfgp} --out {out}/parts/<Part>/<Part>_v1_validation.json\n```",
                  "it says PASS. On FAIL, fix the model; never export or print around it."))
    steps.append(("Run the use-path check",
                  "For a part that holds or guides an object, write a path-check spec (see `docs/use-path-check.md` and the "
                  "sample's `PhoneDock_v1_pathcheck_spec.json`):\n\n```\npython -m design.use_path "
                  f"{out}/parts/<Part>/<Part>_v1_pathcheck_spec.json\n```",
                  "it says PASS, and every object size in the spec is measured or marked ASSUMED."))
    steps.append(("Cross-check it (optional)",
                  "Open the STL in Blender, run its 3D-Print Toolbox check and render a view or two; or open it in your "
                  "slicer and look at it from below. A second tool catches what the first one shares a blind spot with.",
                  "the second tool agrees: one closed solid, the same size, nothing hanging in mid-air."))
    mats = ", ".join(cfg["materials"])
    steps.append(("Export, settings card, slice",
                  "Keep the STL, 3MF and STEP with the settings card (`design/card.py`; the sample writes one). Write the "
                  f"job file with the material mapping ({mats} on hand), check it, slice, then check the sliced file:\n\n"
                  f"```\npython -m design.slice_check job {out}/parts/<Part>/<Part>_v1_job.json --config {cfgp}\n"
                  f"python -m design.slice_check sliced {out}/parts/<Part>/<Part>_v1.gcode --config {cfgp}\n```\n\n"
                  "If your firmware loads filament with a command other than `T0`, `T1` ..., set `slicer.load_command` in "
                  "config.json.",
                  "both say OK. A slice without the mapping is refused."))
    yes = "your yes" if "start-print" in cfg["approvals"] else "a yes"
    steps.append(("Print gate: dry run, then one print per yes",
                  f"```\npython -m design.print_gate dry-run --file {out}/parts/<Part>/<Part>_v1.gcode --config {cfgp}\n```\n\n"
                  f"Read what it prints. If you agree, write `approval.json` yourself with the file name and sha256 from the "
                  f"dry run and `approved_by`, then:\n\n```\npython -m design.print_gate clear --file "
                  f"{out}/parts/<Part>/<Part>_v1.gcode --approval approval.json --log {out}/records/print_log.json\n```\n\n"
                  "Send the file with your printer's own app or connector. This repo never talks to the printer.",
                  f"running `clear` a second time with the same approval is refused: {yes} covers one print."))
    if p["records"] == "folder":
        rec = (f"```\npython -m design.records decision --dir {out}/records --part <Part>_v1 --choice \"...\" --why \"...\"\n"
               f"python -m design.records task --dir {out}/records --part <Part>_v1\n```\n\nAfter the print: "
               f"`python -m design.records metric --dir {out}/records --part <Part>_v1 --name print_success --value 1` "
               f"and a `lesson` for anything about the fit.")
    else:
        rec = ("Make four sheets with the columns in `" + out + "/records/*.csv` (decisions, tasks, metrics, lessons), or "
               "import those CSV files. After each part add a decision row, a print-and-report task, the result, and "
               "any fit lesson.")
    steps.append(("Record it", rec, "the next part starts from last part's fit lessons."))
    if p["agent"] == "claude-code":
        steps.append(("Hand the steps to Claude Code",
                      "```\nclaude --plugin-dir agents/print-design\n```\n\nThen type `/print-design:design` and describe "
                      "the part in one sentence. It follows the nine steps and stops for your OK on the drawings and your "
                      "yes before any print.",
                      "ask it to start a print with no approval file: it must refuse."))
    elif p["agent"] == "other-agent":
        steps.append(("Hand the steps to your agent",
                      "Copy `agents/print-design/skills/design/SKILL.md` into your agent's instructions. Keep the gates as "
                      "commands it must run, not as advice.",
                      "ask it to print with no approval file: something other than its good behaviour must stop it."))
    return steps


def plan(p: dict, cfg: dict, out: str) -> str:
    pr = cfg["printer"]
    chosen = [("Printer", f"{pr['name']}, {' x '.join(_n(v) for v in pr['bed_mm'])} mm, margin {_n(pr['margin_mm'])} mm"),
              ("Nozzle", f"{_n(pr['nozzle_mm'])} mm"), ("CAD", p["cad"]), ("Units", p["units"]),
              ("Materials", ", ".join(cfg["materials"])), ("Needs your yes", ", ".join(cfg["approvals"])),
              ("Records", p["records"]), ("Run by", p["agent"])]
    text = ["# Your setup plan", "",
            "Made by `python -m design.setup` from your answers. Run every command from the repo folder. Work down the "
            "list and stop when a check fails.", "", "| Choice | Yours |", "|---|---|"]
    text += [f"| {k} | {v} |" for k, v in chosen]
    for n, (title, body, ok) in enumerate(plan_steps(p, cfg, out), 1):
        text += ["", f"## {n}. {title}", "", body, "", f"- [ ] **Check:** {ok}"]
    text += ["", "Type `py` instead of `python` if Windows doesn't find it. `docs/pipeline.md` explains the nine steps.", ""]
    return "\n".join(text)


def refuse_if_used(out: Path) -> None:
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise AnswerError(f"{out} already exists and isn't empty. Nothing was changed. Choose another folder with --out")


def write_all(p: dict, raw: dict, out: Path) -> list[str]:
    refuse_if_used(out)
    cfg = make_config(p)
    out.mkdir(parents=True, exist_ok=True)
    posix = out.as_posix()

    def put(name: str, text: str) -> None:
        f = out / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")

    put("setup_answers.json", json.dumps(raw, indent=2) + "\n")
    put("config.json", json.dumps(cfg, indent=2) + "\n")
    put("design-rules.md", design_rules(cfg))
    put("spec-table.md", SPEC_TABLE.format(
        units_note=" (you measure in inches: multiply by 25.4)" if p["units"] == "inch" else "",
        limit=" x ".join(_n(v) for v in cfgmod.build_limits(cfg)), materials=" / ".join(cfg["materials"]),
        wall=_n(cfgmod.min_wall(cfg))))
    records.init(out / "records")
    put("records/README.md", "# Records\n\nOne row per part in each file: `decisions.csv` (what was delivered and why, "
        "with the UNVERIFIED list), `tasks.csv` (print and report), `metrics.csv` (print_success, print_time_min, "
        "filament_g, fit_clearance_mm), `lessons.csv` (what the fit taught you). `print_log.json` is written by "
        "`design.print_gate` and lists every approval already used.\n"
        + ("\nYou chose a spreadsheet: import these CSV files, or copy their header rows.\n"
           if p["records"] == "spreadsheet" else ""))
    put("parts/README.md", "# Parts\n\nOne folder per part: `<Part>/` with the spec table, drawings, the build script, "
        "STL, 3MF, STEP, the gate report, the path-check spec and report, the settings card and the job file.\n")
    put("SETUP_PLAN.md", plan(p, cfg, posix))
    return sorted(str(f.relative_to(out).as_posix()) for f in out.rglob("*") if f.is_file())


# ---------------------------------------------------------------- asking

def show(n: int, q: dict) -> str:
    text = [f"\n{n}/{len(QUESTIONS)}  {q['ask']}", f"     {q['why']}"]
    if q["choices"]:
        text += [f"     {i}. {name}: {what}" for i, (name, what) in enumerate(q["choices"].items(), 1)]
    else:
        text.append(f"     Format: {q['format']}")
    return "\n".join(text)


def interview(read=input, say=print) -> tuple[dict, dict]:
    """Ask every question, again if the answer can't be used. Returns (answers as typed, parsed)."""
    raw: dict = {}
    parsed: dict = {}
    for n, q in enumerate(QUESTIONS, 1):
        say(show(n, q))
        default = f" [{q['default']}]" if q["default"] else ""
        while True:
            answer = read(f"     Your answer{default}: ")
            try:
                parsed[q["key"]] = check(q["key"], answer, parsed)
            except AnswerError as exc:
                say(f"     Not yet: {exc}.")
                continue
            raw[q["key"]] = parsed[q["key"]] if q["choices"] else (answer.strip() or q["default"])
            break
    return raw, parsed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="design.setup", description="Guided setup, one question at a time.")
    ap.add_argument("--out", type=Path, default=Path(DEFAULT_OUT))
    ap.add_argument("--answers", type=Path, help="a JSON file with the answers; asks nothing")
    ap.add_argument("--questions", action="store_true", help="print the questions and stop")
    a = ap.parse_args(argv)
    if a.questions:
        for n, q in enumerate(QUESTIONS, 1):
            print(show(n, q))
            print(f"     Key: {q['key']}" + (f"   Default: {q['default']}" if q["default"] else ""))
        return 0
    try:
        refuse_if_used(a.out)
        if a.answers:
            raw = json.loads(a.answers.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise AnswerError("the answers file must be a JSON object")
            parsed = check_all(raw)
        else:
            print(f"{len(QUESTIONS)} questions. Press Enter to take the answer in brackets. "
                  "Never type a password, access code or printer address here.")
            raw, parsed = interview()
        files = write_all(parsed, raw, a.out)
    except (OSError, ValueError) as exc:
        print(f"NOT SET UP: {exc}", file=sys.stderr)
        return 2
    except (EOFError, KeyboardInterrupt):
        print("\nStopped. Nothing was written.", file=sys.stderr)
        return 1
    print(f"\nWrote {a.out.as_posix()}/: {', '.join(files)}\nOpen {a.out.as_posix()}/SETUP_PLAN.md and start at step 1.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
