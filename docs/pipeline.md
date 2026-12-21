# The nine steps, from a sentence to a printed part

The AI does the measuring up, drawing, modelling and checking. A person OKs the drawings and says yes to each print. Every step ends with something you can check, and the checks that a script can do fail closed: a missing input is a FAIL, not a pass.

| # | Step | What comes out | What stops a bad part |
|---|---|---|---|
| 1 | Real dimensions, with sources | The object's sizes, each with where it came from | Anything not measured or published is **UNVERIFIED** and goes to the person to measure |
| 2 | Drawings first | A 3D view of the part in use and a dimensioned section of the fit | No CAD until the person OKs the drawings themselves |
| 3 | Spec table | Sizes, material, clearances, orientation, supports, the use check | The **Use check** row: the object's whole path in and out, and what it passes |
| 4 | Template-based CAD | A build script: named parameters, each stage measured | `gate.check_stage`: a stage whose volume or size isn't what the numbers say stops the build |
| 5 | Fail-closed gate, then the use-path check | `<Part>_validation.json`, `<Part>_pathcheck.json` | `design.gate` (one solid, watertight, fits the bed with margin, sits on the bed, wall declared, volume > 0); `design.use_path` (the object's envelope moved along its path hits nothing) |
| 6 | Independent cross-check (optional) | Renders and a second mesh check, for example in Blender | A second tool that disagrees with the first |
| 7 | Export, settings card, slice | STL, 3MF, STEP, the card, the job file, the sliced file | `design.slice_check`: no slice without the material mapping; no sliced file whose start routine loads no filament |
| 8 | Print gate | A dry-run report with the file's sha256; an entry in the print log | `design.print_gate`: one print per yes that names the exact file; a changed file or a used yes is refused |
| 9 | Records | A decision, a print-and-report task, the result, fit lessons | The next part starts from the last part's lessons |

## 1. Real dimensions, with sources

Start from the sentence ("a dock that holds my phone upright on the desk") and list everything the part touches. For each size: measured by the person, or published (manufacturer drawing, spec sheet), with the source. A size that is neither is **UNVERIFIED**: ask the person to measure it, in one message, with a request for a photo. Never model around a guess. Ask too how often the object comes out: that sets the fit.

## 2. Drawings first

Before any CAD, the AI draws the part in use (a 3D view) and, for any fit or mechanism, a dimensioned cross section that shows how it works. The person looks at the drawings and OKs them, or asks for changes. A yes to the idea in words isn't that OK: drawings catch the misunderstanding while it costs nothing.

## 3. Spec table

`my-prints/spec-table.md` (from setup) has the rows: what it does, the object and its sizes, outside size against your bed limit, material, thinnest wall, fit and clearance per side ([design rules](design-rules.md), section 5), print orientation, supports, the **Use check** (the path in words and the clearance to the nearest obstacle along it), whether a path check is needed, and when the drawings were OK'd. First-of-kind and load-bearing parts get the person's OK on the table too.

## 4. Template-based CAD

Copy a template:

- `templates/part_template.py`: standard library only, for shapes that are one side profile pushed out to a width.
- `templates/build123d_part_template.py`: [build123d](https://github.com/gumyr/build123d), a free Python CAD library; exports STEP too.
- Any other CAD program the AI can drive (SolidCraft, Autodesk Fusion or SolidWorks through their own connector, add-in or API; CadQuery; FreeCAD): the same habits. This guide isn't affiliated with any of them.

The habits: every size is a named parameter at the top, with its reason. A size that must follow a parameter is written from the parameter names, never as a raw number. Work out the expected volume and size of each stage by hand, then measure each stage as it is built: a cut that leaves the volume unchanged has missed, a join that adds a body didn't touch. Model the part in its print orientation, or keep a print-oriented copy.

## 5. Fail-closed gate and use-path check

```
python -m design.gate parts/Dock/Dock_v1.stl --name Dock_v1 --min-wall 8 --config my-prints/config.json --out parts/Dock/Dock_v1_validation.json
python -m design.use_path parts/Dock/Dock_v1_pathcheck_spec.json
```

The gate reads the bed size and margin from your config (default 256 mm bed, 2 mm margin, so 252 mm per side). Exit 1 means fix the model; never export or print around it. Any part that holds or guides a real object also needs the use-path check: see [use-path-check.md](use-path-check.md).

## 6. Independent cross-check (optional)

Open the STL in a second tool and look again: Blender's 3D-Print Toolbox (checks for non-manifold edges, thin walls and overhangs, and gives a volume to compare with the gate's), a render or two of the part in use, or the slicer's preview from below. Two tools rarely share a blind spot.

## 7. Export, settings card, slice

Deliver STL, 3MF and STEP (from the CAD program) with the settings card (`design/card.py`). Write the job file with the material mapping, check it, slice it in your slicer, check the sliced file:

```
python -m design.slice_check job    parts/Dock/Dock_v1_job.json --config my-prints/config.json
python -m design.slice_check sliced parts/Dock/Dock_v1.gcode    --config my-prints/config.json
```

The first refuses a job where any object lacks a material you have on hand, a filament slot or spool, or matches the settings card's material. The second refuses a sliced file whose commands before the first layer don't load or select a filament, so a print can't start with whatever is in the nozzle. Set `slicer.load_command` in your config if your firmware uses another command than `T0`, `T1` ....

## 8. Print gate

```
python -m design.print_gate dry-run --file parts/Dock/Dock_v1.gcode
python -m design.print_gate clear   --file parts/Dock/Dock_v1.gcode --approval approval.json --log my-prints/records/print_log.json
```

The dry run only reads: file, size, sha256, and whether the start routine loads a filament. The person writes `approval.json` naming that file and its sha256. `clear` passes once; the same approval again, a changed file, or another file is refused. Then the person (or a tool they approved) sends the file to the printer. Nothing in this repo talks to a printer.

## 9. Records

```
python -m design.records decision --dir my-prints/records --part Dock_v1 --choice "upright dock, 0.5 mm a side" --why "gate and path check PASS" --unverified "phone size"
python -m design.records task     --dir my-prints/records --part Dock_v1
python -m design.records metric   --dir my-prints/records --part Dock_v1 --name print_success --value 1
python -m design.records lesson   --dir my-prints/records --part Dock_v1 --text "0.5 mm a side was right for a phone in a case"
```

A decision for each delivered part (with what was UNVERIFIED), a print-and-report task for the person, the result once it is printed (the success metric), and any fit lesson. Fit lessons feed the clearance table for the next part.
