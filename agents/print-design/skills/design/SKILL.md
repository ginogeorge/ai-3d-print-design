---
name: design
description: "Design a 3D-printable part from a sentence and take it to a printed part in nine steps: real dimensions with sources (UNVERIFIED for anything not measured), drawings first, a spec table with a use check, template-based CAD with named parameters and measured stages, the fail-closed gate plus a use-path check, an optional independent cross-check, export (STL, 3MF, STEP) with a settings card and a slice that is refused without the material mapping, a print gate (dry run, then one print per yes naming the file), and records. Use for 'design a part', 'make me a holder for X', 'print a bracket', 'revise the dock to v2'."
metadata:
  version: "0.1.0"
  model_hint: "opus for judgement and modelling; sonnet for re-exports"
---

# Design a part

Read `my-prints/config.json` (printer, bed, margin, nozzle, materials, what needs a yes) and `my-prints/design-rules.md` first. No config yet: run `/print-design:setup`. Work in `my-prints/parts/<Part>/`; name files `<Part>_vN.<ext>`.

The gates are scripts. Run them and read their output; never state that a check passed without running it, and never work around a FAIL.

## 1. Real dimensions, with sources
- Ask one focused question if the object, size or fit is unclear, and how often the object comes out.
- For every size of a real object the part touches: measured by the person, or published (spec sheet, manufacturer drawing) with the source. Anything else is **UNVERIFIED**: ask the person in one message, with a photo request, and don't model around a guess.
- Read `my-prints/records/lessons.csv` for fit lessons from earlier parts.

## 2. Drawings first
Before any CAD: a 3D view of the part in use and, for any fit or mechanism, a dimensioned cross section showing how it works (for a change: today and new side by side). Show them and wait for the person's OK on the drawings. A yes to the idea in words doesn't count.

## 3. Spec table
Fill in a copy of `my-prints/spec-table.md`: sizes against the bed limit, material on hand, thinnest wall (at least two nozzle widths), fit and clearance per side (design rules section 5), orientation, supports, and the **Use check** row: walk the whole use (how it mounts, which way the object goes in, its full path in and out, what it passes: wall, shelf, neighbours, cables) and list every object size that path touches, not only the mating profile. First-of-kind or load-bearing parts: get the person's OK on the table.

## 4. Template-based CAD
Copy the template that matches `cad` in the config: `templates/build123d_part_template.py` (build123d), `templates/part_template.py` (standard library, one profile pushed out to a width), or drive the CAD program the person chose (SolidCraft, Fusion, SolidWorks, CadQuery) through its own connector, add-in or API with the same habits:
- every size a named parameter at the top with its reason; sizes that must follow a parameter written from parameter names, never raw numbers;
- the expected volume and size of each stage worked out by hand first, then each stage measured against them (`design.gate.check_stage` or the CAD tool's measure). A cut that leaves the volume unchanged missed; a join that adds a body didn't touch;
- the part in print orientation (largest flat face down, load path in XY, lowest point at Z = 0), no ledge in mid-air (45 degree chamfer under it), bridges 10 mm or less.
Check any CAD call you haven't used before against that program's documentation. Don't guess an API.

## 5. Gate, then the use-path check (both fail closed)
```
python -m design.gate my-prints/parts/<Part>/<Part>_vN.stl --name <Part>_vN --min-wall <mm> --config my-prints/config.json --out my-prints/parts/<Part>/<Part>_vN_validation.json
```
Exit 1: fix the model, rebuild, gate again. Don't export, deliver or slice around it.

A part that holds or guides a real object also gets `<Part>_vN_pathcheck_spec.json` (the object's envelope as boxes from the measured sizes, leaving out the feature meant to run in the slot; the wall and neighbours as obstacles; the path as waypoints; assumed sizes listed under `assumed`), then:
```
python -m design.use_path my-prints/parts/<Part>/<Part>_vN_pathcheck_spec.json
```
Exit 1 means the object hits something: change the design. See `docs/use-path-check.md`.

## 6. Independent cross-check (optional)
If Blender or another mesh tool is available: check the STL there (closed solid, volume within 1 % of the gate's) and render a view of the part in use. If you skip it, say so on the settings card.

## 7. Export, settings card, slice
- Deliver STL, 3MF and STEP (from the CAD program; say on the card if STEP isn't available), the gate report, the path-check report and the settings card (`design/card.py`: material, temperatures, walls, infill, orientation, supports, and the UNVERIFIED list).
- Write `<Part>_vN_job.json` with the material mapping: every object to a material on hand and a filament slot or spool, matching the card. Then `python -m design.slice_check job <job.json> --config my-prints/config.json`. Refused: fix the mapping; never slice without it.
- After slicing: `python -m design.slice_check sliced <file> --config my-prints/config.json`. Refused means the start routine loads no filament: slice again with the mapping. Treat any slicer warning or support you didn't plan as a stop.

## 8. Print gate
- `python -m design.print_gate dry-run --file <sliced file> --config my-prints/config.json` reads only. Show the person the file name, size and sha256.
- A print starts only after the person's yes in this chat for that exact file. **The person writes `approval.json`**, never you. Then `python -m design.print_gate clear --file <sliced file> --approval approval.json --log my-prints/records/print_log.json`. One approval clears one print; a changed file or a used approval is refused.
- Sending the file to the printer goes through the person's own printer tool, and only after `clear` passed. Never pause, stop or start a print the person didn't ask for, and never start one as part of a design delivery.

## 9. Records (definition of done)
```
python -m design.records decision --dir my-prints/records --part <Part>_vN --choice "..." --why "..." --unverified "..."
python -m design.records task     --dir my-prints/records --part <Part>_vN
```
When the person reports the print: a `metric` row (`print_success` 1 or 0, and `fit_clearance_mm` if a fit was tested) and a `lesson` row for anything the fit taught. If records live in a spreadsheet, add the same rows there.

Done means: files and both reports in `my-prints/parts/<Part>/`, the settings card with its UNVERIFIED list, a decision row and a print-and-report task. A "done" without the reports is not done.

## Never, without the person's yes in this chat
Start a print, publish or share a design, delete files, or buy filament (and anything else the config lists under `approvals`). Never ask for, store or repeat a printer address, access code or password.
