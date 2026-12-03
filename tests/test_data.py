"""Unit tests for the data build and page helpers (python3 -m unittest discover -s tests)."""

import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app", "national_curriculum")
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, APP)

import build_data as B  # noqa: E402
import nc_pages as P  # noqa: E402


class TestNotation(unittest.TestCase):
    def test_latex(self):
        cases = {
            r"\frac{1}{2}": "1/2",
            r"2\frac{1}{4} \div \frac{3}{8}": "2 1/4 ÷ 3/8",
            r"y=\frac{x-2}{3}": "y=(x-2)/3",
            r"A \times 10^n": "A × 10^n",
            r"27^{-2}\times9^{2}": "27^(-2)×9²",
            r"\frac{3}{\sqrt{5}}": "3/√5",
            r"\sqrt[3]{125}": "³√125",
            r"\vec{AB}= \begin{pmatrix}3 \\5 \end{pmatrix}": "AB= (3, 5)",
        }
        for src, want in cases.items():
            self.assertEqual(B.latex_to_text(src), want, src)

    def test_display_keeps_words(self):
        self.assertEqual(B.display("people’s “voice” – 1⁄2"), "people’s “voice” – 1⁄2")
        for ch in "’“”–—…":
            self.assertIn(ch, B.GLYPH_FALLBACKS)
        self.assertEqual(B.display("\U0001d465 + \U0001d466 = 10⁵, H₂O"), "x + y = 10⁵, H₂O")
        self.assertEqual((B.GLYPH_FALLBACKS["⁵"], B.GLYPH_FALLBACKS["₂"]), ("^5", "2"))
        self.assertEqual(B.display("line one \n\n  line   two"), "line one\nline two")
        self.assertEqual(B.display("crème brûlée, /ʃ/"), "crème brûlée, /ʃ/")   # accents and IPA kept

    def test_compose_stem(self):
        self.assertEqual(B.compose_stem(None, ["to", "about"]), "Pupils should be taught to/about...")
        self.assertEqual(B.compose_stem(None, [None]), None)
        self.assertEqual(B.compose_stem("Curriculum content:", [None]), "Curriculum content:")


class TestPages(unittest.TestCase):
    def test_statement(self):
        self.assertEqual(P._statement("Pupils should be taught to/about...", "use maps", "to"),
                         "Pupils should be taught to use maps")
        self.assertEqual(P._statement("Pupils should be taught about...", "rivers", "about"),
                         "Pupils should be taught about rivers")
        self.assertEqual(P._statement("Curriculum content:", "how to ask for help", ""), "how to ask for help")


class TestBundledData(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(APP, "data", "index.json")) as f:
            self.index = json.load(f)

    def test_index(self):
        self.assertEqual(len(self.index["subjects"]), 17)
        self.assertIn("Open Government Licence v3.0", self.index["attribution"])
        for s in self.index["subjects"]:
            self.assertTrue(os.path.exists(os.path.join(APP, "data", s["slug"] + ".json")), s["slug"])

    def test_no_latex_left(self):
        for s in self.index["subjects"]:
            with open(os.path.join(APP, "data", s["slug"] + ".json"), encoding="utf-8") as f:
                blob = f.read()
            self.assertNotIn("$$", blob, s["slug"])
            self.assertIsNone(re.search(r"\\\\(frac|sqrt|times|div|begin)", blob), s["slug"])


class TestMicroPythonSubset(unittest.TestCase):
    BANNED = [r"\.title\(", r"\.casefold\(", r"\.zfill\(", r"\.capitalize\(", r"random\.shuffle",
              r"import (re|typing|dataclasses|urllib|requests|unicodedata)\b", r":=",
              r"\.removeprefix\(", r"\.removesuffix\(", r"\bf\"", r"\bf'"]

    def test_app_sources(self):
        for name in os.listdir(APP):
            if name.endswith(".py"):
                with open(os.path.join(APP, name)) as f:
                    src = "\n".join(line.split("#", 1)[0] for line in f)
                for pat in self.BANNED:
                    self.assertIsNone(re.search(pat, src), "%s uses %s" % (name, pat))


if __name__ == "__main__":
    unittest.main()
