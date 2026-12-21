# Design rules

The binding rules for every part. The AI follows them; the gate and the checks enforce the ones a script can measure. Numbers are starting points for a 0.4 mm nozzle and FDM printing; your own test prints win, and a fit lesson from a real print goes into your records.

<!-- printer:start -->
## Your printer

| Setting | Value |
|---|---|
| Printer | Example printer |
| Bed (X x Y x Z) | 256 x 256 x 256 mm |
| Margin at the bed edge | 2 mm each side |
| Largest part the gate accepts | 252 x 252 x 252 mm |
| Nozzle | 0.4 mm |
| Thinnest wall the gate accepts | 0.8 mm (two nozzle widths) |
| Materials on hand | PLA |

`python -m design.setup` writes your own copy of this file with your printer's numbers here.
<!-- printer:end -->

## 1. Real dimensions first

- Every size of a real object the part touches comes from a measurement or a published drawing, with the source next to it.
- Anything not measured or published is marked **UNVERIFIED** and goes to the person to measure, with a photo request. Don't model around a guess.
- Ask how often the object comes out of the part: daily use needs a looser fit than a part that holds something for good.

## 2. Use check (before the spec table)

A part can pass every check and still be useless: the slot fits, but a handle, latch or nozzle on the object hits the wall on the way in, because only the bit that touches the slot was modelled.

1. Walk through the whole use: how the part mounts, which way the object goes in, its full path in and out, which hand, and what it passes on the way (wall, shelf, neighbouring parts, cables).
2. List every object dimension that path touches, not only the mating profile: handles, latches, buttons, nozzles, anything that sticks out past the mounting face.
3. Mark anything not measured UNVERIFIED and ask.
4. Add a **Use check** row to the spec table: the path in words and the clearance to the wall or nearest obstacle along it.
5. **Path check (fails closed):** any part that holds or guides a real object gets a path-check spec (the object as boxes, leaving out the feature that is meant to run in the slot; the wall and other obstacles as boxes; the path as waypoints), and `python -m design.use_path <spec.json>` must PASS before delivery. Exit 1 means the object hits something: change the design, don't deliver. Worked example: a spray bottle sliding into a wall caddy, in [use-path-check.md](use-path-check.md).

## 3. Drawings first

No CAD model, build script or test piece before the person has seen and OK'd drawings of it: a 3D view of the part in use and, for any fit or mechanism, a dimensioned cross section that shows how it works (for a change: today and new side by side). A yes to an idea in words is not that OK.

## 4. Geometry (0.4 mm nozzle)

- **Walls:** 0.8 mm absolute minimum, 1.6 mm standard, 2.4 to 3.0 mm structural. Prefer multiples of the nozzle width (clean perimeter counts).
- **Small features:** at least 0.8 mm. Embossed or engraved text at least 0.5 mm deep and 6 mm tall.
- **Overhangs:** up to 45 degrees from vertical print clean. Steeper: turn the part, add a chamfer, or plan supports.
- **No ledge in mid-air.** A flat step facing down with nothing under it strings and droops. Put a 45 degree chamfer (or steeper) under it so each layer sits on the one below. Flat ceilings stay only as bridges of 10 mm or less between two walls. If a flat overhang must stay (a working face), slice with supports on the build plate only and say so on the settings card.
- **Bridges:** up to 10 mm is safe; 10 to 30 mm expect sag; over 30 mm redesign.
- **Holes:** at least 1.0 mm across on a vertical axis, 2.0 mm on a horizontal axis. Vertical holes print 0.1 to 0.2 mm small: add 0.2 mm for a fastener. Clearance holes: M3 3.4 mm, M4 4.5 mm, M5 5.5 mm (already compensated). Heat-set insert for M3: 4.0 mm hole, 2.0 mm wall around it.
- **Elephant foot:** a 0.2 mm x 45 degree chamfer on the bottom edges of parts that must fit something.
- **Edges:** fillet vertical edges (1 mm or more) for strength; chamfer, don't fillet, the bottom edges.
- **Wall-hung parts:** keyhole slots run upwards from the round hole. Cable cut-outs need an open edge.

## 5. Fit clearances (per side, PLA)

| Fit | Clearance |
|---|---|
| Press fit | 0.05 to 0.10 mm |
| Snug (snap-on) | 0.15 to 0.20 mm |
| Sliding | 0.25 to 0.30 mm |
| Loose, free | 0.40 to 0.50 mm |

PETG: add 0.05 mm. ABS and ASA: add 0.10 mm, and consider a 0.4 to 0.6 % shrink allowance on precise parts over 100 mm.

## 6. Orientation

- Layers bond weakest along Z: put the load path in the XY plane.
- Largest flat face down. Fewer supports before more speed.
- Functional holes vertical where possible (they print roundest).
- The gate checks the part in print orientation: lowest point at Z = 0, inside the bed with the margin.

## 7. A storage grid, as an example standard

If you print many storage parts (bins, drawer inserts, trays), pick one grid and keep it. One that works: a **40 mm square**. A bin's outside is n x 40 mm minus 0.4 mm (0.2 mm gap each side), so 1 x 1 up to 6 x 6 (240 mm) fits a 256 mm bed with room to spare. Heights in 20 mm steps let bins of one height carry a bigger bin. Fill leftover space with a thin spacer, not an odd-size bin.

## 8. Print settings card (delivered with every part)

| Setting | PLA | PETG | ABS |
|---|---|---|---|
| Nozzle | 210 to 220 °C | 240 to 250 °C | 250 to 270 °C |
| Bed | 55 to 65 °C | 70 to 80 °C | 90 to 100 °C |
| Plate | textured PEI | textured PEI | textured PEI and glue |
| Fan | 100 % | 30 to 40 % | 0 to 20 % |
| Walls | 3 (4 structural) | 3 to 4 | 4 |
| Infill | 15 % gyroid (25 to 40 % functional) | 25 % | 25 to 40 % |
| Brim | no (unless tall and thin) | no | yes, 5 mm |
| Enclosure | open is fine | open is fine | closed |

The card also names the orientation, supports (yes or no and where), the gate result, and the UNVERIFIED list. `design/card.py` writes it; your filament maker's numbers win.

## 9. Output contract (every design)

1. `<Part>.stl`: the mesh for slicing.
2. `<Part>.3mf`: the mesh with units, for slicers that read 3MF.
3. `<Part>.step`: the exact solid, a STEP file you can open in SolidWorks or AutoCAD (or Fusion, FreeCAD) to edit. It comes from the CAD program; the standard-library template writes STL and 3MF only.
4. The print settings card.
5. The gate report: one solid, watertight, inside the bed with the margin, sitting on the bed, wall declared, volume more than 0.
6. For parts that hold or guide something: the path-check spec and its PASS report.

## 10. Slicing and printing

- Slice only with the material mapping: every object mapped to a material on hand and a filament slot or spool, matching the settings card (`python -m design.slice_check job`). A sliced file whose start routine loads no filament is refused (`python -m design.slice_check sliced`).
- A print starts only after a read-only dry run and the person's yes for that exact file, once (`python -m design.print_gate`). A yes for one file never covers a second print or a changed file.
