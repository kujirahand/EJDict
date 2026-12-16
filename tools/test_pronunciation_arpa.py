# -*- coding: utf-8 -*-
"""pronunciation.py の arpa_error のテスト (#97)。

英音側では EA・IA・UA を書いたとおりに使う (PRONUNCIATION.md 4.1:
「英の側の母音は規則を使わず、書いたとおりにする: EA・IA・UA は eə・ɪə・ʊə」)。
そのため英音側の EA・IA は、後に R と母音が続かなくても誤りではない。
米音側の EA・IA は従来どおり、後に R と母音が続くときだけ使える。
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "text-fixes", "scripts"))

import pronunciation  # noqa: E402


class TestArpaErrorUk(unittest.TestCase):
    def test_uk_ea_ia_alone_are_valid(self):
        # here の英音 hɪə / heə のような、英音側だけの EA・IA
        self.assertEqual("", pronunciation.arpa_error("HH {IH1 R|IA1}"))
        self.assertEqual("", pronunciation.arpa_error("HH {EH1 R|EA1}"))

    def test_uk_ua_alone_is_valid(self):
        self.assertEqual("", pronunciation.arpa_error("HH {UH1 R|UA1}"))

    def test_us_ea_ia_need_r_and_vowel(self):
        self.assertNotEqual("", pronunciation.arpa_error("HH IA1"))
        self.assertNotEqual("", pronunciation.arpa_error("HH EA1"))
        self.assertEqual("", pronunciation.arpa_error("HH EA1 R AH0"))
        self.assertEqual("", pronunciation.arpa_error("S IA1 R AH0 S"))

    def test_unknown_symbol_is_error(self):
        self.assertNotEqual("", pronunciation.arpa_error("HH XX1"))


if __name__ == "__main__":
    unittest.main()
