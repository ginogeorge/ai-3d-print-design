# AI-driven 3D design, from a sentence to a printed part

[![tests](https://github.com/ginogeorge/ai-3d-print-design/actions/workflows/tests.yml/badge.svg)](https://github.com/ginogeorge/ai-3d-print-design/actions/workflows/tests.yml) ![license](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-blue) ![commercial license](https://img.shields.io/badge/commercial%20license-available-green)

A template for letting an AI agent design parts for your 3D printer without wasting filament on guesses: real dimensions with sources, drawings before CAD, a spec table with a use check, template-based CAD with every stage measured, a fail-closed gate, a check that the real object can actually get into the part, a slice that is refused without the material mapping, and a print gate of one print per yes. AI does the measuring up, drawing, modelling and checking; a person OKs the drawings and says yes to each print.

It is the public, generic version of the way I design my own hobby prints. The write-up that goes with it, with what worked and what broke: **[ginojohn.com/ai-3d-print-design](https://ginojohn.com/ai-3d-print-design)**.

> For general information only. The sample part and every object size in it are made up. See [Use at your own risk](#use-at-your-own-risk).

```mermaid
flowchart LR
    S[A sentence] --> D[1. Real dimensions<br/>sources or UNVERIFIED]
    D --> W[2. Drawings<br/>person OKs]
    W --> T[3. Spec table<br/>with use check]
    T --> C[4. CAD from a template<br/>named parameters, measured stages]
    C --> G{5. Gate + use-path check<br/>fail closed}
    G -- FAIL --> C
    G -- PASS --> X[6. Cross-check<br/>optional]
    X --> E[7. STL / 3MF / STEP + card<br/>slice with material mapping]
    E --> P{8. Print gate<br/>dry run, one print per yes}
    P --> R[9. Records<br/>decision, task, result, fit lessons]
```

**Built with:** Python (standard library only for the gates and the sample), [build123d](https://github.com/gumyr/build123d) (a free Python CAD library, optional), [Claude Code](https://code.claude.com/docs) (the agent and its skills). The same steps work when an AI drives SolidCraft, Autodesk Fusion or SolidWorks through its own connector, add-in or API; this repo isn't affiliated with any of them.

## Try it in one minute

```bash
python examples/demo.py
```

Builds the sample part, an upright desk dock for a phone, in three measured stages; gates it (PASS); moves the phone along its path into the slot (PASS). Then it shows each gate refusing: the same dock made 300 mm wide on a 256 mm bed, a phone in a thicker case that hits the back support on the way in, a slicing job with no material mapping, a sliced file that loads no filament, a print with no approval, and the same approval used twice. Python 3.11+, nothing to install.

```bash
python examples/phone_dock.py                        # the part's files in out/phone_dock/
python examples/phone_dock.py --set width=300        # too wide: the gate refuses and writes nothing
python examples/phone_dock.py --phone-thickness 13   # a thicker case: the use-path check refuses
```

## Set it up for your printer: answer nine questions

Clone or download the repo, then pick one way to start. Both ask the same questions, one at a time, and say why each one matters.

**With Claude Code installed:** the agent interviews you and walks you through the plan.

```bash
claude --plugin-dir agents/print-design
```

Then type `/print-design:setup`.

**Without AI:**

```bash
python -m design.setup
```

| # | It asks | You decide |
|---|---|---|
| 1 | Which printer, and how big is its bed? | A nickname and the bed size X x Y x Z in mm |
| 2 | How much space at the bed edge? | The margin; 2 mm is the default |
| 3 | Which nozzle? | 0.2, 0.4, 0.6 or 0.8 mm (sets the thinnest wall the gate accepts) |
| 4 | Which CAD program? | build123d, CadQuery, SolidCraft, Fusion, SolidWorks, or another |
| 5 | Which units do you measure in? | mm, or inches (the plan adds the conversion) |
| 6 | Which filaments are on hand? | PLA, PETG, ABS, ASA, TPU, PC, Nylon |
| 7 | What needs your yes? | Starting a print (always), publishing, deleting files, buying filament |
| 8 | Where do the records live? | A folder of CSV files, or a spreadsheet |
| 9 | Who runs the steps? | Claude Code, another agent, or just you |

You get a `my-prints/` folder (git ignores it) with `config.json` (the gate reads your bed size, margin and nozzle from it), your own copy of the design rules with your printer's numbers, a spec-table template, a records folder, and **`SETUP_PLAN.md`**: your steps, with the exact commands and a check after each one. Setup never connects to a printer and never asks for an address, access code or password.

## Then design a part

With Claude Code: `/print-design:design` and one sentence, such as "a wall caddy that holds a spray bottle next to the sink". It runs the [nine steps](docs/pipeline.md), stops for your OK on the drawings, and never starts a print: you write the approval for the exact file.

Without AI, the same steps by hand:

```bash
python templates/part_template.py --out my-prints/parts/MyPart --config my-prints/config.json
python -m design.gate my-prints/parts/MyPart/ExamplePart_v1.stl --name ExamplePart_v1 --min-wall 6 --config my-prints/config.json
python -m design.use_path my-prints/parts/MyPart/MyPart_v1_pathcheck_spec.json
python -m design.slice_check job my-prints/parts/MyPart/MyPart_v1_job.json --config my-prints/config.json
python -m design.print_gate dry-run --file my-prints/parts/MyPart/MyPart_v1.gcode
```

## What's in the repo

| Path | What it shows |
|---|---|
| [`design/setup.py`](design/setup.py) | The guided setup: nine questions in, a starter folder and a personal plan out; non-interactive with `--answers` |
| [`design/gate.py`](design/gate.py) | The fail-closed gate on an STL: one solid, watertight, fits the bed with your margin, sits on the bed, wall declared and at least two nozzle widths, volume > 0. Also `check_stage`, which measures each build stage against the numbers worked out by hand |
| [`design/use_path.py`](design/use_path.py) | Moves the real object's envelope boxes along its path past the part and the obstacles; exit 1 on a hit. Explained in [docs/use-path-check.md](docs/use-path-check.md) with a spray bottle and a wall caddy |
| [`design/slice_check.py`](design/slice_check.py) | Refuses a slicing job without the material mapping, and a sliced file whose start routine loads no filament |
| [`design/print_gate.py`](design/print_gate.py) | Read-only dry run with the file's sha256, then one print per approval that names that file; never talks to a printer |
| [`design/records.py`](design/records.py), [`design/card.py`](design/card.py) | Decision, task, metric and lesson rows as CSV; the print settings card |
| [`design/mesh.py`](design/mesh.py) | STL and 3MF read and write, volume, watertightness, bodies, and a profile extrusion, in plain Python |
| [`templates/`](templates/) | A standard-library part template and a [build123d](templates/build123d_part_template.py) one that also exports STEP |
| [`examples/`](examples/) | The sample phone dock and the end-to-end demo |
| [`agents/print-design/`](agents/print-design/) | A Claude Code plugin with two skills: `setup` and `design` (the nine steps) |
| [`docs/`](docs/) | [The nine steps](docs/pipeline.md), [the design rules](docs/design-rules.md) (overhangs, bridges, walls, holes, fit clearances, settings card, orientation, output contract), [the use-path check](docs/use-path-check.md) |
| [`tools/privacy_scan.py`](tools/privacy_scan.py) | Fails CI on IPs, e-mail addresses, tokens and card-like numbers; optional private denylist |

## Run the tests

```bash
python -m unittest discover -s tests -p "test_*.py"   # gate, use-path check, setup, slicing refusal, print gate, records, examples
python tools/privacy_scan.py .
```

The build123d template's test runs when build123d is installed (`pip install build123d`) and is skipped otherwise; CI runs it in its own job.

## Design principles

1. **Facts before shapes.** Every size of a real object has a source, or it is UNVERIFIED and someone measures it.
2. **Drawings before CAD.** The person OKs a picture of the part in use, not an idea in words.
3. **Measure as you build.** Every stage is checked against numbers worked out by hand; a cut that changed nothing has missed.
4. **Gates fail closed.** A missing input is a FAIL. A FAIL means fix the model, never export around it.
5. **Check the whole use, not just the fit.** The object has to get into the part, handles and all.
6. **One print per yes, for one named file.** A changed file or a used approval asks again.
7. **A print teaches.** Each result and fit lesson goes into the records, and the next part starts from them.

## Status

A reference template, not a product. The gates, the sample part and the demo run anywhere with plain Python and are tested on Linux, Windows and macOS. The build123d template is tested in CI where build123d installs. Driving a commercial CAD program and sending files to a printer are the parts you wire yourself, behind the same gates.

## Use at your own risk

- This is sample code for learning and as a starting point. It comes with no warranty of any kind; see [LICENSE](LICENSE).
- A gate PASS means the mesh is printable and the modelled object clears it. It doesn't mean the part is strong enough or safe for its use. Don't print parts that hold people, heavy loads, food or anything hot without proper engineering.
- Printers are hot and move. Stay near a running print, and follow your printer maker's instructions.
- These are my own views, not those of any employer or client. I'm not affiliated with Anthropic (Claude), SolidCraft, Autodesk (Fusion), Dassault Systèmes (SolidWorks), the build123d project or any printer maker.

## About

Built by **Gino John**: program and operations leader who designs AI automation for real businesses. 3D printing is a hobby. [ginojohn.com](https://ginojohn.com) · [Get in touch](https://ginojohn.com/contact)

## License

Dual licensed:

- **Free** for personal use, study, research, hobby projects and noncommercial organizations, under the [PolyForm Noncommercial License 1.0.0](LICENSE).
- **Commercial use** (inside a business, as a paid or hosted service, in client work, or resold) needs a commercial license from me. See [COMMERCIAL-LICENSE.md](COMMERCIAL-LICENSE.md) or [get in touch](https://ginojohn.com/contact).
