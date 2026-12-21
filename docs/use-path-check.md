# The use-path check

A part can pass every geometry check and still be useless. Picture a wall caddy for a spray bottle: the pocket is the right size, the walls are thick enough, the gate says PASS. Then the bottle goes in, and its trigger head, which sticks out backwards over the bottle, hits the wall before the bottle reaches the floor of the caddy. Only the bottle's body was modelled.

The use-path check moves the **whole** object along its path in and out and reports the first thing it hits.

## What goes in the spec

| Key | What | Example (spray bottle in a wall caddy) |
|---|---|---|
| `part_stl` | The exported part, in the same coordinates as the boxes | `caddy_v1.stl` |
| `envelope` | Boxes that together cover the object, usually in its seated pose. Leave out the feature that is meant to run in the slot (a rail, a lip): it sits inside the part by design | `bottle_body`, `trigger_head` |
| `obstacles` | Boxes for what is around the part: the wall behind it, a shelf above, a neighbour | `wall` (everything behind Y = 0) |
| `waypoints` | Offsets from the seated pose, start first | `[[0, 0, 150], [0, 0, 0]]`: dropped in from 150 mm above |
| `tolerance_mm` | Overlap that counts as touching, not a hit | `0.05` |
| `step_mm` | Largest step along the path | `1.0` |

Any other key (`sources`, `not_modelled`, `assumed`) is copied into the report, so the report says what was and wasn't checked.

```json
{
  "name": "Caddy_v1 bottle path",
  "part_stl": "Caddy_v1.stl",
  "tolerance_mm": 0.05,
  "step_mm": 1.0,
  "envelope": [
    {"name": "bottle_body",  "min": [10, 5, 4],   "max": [80, 55, 184], "source": "measured"},
    {"name": "trigger_head", "min": [30, -3, 184], "max": [60, 40, 220], "source": "measured"}
  ],
  "obstacles": [{"name": "wall", "min": [-300, -100, -300], "max": [400, 0, 400]}],
  "waypoints": [[0, 0, 150], [0, 0, 0]],
  "not_modelled": ["the hanging loop on the trigger guard"]
}
```

```
python -m design.use_path Caddy_v1_pathcheck_spec.json
FAIL: path check FAILED: 'trigger_head' hits 'wall' at step 0 (0.0 mm along the path, offset [0.0, 0.0, 150.0]), overlap 3.0 mm
```

The head reaches 3 mm behind the caddy's back face, into the wall. The fix is in the design, not the check: move the pocket 3 mm or more out from the wall (a thicker back plate, or stand-offs), then run the check again. A taller back plate fails too, the other way: the head comes down onto it. Both cases are in `tests/test_use_path.py`.

## How it works

- The path is cut into steps of `step_mm` or less along each straight segment; the last step lands exactly on the last waypoint. Taking the object out is the same path backwards, so one direction is enough.
- At each step every envelope box is tested against the part's mesh (triangle-box overlap, plus a point-in-mesh test for a box fully inside the solid) and against every obstacle box.
- Each box is shrunk by `tolerance_mm` on every side before the test, so faces that sit on each other, or overlap by less than the tolerance, pass.
- Overlap depth is exact for box against box and an estimate for box against the mesh (the largest extra shrink that still touches).
- Exit 1 for any hit **or** any invalid input (no envelope, fewer than two waypoints, a box with no volume, a missing STL). It fails closed.

## Tips

- Measure the object in the pose it ends up in, then give the path as offsets from there.
- List every size the path touches, not just the mating profile: handles, nozzles, latches, buttons, cables, anything that sticks out past the mounting face. Mark sizes you assumed in a `assumed` list in the spec.
- A sloped or curved path is a few straight segments: `[[0, 40, 120], [0, 0, 60], [0, 0, 0]]`.
- The sample part runs it for real: `python examples/phone_dock.py` (PASS) and `python examples/phone_dock.py --phone-thickness 13` (a thicker case hits the back support).
