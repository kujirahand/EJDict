# -*- coding: utf-8 -*-
"""arpabet.py の CLI が、不正な ARPAbet でトレースバックではなく
分かりやすいエラーを出すことのテスト (#93)。"""
import os
import subprocess
import sys
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "text-fixes", "scripts", "arpabet.py")


def run_arpa(arg):
    return subprocess.run([sys.executable, SCRIPT, "arpa", arg],
                          capture_output=True, text=True)


class TestArpabetCliError(unittest.TestCase):
    def test_unknown_phoneme(self):
        r = run_arpa("HH XX1")
        self.assertNotEqual(0, r.returncode)
        self.assertIn("XX", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_missing_stress(self):
        r = run_arpa("K AE")
        self.assertNotEqual(0, r.returncode)
        self.assertIn("AE", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_bad_stress_number(self):
        r = run_arpa("HH AA3")
        self.assertNotEqual(0, r.returncode)
        self.assertNotIn("Traceback", r.stderr)

    def test_valid_input(self):
        r = run_arpa("R EH1 K ER0 D")
        self.assertEqual(0, r.returncode)
        self.assertIn("米音", r.stdout)


if __name__ == "__main__":
    unittest.main()
