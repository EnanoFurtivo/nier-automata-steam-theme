"""Glitch al enfocar: fast (<= 160 ms), at least 8 steps, one shared duration (offline, from bigpicture/dev/src)."""
import re
import unittest
from pathlib import Path

from shared.tests.helpers import THEME

SRC = Path(THEME) / "dev" / "src"


def keyframes(css, name):
    m = re.search(r"@keyframes\s+" + name + r"\s*\{(.*?)\n\}", css, re.S)
    return m.group(1) if m else ""


class GlitchTests(unittest.TestCase):
    def setUp(self):
        self.base = (SRC / "base.css").read_text(encoding="utf-8")

    def test_duration_is_fast(self):
        m = re.search(r"--nier-glitch-time:\s*(\d+)ms", self.base)
        self.assertIsNotNone(m)
        self.assertLessEqual(int(m.group(1)), 160)

    def test_tear_has_eight_steps_with_clip_and_shift(self):
        body = keyframes(self.base, "nier-glitch")
        self.assertGreaterEqual(len(re.findall(r"\d+%\s*\{", body)), 8)
        self.assertIn("clip-path", body)
        self.assertIn("translate", body)
        # the strip left of the box keeps the outside cursor visible during every cut
        for cut in re.findall(r"clip-path:\s*(polygon\([^)]*\))", body):
            self.assertIn("-64px 0", cut)
        self.assertRegex(body, r"100%\s*\{\s*clip-path:\s*none;\s*translate:\s*0 0;")

    def test_colour_split_ends_clean(self):
        body = keyframes(self.base, "nier-glitch-text")
        self.assertIn("text-shadow", body)
        self.assertRegex(body, r"100%\s*\{\s*text-shadow:\s*none;")

    def test_every_use_shares_the_duration(self):
        for f in SRC.rglob("*.css"):
            for line in f.read_text(encoding="utf-8").splitlines():
                if re.search(r"animation:\s*var\(--nier-glitch", line):
                    self.assertIn("var(--nier-glitch-time) steps(1, end) 1", line, f"{f.name}: {line.strip()}")


if __name__ == "__main__":
    unittest.main()
