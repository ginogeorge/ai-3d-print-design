import importlib.util
import subprocess
import sys
import unittest

from helpers import ROOT, TempCase, quiet

import phone_dock
from design import mesh


class Examples(TempCase):
    def test_demo_runs_end_to_end(self):
        res = subprocess.run([sys.executable, str(ROOT / "examples" / "demo.py")], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("demo finished", res.stdout)
        self.assertNotIn("UNEXPECTED", res.stdout)

    def test_sample_part_writes_every_file_on_pass(self):
        out = self.dir / "dock"
        code, said = quiet(phone_dock.main, ["--out", str(out)])
        self.assertEqual(code, 0, said)
        for suffix in (".stl", ".3mf", "_validation.json", "_pathcheck_spec.json", "_pathcheck.json", "_card.md",
                       "_job.json"):
            self.assertTrue((out / f"PhoneDock_v1{suffix}").exists(), suffix)
        self.assertAlmostEqual(mesh.volume(mesh.read_stl(out / "PhoneDock_v1.stl")), 123880, delta=1)
        self.assertIn("UNVERIFIED", (out / "PhoneDock_v1_card.md").read_text(encoding="utf-8"))

    def test_failing_examples_are_refused(self):
        self.assertEqual(quiet(phone_dock.main, ["--out", str(self.dir / "w"), "--set", "width=300"])[0], 1)
        self.assertFalse((self.dir / "w").exists())
        self.assertEqual(quiet(phone_dock.main, ["--out", str(self.dir / "t"), "--phone-thickness", "13"])[0], 1)
        self.assertFalse((self.dir / "t" / "PhoneDock_v1_card.md").exists())   # no card for a part that fails its use

    def test_standard_library_template_runs(self):
        spec = importlib.util.spec_from_file_location("part_template", ROOT / "templates" / "part_template.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        code, said = quiet(mod.main, ["--out", str(self.dir / "ex")])
        self.assertEqual(code, 0, said)
        self.assertTrue((self.dir / "ex" / "ExamplePart_v1.stl").exists())


@unittest.skipUnless(importlib.util.find_spec("build123d"), "build123d not installed")
class Build123dTemplate(TempCase):
    def test_build123d_template_builds_gates_and_exports(self):
        res = subprocess.run([sys.executable, str(ROOT / "templates" / "build123d_part_template.py"),
                              "--out", str(self.dir / "b")], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        for ext in (".stl", ".step", ".3mf"):
            self.assertTrue((self.dir / "b" / f"PhoneDock_v1_b123d{ext}").exists(), ext)


if __name__ == "__main__":
    unittest.main()
