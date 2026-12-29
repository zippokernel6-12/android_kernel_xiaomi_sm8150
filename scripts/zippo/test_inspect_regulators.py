# SPDX-License-Identifier: GPL-2.0-only
import unittest

from inspect_regulators import inspect


class RegulatorTest(unittest.TestCase):
    def test_shared_and_missing(self):
        result = inspect([
            " regulator                      use open bypass voltage current min max",
            " pm8150_s6  1 1 0 920mV 0mA 920mV 1128mV",
            "    pm8150_l5 2 3 0 880mV 0mA 880mV 880mV",
            "       1d87000.ufsphy_mem 880mV 880mV",
            "       88e2000.hsphy 0mV 880mV",
            "    unrelated 0 0 0 0mV 0mA",
            "       unrelated-device 0mV 0mV",
            " pm8150l_bob 0 0 0 0mV 0mA",
        ])
        self.assertEqual(result["rails"]["pm8150_l5"], {
            "parent": "pm8150_s6", "use_count": 2, "reported_mV": 880,
            "consumers": ["1d87000.ufsphy_mem", "88e2000.hsphy"]})
        self.assertIsNone(result["rails"]["pm8150l_bob"]["parent"])
        self.assertIn("pm8150l_s8", result["missing"])
        self.assertNotIn("unrelated", result["rails"])

    def test_invalid(self):
        rail = " pm8150_s6 1 1 0 920mV 0mA"
        for lines in ([], [rail, rail], ["   " + rail],
                      [" pm8150_s6 1 1 0 normal 920mV 0mA"]):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                inspect(lines)
