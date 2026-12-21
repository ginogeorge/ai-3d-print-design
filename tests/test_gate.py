import json
import unittest

from helpers import TempCase, quiet

from design import config as cfgmod
from design import gate, mesh


def cfg(**printer):
    c = cfgmod.load()
    c["printer"].update(printer)
    return cfgmod.validate(c)


class Mesh(TempCase):
    def test_box_measures_and_round_trips(self):
        b = mesh.box((0, 0, 0), (10, 20, 30))
        self.assertAlmostEqual(mesh.volume(b), 6000)
        self.assertEqual(mesh.bodies(b), 1)
        self.assertEqual(mesh.edge_report(b)["open_edges"], 0)
        p = mesh.write_stl(b, self.dir / "b.stl")
        self.assertAlmostEqual(mesh.volume(mesh.read_stl(p)), 6000, places=2)

    def test_ascii_stl_is_read(self):
        b = mesh.box((0, 0, 0), (1, 1, 1))
        lines = ["solid t"]
        for t in b:
            lines += ["facet normal 0 0 0", "outer loop"] + [f"vertex {x} {y} {z}" for x, y, z in t] + ["endloop", "endfacet"]
        p = self.write("a.stl", "\n".join(lines + ["endsolid t"]))
        self.assertAlmostEqual(mesh.volume(mesh.read_stl(p)), 1.0)

    def test_extrusion_volume_matches_the_area_either_way_round(self):
        prof = [(0, 0), (30, 0), (30, 5), (5, 5), (5, 25), (0, 25)]        # an L
        for p in (prof, list(reversed(prof))):
            t = mesh.extrude_profile(p, 12)
            self.assertAlmostEqual(mesh.volume(t), abs(mesh.polygon_area(prof)) * 12)
            self.assertEqual(mesh.edge_report(t)["flipped_or_shared_edges"], 0)

    def test_3mf_is_a_zip_with_a_model(self):
        import zipfile
        p = mesh.write_3mf(mesh.box((0, 0, 0), (1, 1, 1)), self.dir / "b.3mf")
        with zipfile.ZipFile(p) as z:
            self.assertIn("3D/3dmodel.model", z.namelist())
            self.assertIn('unit="millimeter"', z.read("3D/3dmodel.model").decode())

    def test_bad_profiles_are_refused(self):
        for bad in ([(0, 0), (1, 1)], [(0, 0), (1, 0), (2, 0)]):
            with self.assertRaises(mesh.MeshError):
                mesh.extrude_profile(bad, 5)


class Gate(TempCase):
    def test_good_part_passes(self):
        r = gate.gate(mesh.box((0, 0, 0), (50, 40, 30)), "ok", 1.6)
        self.assertTrue(r["PASS"])
        self.assertEqual(r["build_limit_mm"], [252.0, 252.0, 252.0])

    def test_too_big_for_the_bed_fails(self):
        with self.assertRaises(gate.GateError) as cm:
            gate.gate(mesh.box((0, 0, 0), (253, 40, 30)), "wide", 1.6)
        self.assertFalse(cm.exception.report["checks"]["fits_bed"])
        self.assertIn("over the limit", str(cm.exception))

    def test_bed_and_margin_come_from_the_config(self):
        part = mesh.box((0, 0, 0), (215, 40, 30))
        self.assertFalse(gate.gate(part, "p", 1.6, cfg(bed_mm=[220, 220, 250], margin_mm=3), raise_on_fail=False)["PASS"])
        self.assertTrue(gate.gate(part, "p", 1.6, cfg(bed_mm=[220, 220, 250], margin_mm=2), raise_on_fail=False)["PASS"])

    def test_two_bodies_fail_unless_expected(self):
        two = mesh.box((0, 0, 0), (10, 10, 10)) + mesh.box((20, 0, 0), (30, 10, 10))
        self.assertFalse(gate.gate(two, "two", 1.6, raise_on_fail=False)["checks"]["one_solid"])
        self.assertTrue(gate.gate(two, "two", 1.6, expected_bodies=2, raise_on_fail=False)["PASS"])

    def test_open_mesh_fails(self):
        r = gate.gate(mesh.box((0, 0, 0), (10, 10, 10))[:-1], "open", 1.6, raise_on_fail=False)
        self.assertFalse(r["checks"]["watertight"])

    def test_inside_out_mesh_fails(self):
        flipped = [(a, c, b) for a, b, c in mesh.box((0, 0, 0), (10, 10, 10))]
        self.assertFalse(gate.gate(flipped, "flip", 1.6, raise_on_fail=False)["checks"]["volume_positive"])

    def test_floating_part_fails(self):
        r = gate.gate(mesh.box((0, 0, 5), (10, 10, 15)), "float", 1.6, raise_on_fail=False)
        self.assertFalse(r["checks"]["sits_on_bed"])

    def test_wall_must_be_declared_and_thick_enough(self):
        b = mesh.box((0, 0, 0), (10, 10, 10))
        self.assertFalse(gate.gate(b, "w", None, raise_on_fail=False)["PASS"])
        self.assertFalse(gate.gate(b, "w", 0.6, raise_on_fail=False)["PASS"])
        self.assertFalse(gate.gate(b, "w", 1.0, cfg(nozzle_mm=0.6), raise_on_fail=False)["PASS"])  # needs 1.2

    def test_missing_input_fails_closed(self):
        self.assertFalse(gate.gate(self.dir / "nope.stl", "x", 1.6, raise_on_fail=False)["PASS"])
        self.assertFalse(gate.gate([], "x", 1.6, raise_on_fail=False)["PASS"])
        with self.assertRaises(gate.GateError):
            gate.gate(mesh.box((0, 0, 0), (1, 1, 1)), "", 1.6)

    def test_stage_check_catches_a_missed_cut(self):
        b = mesh.box((0, 0, 0), (10, 10, 10))
        gate.check_stage("block", b, 1000, [10, 10, 10])
        with self.assertRaises(gate.GateError):
            gate.check_stage("block - hole", b, 950, [10, 10, 10])   # the cut changed nothing

    def test_cli_exit_codes_and_report(self):
        stl = mesh.write_stl(mesh.box((0, 0, 0), (300, 10, 10)), self.dir / "w.stl")
        out = self.dir / "r.json"
        code, said = quiet(gate.main, [str(stl), "--name", "w", "--min-wall", "2", "--out", str(out)])
        self.assertEqual(code, 1, said)
        self.assertFalse(json.loads(out.read_text(encoding="utf-8"))["PASS"])
        bad_cfg = self.write("c.json", json.dumps({"printer": {"bed_mm": [10, 10]}}))
        self.assertEqual(quiet(gate.main, [str(stl), "--name", "w", "--config", str(bad_cfg)])[0], 2)


class Config(TempCase):
    def test_print_approval_cannot_be_removed(self):
        with self.assertRaises(cfgmod.ConfigError):
            cfgmod.load(self.write("c.json", json.dumps({"approvals": ["publish"]})))

    def test_unknown_material_is_refused(self):
        with self.assertRaises(cfgmod.ConfigError):
            cfgmod.load(self.write("c.json", json.dumps({"materials": ["WOOD"]})))


if __name__ == "__main__":
    unittest.main()
