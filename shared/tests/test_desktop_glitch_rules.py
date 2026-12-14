"""Offline: where the desktop theme's CSS (desktop/css) runs the glitch. The tear never runs on
the element that holds :hover, and no glitch runs on the mouse alone (see
shared/tests/live/desktop/glitch_rules.py; the live suite runs the same check on the
stylesheets Steam loaded).

KNOWN lists findings already reported to the desktop theme's author, so this test fails only on
new ones; `test_known_still_present` skips, naming the entries to delete, once they are fixed."""
import unittest

from shared.tests.helpers import DESKTOP
from shared.tests.live.desktop import glitch_rules

CSS = sorted((DESKTOP / "css").rglob("*.css"))

# substrings of problems reported 2026-12-13 and pending in the desktop theme; matched in any
# file, since the store CSS moves to desktop/css/store/
KNOWN = (
    ".appactionbutton_PlayButton:hover .appactionbutton_ButtonText",   # dev-desktop
    ":is(.tab_item, .tab_row_item, .search_result_row):hover",          # dev-store-desktop
)


def findings():
    out = []
    for f in CSS:
        for p in glitch_rules.problems(glitch_rules.glitch_selectors(f.read_text(encoding="utf-8"))):
            out.append((f.relative_to(DESKTOP).as_posix(), p))
    return out


class DesktopGlitchRulesTest(unittest.TestCase):
    def test_parser_sees_the_rules(self):
        sels = [s for f in CSS for s in glitch_rules.glitch_selectors(f.read_text(encoding="utf-8"))]
        self.assertGreater(len(sels), 0, "ninguna regla de desktop/css corre el glitch")

    def test_no_new_findings(self):
        new = [f"{name}: {p}" for name, p in findings() if not any(k in p for k in KNOWN)]
        self.assertEqual(new, [])

    def test_known_still_present(self):
        found = findings()
        fixed = [k for k in KNOWN if not any(k in p for _, p in found)]
        if fixed:
            self.skipTest(f"ya corregidos, sacarlos de KNOWN: {fixed}")

    def test_analyser(self):
        def p(sel, tear=True):
            return glitch_rules.problems([(sel, tear)])
        self.assertEqual(p(".row:hover .label, .row.gpfocus .label"), [])
        self.assertEqual(p(".row:is(:hover, .x_Selected) > .label"), [])
        self.assertEqual(p(".row:is(:hover, :focus-visible)::before"), [])
        self.assertEqual(p(".row:is(:hover, .gpfocus)", tear=False), [])        # colour split only
        self.assertEqual(len(p(".row:hover, .row:focus-visible")), 1)          # subject holds :hover
        self.assertEqual(len(p(".btn:hover .label")), 1)                        # mouse only
        self.assertEqual(len(p(":is(.a:hover, .b.gpfocus)")), 1)
        self.assertEqual(glitch_rules.subject(".a:is(.b .c, .d) > .e:hover"), ".e:hover")
        rules = glitch_rules.glitch_selectors(
            ".a:hover .b { animation: var(--nier-glitch) 1s, var(--nier-glitch-text) 1s; }"
            "@media (x) { .c { animation: var(--nier-glitch-text) 1s; } }"
            "@keyframes nier-glitch { 0% { clip-path: none; } }")
        self.assertEqual(rules, [(".a:hover .b", True), (".c", False)])


if __name__ == "__main__":
    unittest.main()
