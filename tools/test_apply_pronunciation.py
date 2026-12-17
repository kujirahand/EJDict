# -*- coding: utf-8 -*-
"""apply_pronunciation.py の verify_entry のテスト (#106)。

--verify は未適用の src だけでなく、発音【】が適用済みの src でも通らなければならない。
"""
import importlib.util
import os
import unittest

_PATH = os.path.join(os.path.dirname(__file__), "text-fixes", "scripts",
                     "apply_pronunciation.py")
_spec = importlib.util.spec_from_file_location("apply_pronunciation", _PATH)
ap = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ap)


def row(us, uk="", sense=None, spell=None):
    return {"us": us, "uk": uk, "sense": sense, "spell": spell}


class TestVerifyEntry(unittest.TestCase):
    def test_unapplied_body(self):
        body = "《名》リンゴ / 《名》林檎"
        rows = [row("ǽpl", sense=1)]
        self.assertTrue(ap.verify_entry(body, rows))

    def test_applied_body(self):
        body = "《名》リンゴ / 《名》林檎"
        rows = [row("ǽpl", sense=1)]
        applied, n = ap.apply_to_entry(body, rows)
        self.assertEqual(1, n)
        self.assertIn("【ǽpl】", applied)
        self.assertTrue(ap.verify_entry(applied, rows))

    def test_applied_body_us_uk_differ(self):
        body = "《動》尋ねる"
        rows = [row("ǽsk", "ɑ́ːsk")]
        applied, _ = ap.apply_to_entry(body, rows)
        self.assertEqual("《動》【ǽsk | 英ɑ́ːsk】尋ねる", applied)
        self.assertTrue(ap.verify_entry(body, rows))
        self.assertTrue(ap.verify_entry(applied, rows))

    def test_applied_body_with_spell_variants(self):
        body = "《副》後で"
        rows = [row("a", "b", spell="x"), row("c", "d", spell="y")]
        applied, _ = ap.apply_to_entry(body, rows)
        self.assertTrue(ap.verify_entry(body, rows))
        self.assertTrue(ap.verify_entry(applied, rows))

    def test_reference_sense_is_untouched(self):
        body = "=apple"
        rows = [row("ǽpl", sense=1)]
        self.assertEqual((body, 0), ap.apply_to_entry(body, rows))
        self.assertTrue(ap.verify_entry(body, rows))

    def test_verify_cli_on_applied_src(self):
        """main 経由の --verify が、適用済みの実 src でエラー 0 になること (#106)。"""
        import subprocess
        import sys
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        script = os.path.join(root, "tools", "text-fixes", "scripts",
                              "apply_pronunciation.py")
        out = subprocess.run([sys.executable, script, "--verify"],
                             capture_output=True, text=True, cwd=root)
        self.assertEqual(0, out.returncode, out.stderr)
        self.assertIn("エラー 0", out.stdout)


if __name__ == "__main__":
    unittest.main()
