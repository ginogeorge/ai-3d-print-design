"""Use-path check. Synthetic cube cases ported from the original tests, plus an invented example:
a spray bottle sliding down into a wall caddy."""
import json
import subprocess
import sys
import unittest

from helpers import ROOT, TempCase

from design import mesh, use_path


def box(name, lo, hi):
    return {"name": name, "min": list(lo), "max": list(hi)}


class Cube(TempCase):
    def setUp(self):
        super().setUp()
        self.stl = mesh.write_stl(mesh.box((0, 0, 0), (10, 10, 10)), self.dir / "cube.stl")

    def check(self, env, obs, wps, **kw):
        return use_path.path_check(self.stl, env, obs, wps, raise_on_fail=False, **kw)

    def test_box_moving_into_cube_reports_first_step(self):
        r = self.check([box("probe", (20, 4, 4), (22, 6, 6))], [], [[0, 0, 0], [-20, 0, 0]])
        self.assertFalse(r["PASS"])
        f = r["first_collision"]
        self.assertEqual((f["hit"], f["step"]), ("part", 11))      # touches at 10 mm; more than 0.05 overlap at 11
        self.assertAlmostEqual(f["overlap_depth_mm"], 1.0, places=2)

    def test_touching_within_tolerance_passes(self):
        self.assertTrue(self.check([box("p", (9.96, 4, 4), (12, 6, 6))], [], [[0, 0, 0], [0, 0, 1]])["PASS"])
        self.assertFalse(self.check([box("p", (9.90, 4, 4), (12, 6, 6))], [], [[0, 0, 0], [0, 0, 1]])["PASS"])

    def test_box_fully_inside_and_part_inside_box_both_hit(self):
        self.assertFalse(self.check([box("in", (4, 4, 4), (6, 6, 6))], [], [[0, 0, 0], [0, 0, 1]])["PASS"])
        self.assertFalse(self.check([box("big", (-5, -5, -5), (15, 15, 15))], [], [[0, 0, 0], [0, 0, 1]])["PASS"])

    def test_obstacle_depth_is_exact(self):
        wall = box("wall", (-100, -100, -100), (100, 0, 100))
        r = self.check([box("p", (20, -1, 20), (22, 1, 22))], [wall], [[0, 0, 0], [0, 0, 1]])
        self.assertEqual(r["first_collision"]["hit"], "wall")
        self.assertAlmostEqual(r["first_collision"]["overlap_depth_mm"], 1.0, places=3)
        self.assertFalse(r["first_collision"]["depth_is_estimate"])

    def test_steps_are_one_mm_or_finer_and_end_exact(self):
        s = use_path.sample_path([[0, 0, 80], [0, 0, 0], [5, 0, 0]], 1.0)
        self.assertEqual(len(s), 86)
        self.assertLessEqual(max(b[0] - a[0] for a, b in zip(s, s[1:])), 1.0 + 1e-9)
        s = use_path.sample_path([[0, 0, 0], [0, 0, 2.5]], 1.0)
        self.assertEqual((len(s), s[-1][1]), (4, (0.0, 0.0, 2.5)))

    def test_bad_input_fails_closed(self):
        for env, wps in (([], [[0, 0, 0], [0, 0, 1]]),
                         ([box("a", (0, 0, 0), (1, 1, 1))], [[0, 0, 0]]),
                         ([{"name": "flat", "min": [0, 0, 0], "max": [0, 1, 1]}], [[0, 0, 0], [0, 0, 1]])):
            r = self.check(env, [], wps)
            self.assertFalse(r["PASS"])
            self.assertTrue(r["error"])
        r = use_path.path_check(self.dir / "nope.stl", [box("a", (0, 0, 0), (1, 1, 1))], [], [[0, 0, 0], [0, 0, 1]],
                                raise_on_fail=False)
        self.assertFalse(r["PASS"])

    def test_raises_like_the_gate(self):
        with self.assertRaises(use_path.PathCheckError) as cm:
            use_path.path_check(self.stl, [box("in", (4, 4, 4), (6, 6, 6))], [], [[0, 0, 0], [0, 0, 1]])
        self.assertFalse(cm.exception.report["PASS"])


class SprayBottleCaddy(TempCase):
    """A wall caddy: back plate against the wall (Y = 0), floor, front lip; 90 mm wide.
    The bottle drops in from 150 mm above. Its body fits; its trigger head sticks out backwards."""

    def setUp(self):
        super().setUp()
        self.stl = self.caddy(back_h=120)
        self.wall = box("wall", (-300, -100, -300), (400, 0, 400))
        self.body = box("bottle_body", (10, 5, 4), (80, 55, 184))
        self.path = [[0, 0, 150], [0, 0, 0]]

    def caddy(self, back_h):
        profile = [(0, 0), (60, 0), (60, 40), (56, 40), (56, 4), (4, 4), (4, back_h), (0, back_h)]
        return mesh.write_stl(mesh.extrude_profile(profile, 90), self.dir / f"caddy_{back_h}.stl")

    def test_body_alone_slides_in(self):
        r = use_path.path_check(self.stl, [self.body], [self.wall], self.path, raise_on_fail=False)
        self.assertTrue(r["PASS"], r["first_collision"])

    def test_trigger_head_reaching_behind_hits_the_wall(self):
        head = box("trigger_head", (30, -3, 184), (60, 40, 220))
        r = use_path.path_check(self.stl, [self.body, head], [self.wall], self.path, raise_on_fail=False)
        self.assertFalse(r["PASS"])
        f = r["first_collision"]
        self.assertEqual((f["envelope_box"], f["hit"]), ("trigger_head", "wall"))
        self.assertAlmostEqual(f["overlap_depth_mm"], 3.0, places=3)

    def test_tall_back_plate_catches_the_head_on_the_way_down(self):
        head = box("trigger_head", (30, 2, 184), (60, 40, 220))           # over the back plate, not the wall
        self.assertTrue(use_path.path_check(self.stl, [self.body, head], [self.wall], self.path,
                                            raise_on_fail=False)["PASS"])
        tall = self.caddy(back_h=200)
        r = use_path.path_check(tall, [self.body, head], [self.wall], self.path, raise_on_fail=False)
        self.assertFalse(r["PASS"])
        self.assertEqual(r["first_collision"]["hit"], "part")

    def test_spec_file_cli_exit_codes(self):
        head = box("trigger_head", (30, -3, 184), (60, 40, 220))
        spec = {"name": "caddy", "part_stl": self.stl.name, "envelope": [self.body, head],
                "obstacles": [self.wall], "waypoints": self.path, "sources": "invented example"}
        p = self.write("caddy_v1_pathcheck_spec.json", json.dumps(spec))
        res = subprocess.run([sys.executable, "-m", "design.use_path", str(p)], cwd=ROOT,
                             capture_output=True, text=True)
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        rep = json.loads((self.dir / "caddy_v1_pathcheck.json").read_text(encoding="utf-8"))
        self.assertEqual(rep["sources"], "invented example")
        spec["envelope"] = [self.body]
        p.write_text(json.dumps(spec), encoding="utf-8")
        res = subprocess.run([sys.executable, "-m", "design.use_path", str(p)], cwd=ROOT,
                             capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)


if __name__ == "__main__":
    unittest.main()
