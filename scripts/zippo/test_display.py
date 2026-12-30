# SPDX-License-Identifier: GPL-2.0-only
import subprocess
import tempfile
import unittest
from pathlib import Path


class DisplayTest(unittest.TestCase):
    def check(self, args, names, expected, param=""):
        script = Path(__file__).with_name("inspect_display.sh").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "cmdline").write_text("serial=private " + args)
            (root / "param").write_text(param)
            for i, name in enumerate(names):
                (root / f"input{i}").write_text(name + "\n")
            script = script.replace("/sys/module/msm_drm/parameters/dsi_display0", "./param")
            script = script.replace("/proc/cmdline", "./cmdline")
            script = script.replace("/sys/class/input/input*/name", "./input*")
            run = subprocess.run(["sh"], input=script, cwd=tmp, text=True,
                                 capture_output=True, check=True)
            self.assertEqual(run.stdout, expected + "\n")
            self.assertEqual(run.stderr, "")

    def test_selection(self):
        tm = "dsi_tianma_nt37700_amoled_cmd_display"
        sm = "dsi_smd639_amoled_fhd_cmd_display"
        key = "msm_drm.dsi_display0="
        self.check(key + tm + ":config0:timing0", ["fts_ts", "private"],
                   "panel=NT37700 input=FTS result=consistent", tm)
        self.check("", ["synaptics_dsx"], "panel=SMD639 input=DSX result=consistent", sm)
        self.check(key + sm, ["fts_ts"], "panel=SMD639 input=FTS result=conflict")
        self.check(key + sm, ["synaptics_dsx"], "panel=SMD639 input=DSX result=conflict", tm)
        self.check("-- " + key + sm, ["synaptics_dsx"],
                   "panel=unknown input=DSX result=incomplete")
        self.check(key + "private_tianma", [], "panel=unrecognized input=unknown result=incomplete")
        self.check("", ["fts_ts", "synaptics_dsx"], "panel=unknown input=DSX result=conflict")
        self.check("", [], "panel=unknown input=unknown result=incomplete")


if __name__ == "__main__":
    unittest.main()
