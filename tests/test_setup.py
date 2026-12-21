import json
import unittest

from helpers import ROOT, TempCase, quiet

from design import config as cfgmod
from design import setup
from design.setup import AnswerError

ANSWERS = {"printer": "Workshop printer: 220 x 220 x 250", "margin": "3", "nozzle": "0.4", "cad": "build123d",
           "units": "mm", "materials": "pla, PETG", "approvals": "all", "records": "folder", "agent": "claude-code"}


class Answers(unittest.TestCase):
    def bad(self, **over):
        with self.assertRaises(AnswerError) as ctx:
            setup.check_all({**ANSWERS, **over})
        return str(ctx.exception)

    def test_good_answers(self):
        p = setup.check_all(ANSWERS)
        self.assertEqual(p["printer"], {"name": "Workshop printer", "bed_mm": [220.0, 220.0, 250.0]})
        self.assertEqual((p["margin"], p["materials"]), (3.0, ["PLA", "PETG"]))
        self.assertEqual(p["approvals"], list(cfgmod.APPROVAL_ITEMS))

    def test_no_addresses_or_codes_as_printer_names(self):
        self.assertIn("address", self.bad(printer="10.0.0.5: 220 x 220 x 250"))  # privacy-ok (test value)
        self.assertIn("address", self.bad(printer="printer@home: 220 x 220 x 250"))

    def test_bad_answers_name_the_question(self):
        self.assertIn("printer", self.bad(printer="Workshop printer"))
        self.assertIn("three numbers", self.bad(printer="P: 220 x 220"))
        self.assertIn("between 50", self.bad(printer="P: 5 x 220 x 250"))
        self.assertIn("0 to 20", self.bad(margin="30"))
        self.assertIn("choose one of", self.bad(nozzle="0.5"))
        self.assertIn("choose from", self.bad(materials="WOOD"))
        self.assertIn("start-print", self.bad(approvals="publish, delete-files"))
        self.assertIn("unknown answers", self.bad(access_code="x"))
        self.assertIn("needs an answer", self.bad(printer=""))
        self.assertIn("must be text", self.bad(cad=["build123d"]))

    def test_interview_asks_again_and_takes_numbers_and_defaults(self):
        typed = iter(["nope", "Bench: 180 x 180 x 180", "", "", "3", "", "", "start-print", "2", ""])
        said = []
        raw, p = setup.interview(lambda _: next(typed), said.append)
        self.assertEqual((p["margin"], p["nozzle"], p["cad"], p["records"]), (2.0, "0.4", "solidcraft", "spreadsheet"))
        self.assertEqual(p["approvals"], ["start-print"])
        self.assertTrue(any("Not yet" in s for s in said))
        self.assertEqual(setup.check_all(raw), p)


class Plan(unittest.TestCase):
    def text(self, **over):
        p = setup.check_all({**ANSWERS, **over})
        return setup.plan(p, setup.make_config(p), "my-prints")

    def test_plan_follows_the_answers(self):
        self.assertIn("pip install build123d", self.text())
        self.assertIn("affiliated with Autodesk Fusion", self.text(cad="fusion"))
        self.assertIn("25.4", self.text(units="inch"))
        self.assertNotIn("25.4", self.text())
        self.assertIn("214 x 214 x 244", self.text())                  # 220/250 minus 3 mm each side
        self.assertIn("/print-design:design", self.text())
        self.assertNotIn("claude --plugin-dir", self.text(agent="scripts"))
        self.assertIn("Make four sheets", self.text(records="spreadsheet"))

    def test_every_choice_makes_a_plan_with_a_check_per_step(self):
        for q in setup.QUESTIONS:
            for choice in q["choices"] or []:
                text = self.text(**{q["key"]: choice})
                self.assertEqual(text.count("\n## "), text.count("**Check:**"))

    def test_files_the_plan_names_exist(self):
        for f in ("examples/demo.py", "examples/phone_dock.py", "templates/build123d_part_template.py",
                  "templates/part_template.py", "docs/use-path-check.md", "docs/pipeline.md",
                  "agents/print-design/skills/design/SKILL.md"):
            self.assertTrue((ROOT / f).exists(), f)


class Files(TempCase):
    def test_writes_the_starter_folder_and_refuses_to_overwrite(self):
        out = self.dir / "my-prints"
        answers = self.write("answers.json", json.dumps(ANSWERS))
        code, said = quiet(setup.main, ["--answers", str(answers), "--out", str(out)])
        self.assertEqual(code, 0, said)
        for f in ("config.json", "design-rules.md", "spec-table.md", "SETUP_PLAN.md", "setup_answers.json",
                  "records/decisions.csv", "records/tasks.csv", "records/metrics.csv", "records/lessons.csv",
                  "records/README.md", "parts/README.md"):
            self.assertTrue((out / f).exists(), f)
        cfg = cfgmod.load(out / "config.json")
        self.assertEqual((cfgmod.build_limits(cfg), cfg["printer"]["margin_mm"]), ([214.0, 214.0, 244.0], 3.0))
        rules = (out / "design-rules.md").read_text(encoding="utf-8")
        self.assertIn("| Bed (X x Y x Z) | 220 x 220 x 250 mm |", rules)
        self.assertNotIn("printer:start", rules)
        self.assertIn("214 x 214 x 244", (out / "spec-table.md").read_text(encoding="utf-8"))
        self.assertIn("Nothing was changed", quiet(setup.main, ["--answers", str(answers), "--out", str(out)])[1])

    def test_bad_answers_file_writes_nothing(self):
        out = self.dir / "x"
        answers = self.write("a.json", json.dumps({**ANSWERS, "approvals": "publish"}))
        code, said = quiet(setup.main, ["--answers", str(answers), "--out", str(out)])
        self.assertEqual(code, 2)
        self.assertIn("NOT SET UP", said)
        self.assertFalse(out.exists())

    def test_the_gate_uses_the_written_config(self):
        import phone_dock
        out = self.dir / "my-prints"
        quiet(setup.main, ["--answers", str(self.write("a.json", json.dumps(ANSWERS))), "--out", str(out)])
        cfg = cfgmod.load(out / "config.json")
        r = phone_dock.run(self.dir / "wide", {"width": 216}, cfg=cfg, log=lambda s: None)
        self.assertFalse(r["gate"]["PASS"])                            # 216 > 214
        r = phone_dock.run(self.dir / "ok", {"width": 214}, cfg=cfg, log=lambda s: None)
        self.assertTrue(r["gate"]["PASS"])

    def test_questions_list(self):
        code, said = quiet(setup.main, ["--questions"])
        self.assertEqual(code, 0)
        self.assertEqual(said.count("Key: "), len(setup.QUESTIONS))


if __name__ == "__main__":
    unittest.main()
