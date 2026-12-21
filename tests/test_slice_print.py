import json
import unittest
import zipfile
from datetime import datetime, timezone

from helpers import TempCase, quiet

from design import config as cfgmod
from design import print_gate, records, slice_check

CFG = cfgmod.validate({**cfgmod.load(), "materials": ["PLA", "PETG"]})
GOOD = "; T0 in a comment does not count\nG28\nT1\n;LAYER_CHANGE\nG1 Z0.2\n"
NO_LOAD = "; T0 only in a comment\nG28\n;LAYER_CHANGE\nT0\nG1 Z0.2\n"      # loads only after the first layer
JOB = {"part": "Dock", "card_material": "PLA", "objects": ["Dock", "Clip"],
       "material_mapping": {"Dock": {"material": "PLA", "slot": 1}, "Clip": {"material": "pla", "slot": 2}}}


class SliceJob(unittest.TestCase):
    def test_complete_mapping_may_be_sliced(self):
        self.assertEqual(slice_check.check_job(JOB, CFG), [])

    def test_missing_or_empty_mapping_is_refused(self):
        for bad in ({k: v for k, v in JOB.items() if k != "material_mapping"}, {**JOB, "material_mapping": {}}):
            self.assertIn("refuse to slice", slice_check.check_job(bad, CFG)[0])

    def test_each_object_needs_a_material_on_hand_a_slot_and_the_card_material(self):
        def problems(**m):
            return " ".join(slice_check.check_job({**JOB, "material_mapping": {**JOB["material_mapping"], **m}}, CFG))
        self.assertIn("'Clip' has no material mapping", " ".join(slice_check.check_job(
            {**JOB, "material_mapping": {"Dock": JOB["material_mapping"]["Dock"]}}, CFG)))
        self.assertIn("not in your materials", problems(Clip={"material": "ABS", "slot": 2}))
        self.assertIn("settings card says PLA", problems(Clip={"material": "PETG", "slot": 2}))
        self.assertIn("no filament slot", problems(Clip={"material": "PLA"}))
        self.assertIn("not an object", problems(Ghost={"material": "PLA", "slot": 3}))
        self.assertIn("card_material", " ".join(slice_check.check_job({**JOB, "card_material": ""}, CFG)))


class SlicedFile(TempCase):
    def test_start_routine_must_load_before_the_first_layer(self):
        self.assertEqual(slice_check.start_routine_missing(self.write("ok.gcode", GOOD), CFG), [])
        self.assertTrue(slice_check.start_routine_missing(self.write("bad.gcode", NO_LOAD), CFG))
        self.assertTrue(slice_check.start_routine_missing(self.write("nomark.gcode", "T0\nG1\n"), CFG))

    def test_gcode_inside_a_3mf_is_read(self):
        p = self.dir / "plate.3mf"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("Metadata/plate_1.gcode", GOOD)
            z.writestr("Metadata/plate_2.gcode", NO_LOAD)
        self.assertEqual(slice_check.start_routine_missing(p, CFG), ["Metadata/plate_2.gcode"])
        empty = self.dir / "empty.3mf"
        with zipfile.ZipFile(empty, "w") as z:
            z.writestr("3D/3dmodel.model", "<model/>")
        self.assertTrue(slice_check.start_routine_missing(empty, CFG))

    def test_load_command_comes_from_the_config(self):
        cfg = {**CFG, "slicer": {**CFG["slicer"], "load_command": r"^\s*M600\b"}}
        self.assertTrue(slice_check.start_routine_missing(self.write("t.gcode", GOOD), cfg))
        self.assertFalse(slice_check.start_routine_missing(self.write("m.gcode", "M600\n;LAYER_CHANGE\n"), cfg))

    def test_cli(self):
        self.assertEqual(quiet(slice_check.main, ["job", str(self.write("j.json", json.dumps(
            {**JOB, "material_mapping": {}})))])[0], 1)
        self.assertEqual(quiet(slice_check.main, ["sliced", str(self.write("g.gcode", GOOD))])[0], 0)
        self.assertEqual(quiet(slice_check.main, ["job", str(self.write("x.json", "[]"))])[0], 2)


class PrintGate(TempCase):
    def setUp(self):
        super().setUp()
        self.g = self.write("Dock_v1.gcode", GOOD)
        self.log = self.dir / "records" / "print_log.json"
        self.dry = print_gate.dry_run(self.g, CFG)

    def approve(self, **over):
        a = {"file": self.dry["file"], "sha256": self.dry["sha256"], "approved_by": "owner", **over}
        return self.write("approval.json", json.dumps(a))

    def test_dry_run_reads_only_and_names_the_file(self):
        self.assertTrue(self.dry["start_routine_ok"])
        self.assertEqual(len(self.dry["sha256"]), 64)
        self.assertFalse(self.log.exists())

    def test_no_approval_no_print(self):
        with self.assertRaises(print_gate.PrintGateError):
            print_gate.clear(self.g, self.dir / "none.json", self.log, CFG)

    def test_one_print_per_yes(self):
        a = self.approve()
        e = print_gate.clear(self.g, a, self.log, CFG, now=datetime(2026, 1, 2, tzinfo=timezone.utc))
        self.assertEqual(e["file"], "Dock_v1.gcode")
        with self.assertRaises(print_gate.PrintGateError) as cm:
            print_gate.clear(self.g, a, self.log, CFG)
        self.assertIn("already used", str(cm.exception))
        self.assertEqual(len(json.loads(self.log.read_text(encoding="utf-8"))), 1)

    def test_approval_must_name_this_file_unchanged(self):
        for over, why in (({"file": "Other.gcode"}, "not"), ({"approved_by": ""}, "who"), ({"sha256": "0" * 64}, "changed")):
            with self.assertRaises(print_gate.PrintGateError) as cm:
                print_gate.clear(self.g, self.approve(**over), self.log, CFG)
            self.assertIn(why, str(cm.exception))
        a = self.approve()
        self.g.write_text(GOOD + "G1 X10\n", encoding="utf-8")          # edited after the dry run
        with self.assertRaises(print_gate.PrintGateError):
            print_gate.clear(self.g, a, self.log, CFG)

    def test_file_without_load_command_is_never_cleared(self):
        bad = self.write("Bad.gcode", NO_LOAD)
        dry = print_gate.dry_run(bad, CFG)
        self.assertFalse(dry["start_routine_ok"])
        a = self.write("a2.json", json.dumps({"file": "Bad.gcode", "sha256": dry["sha256"], "approved_by": "owner"}))
        with self.assertRaises(print_gate.PrintGateError):
            print_gate.clear(bad, a, self.log, CFG)

    def test_cli(self):
        self.assertEqual(quiet(print_gate.main, ["clear", "--file", str(self.g), "--log", str(self.log)])[0], 1)
        args = ["clear", "--file", str(self.g), "--approval", str(self.approve()), "--log", str(self.log)]
        self.assertEqual(quiet(print_gate.main, args)[0], 0)
        self.assertEqual(quiet(print_gate.main, args)[0], 1)


class Records(TempCase):
    def test_rows_and_metric_checks(self):
        d = str(self.dir / "rec")
        self.assertEqual(quiet(records.main, ["decision", "--dir", d, "--part", "Dock_v1", "--choice", "c", "--why", "w"])[0], 0)
        self.assertEqual(quiet(records.main, ["task", "--dir", d, "--part", "Dock_v1"])[0], 0)
        self.assertEqual(quiet(records.main, ["metric", "--dir", d, "--part", "Dock_v1", "--name", "print_success",
                                              "--value", "1"])[0], 0)
        self.assertEqual(quiet(records.main, ["lesson", "--dir", d, "--part", "Dock_v1", "--text", "loose is right"])[0], 0)
        for bad in (["metric", "--name", "print_success", "--value", "2"], ["metric", "--name", "speed", "--value", "1"],
                    ["metric", "--name", "filament_g", "--value", "lots"], ["decision", "--choice", "c"], ["task"]):
            part = [] if bad == ["task"] else ["--part", "Dock_v1"]
            self.assertEqual(quiet(records.main, [*bad, "--dir", d, *part])[0], 2, bad)
        tasks = (self.dir / "rec" / "tasks.csv").read_text(encoding="utf-8")
        self.assertIn("Print and report Dock_v1", tasks)


if __name__ == "__main__":
    unittest.main()
