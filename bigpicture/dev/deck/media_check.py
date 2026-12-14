"""The Deck lane's @media queries (bigpicture/dev/src/deck/*.css) against the windows measured
on the Steam Deck and on the living-room TV.

Steam draws Big Picture, Quick Access, the main menu and the toasts in separate windows of
different sizes, and the side windows are as short as the Deck's own: the TV's Quick Access
is 855x697 and its toasts 321x81. So the Deck's rules ask about the screen the window is on
(device-height, device-aspect-ratio: screen.width/height), and every window on one screen
decides alike. The checks:
- no Deck rule reaches a TV window, at 4K or at the other outputs below, nor a toast window;
- on the Deck, every window but the toasts gets the compact chrome and the 16:10 layers;
- a short 16:9 screen gets the compact chrome but never the 16:10 layer sizes;
- every window of one screen (but the toasts) matches the same blocks;
- every block reaches some window.

Run from the repo root: python3 bigpicture/dev/deck/media_check.py (the offline suite runs it
through shared/tests/test_deck_media.py).
"""
import re
import sys
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DECK_SRC = ROOT / "bigpicture" / "dev" / "src" / "deck"
sys.path.insert(0, str(ROOT))
from shared.tests.test_deck_scope import _strip_comments  # noqa: E402

# --- the windows -------------------------------------------------------------------------
# (case, window, width, height, screen width, screen height): CSS px as the window reports
# them (innerWidth/innerHeight, screen.width/height). A case is one screen: its windows sit
# on it together.
WINDOWS = (
    # the Deck, stable client, "Automatically Scale User Interface" on (dpr 1.5): test-deck's
    # metrics.json (deck-dev/deck/)
    ("deck", "bigpicture", 854, 534, 853, 533),
    ("deck", "mainmenu", 372, 534, 853, 533),
    ("deck", "quickaccess", 854, 410, 853, 533),           # under the Deck's chrome
    ("deck", "quickaccess-tv-chrome", 854, 386, 853, 533),  # under the TV's (without deck.css)
    ("deck", "toasts", 320, 80, 853, 533),
    # over a game the window is screen tall, as on the TV (not measured: no game is run on
    # the Deck)
    ("deck", "quickaccess-in-game", 854, 534, 853, 533),
    # the TV at 4K (dpr 2.56): test-living's metrics.json (deck-dev/tv/), main 1332ef7
    ("tv-4k", "bigpicture", 1500, 844, 1500, 843),
    ("tv-4k", "mainmenu", 373, 845, 1500, 843),
    ("tv-4k", "quickaccess", 855, 697, 1500, 843),
    ("tv-4k", "quickaccess-in-game", 855, 845, 1500, 843),
    ("tv-4k", "toasts", 321, 81, 1500, 843),
    # not measured: a 1080p output (a 1080p TV, a Sunshine stream at 1080p) with the automatic
    # scale keeping Big Picture 1500px wide (dpr 1.28): the same CSS sizes
    ("tv-1080p", "bigpicture", 1500, 844, 1500, 843),
    ("tv-1080p", "mainmenu", 373, 845, 1500, 843),
    ("tv-1080p", "quickaccess", 855, 697, 1500, 843),
    ("tv-1080p", "toasts", 321, 81, 1500, 843),
    # not measured: a 720p output (a Sunshine stream at 720p) at dpr 1. Quick Access is
    # 720 - 148 tall: under 600px while Big Picture is not, which is why the queries ask
    # about the screen, not the window (they would have split the two windows' chrome)
    ("tv-720p", "bigpicture", 1280, 720, 1280, 720),
    ("tv-720p", "mainmenu", 373, 720, 1280, 720),
    ("tv-720p", "quickaccess", 855, 572, 1280, 720),
    ("tv-720p", "toasts", 321, 81, 1280, 720),
    # a game at a low resolution on the 4K TV: Steam draws the menu at half size, 750x423,
    # and mainmenu.css zooms it back to the TV's layout (mainmenu.css, max-height 470px). The
    # screen as the 4K one or as the half-size window (not measured)
    ("tv-low-res-game", "mainmenu", 750, 423, 1500, 843),
    ("tv-low-res-game-small-screen", "mainmenu", 750, 423, 750, 422),
    # not measured: a short 16:9 screen (1000x563, a 720p output at dpr 1.28). Its windows
    # need the compact chrome as the Deck's do (the TV's eight menu bars did not fit), but
    # its layers stay 16:9
    ("short-16x9", "bigpicture", 1000, 563, 1000, 563),
    ("short-16x9", "mainmenu", 373, 563, 1000, 563),
    ("short-16x9", "quickaccess", 855, 439, 1000, 563),
    ("short-16x9", "toasts", 321, 81, 1000, 563),
)
# what each case gets: (the compact chrome, the 16:10 layer sizes), toasts aside
EXPECTED = {
    "deck": (True, True),
    "tv-4k": (False, False),
    "tv-1080p": (False, False),
    "tv-720p": (False, False),
    "tv-low-res-game": (False, False),
    "tv-low-res-game-small-screen": (False, False),
    "short-16x9": (True, False),
}
# a block sizes the page's layers for the screen's shape when its rules say so
SHAPE = re.compile(r"16\s*/\s*10|--nier-qam-screen-w|--nier-screen\b")


# --- media queries -------------------------------------------------------------------------
FEATURE = re.compile(r"^\(\s*(min-|max-)?([a-z-]+)\s*:\s*([^)]+?)\s*\)$")
LENGTHS = {"width": 0, "height": 1, "device-width": 2, "device-height": 3}
RATIOS = {"aspect-ratio": (0, 1), "device-aspect-ratio": (2, 3)}


def _value(feature, text):
    if feature in LENGTHS:
        m = re.fullmatch(r"(\d+(?:\.\d+)?)px", text)
        if not m:
            raise ValueError(f"{feature}: only px lengths are understood, not {text!r}")
        return Fraction(m.group(1))
    m = re.fullmatch(r"(\d+)\s*/\s*(\d+)", text)
    if not m:
        raise ValueError(f"{feature}: only a/b ratios are understood, not {text!r}")
    return Fraction(int(m.group(1)), int(m.group(2)))


def matches(query, w, h, sw, sh):
    """Whether a media query list matches a window of w x h on a screen of sw x sh (CSS px).
    Understands (min-/max-)width, height, device-width, device-height, aspect-ratio and
    device-aspect-ratio joined by `and`, and lists joined by commas; anything else raises."""
    sizes = (w, h, sw, sh)
    for branch in query.split(","):
        parts = [p.strip() for p in re.split(r"\band\b", branch.strip())]
        ok = True
        for part in parts:
            m = FEATURE.match(part)
            if not m:
                raise ValueError(f"not understood: {part!r} (teach media_check.py)")
            prefix, feature, text = m.groups()
            if feature in LENGTHS:
                actual = Fraction(sizes[LENGTHS[feature]])
            elif feature in RATIOS:
                a, b = RATIOS[feature]
                actual = Fraction(sizes[a], sizes[b])
            else:
                raise ValueError(f"not understood: {feature!r} (teach media_check.py)")
            want = _value(feature, text)
            if prefix == "min-":
                ok &= actual >= want
            elif prefix == "max-":
                ok &= actual <= want
            else:
                ok &= actual == want
        if ok:
            return True
    return False


def media_blocks(css):
    """The top-level @media blocks of `css` as (query, body) pairs, comments stripped."""
    css = _strip_comments(css)
    out, i = [], 0
    while True:
        i = css.find("@media", i)
        if i < 0:
            return out
        start = css.index("{", i)
        depth, j = 0, start
        while True:
            if css[j] == "{":
                depth += 1
            elif css[j] == "}":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        query = " ".join(css[i + len("@media"):start].split())
        out.append((query, css[start + 1:j]))
        i = j + 1


def deck_blocks():
    """(file, query, shapes the layers) for every @media block of the Deck's CSS."""
    found = []
    for path in sorted(DECK_SRC.rglob("*.css")):
        for query, body in media_blocks(path.read_text(encoding="utf-8")):
            found.append((path.relative_to(ROOT).as_posix(), query, bool(SHAPE.search(body))))
    return found


# --- tests -----------------------------------------------------------------------------------
class MatchesTest(unittest.TestCase):
    """The evaluator itself, on made-up queries."""

    def test_cases(self):
        deck = (854, 534, 853, 533)
        tv = (1500, 844, 1500, 843)
        self.assertTrue(matches("(max-height: 600px)", *deck))
        self.assertFalse(matches("(max-height: 600px)", *tv))
        self.assertTrue(matches("(min-device-height: 471px) and (max-device-height: 600px)", *deck))
        self.assertFalse(matches("(min-device-height: 471px) and (max-device-height: 600px)", *tv))
        self.assertTrue(matches("(max-device-aspect-ratio: 17/10)", *deck))
        self.assertFalse(matches("(max-device-aspect-ratio: 17/10)", *tv))
        self.assertTrue(matches("(min-width: 2000px), (max-height: 600px)", *deck))
        self.assertTrue(matches("(height: 534px)", *deck))
        for bad in ("screen and (max-height: 600px)", "(hover: none)", "(max-height: 40em)",
                    "not all and (max-height: 600px)"):
            with self.assertRaises(ValueError, msg=bad):
                matches(bad, *deck)

    def test_blocks(self):
        css = ("/* @media (a) { */ .x { } @media (max-height: 1px) { .a { b: c } "
               "@media (min-width: 1px) { .d { e: f } } } @media (max-width: 2px) { .g { } }")
        self.assertEqual([q for q, _ in media_blocks(css)],
                         ["(max-height: 1px)", "(max-width: 2px)"])


class DeckMediaTest(unittest.TestCase):
    def setUp(self):
        self.blocks = deck_blocks()
        self.assertTrue(self.blocks, f"no @media block under {DECK_SRC}")

    def hits(self, w, h, sw, sh):
        return [(f, q, shape) for f, q, shape in self.blocks if matches(q, w, h, sw, sh)]

    def test_each_window_gets_what_its_screen_needs(self):
        problems = []
        for case, window, w, h, sw, sh in WINDOWS:
            hits = self.hits(w, h, sw, sh)
            if window == "toasts":
                want = (False, False)
            else:
                want = EXPECTED[case]
            got = (any(not shape for _, _, shape in hits), any(shape for _, _, shape in hits))
            if got != want:
                problems.append(f"{case}/{window} {w}x{h} on {sw}x{sh}: compact chrome, 16:10 "
                                f"layers = {got}, want {want}; blocks: "
                                + "; ".join(f"{f}: {q}" for f, q, _ in hits))
        self.assertEqual(problems, [])

    def test_windows_of_one_screen_decide_alike(self):
        problems = []
        for case in EXPECTED:
            seen = {}
            for c, window, w, h, sw, sh in WINDOWS:
                if c == case and window != "toasts":
                    seen[window] = self.hits(w, h, sw, sh)
            if len({tuple(v) for v in seen.values()}) > 1:
                problems.append(f"{case}: " + ", ".join(f"{k} {len(v)} blocks"
                                                         for k, v in seen.items()))
        self.assertEqual(problems, [])

    def test_every_block_reaches_a_window(self):
        dead = [f"{f}: {q}" for f, q, _ in self.blocks
                if not any(matches(q, w, h, sw, sh) for _, _, w, h, sw, sh in WINDOWS)]
        self.assertEqual(dead, [])


if __name__ == "__main__":
    unittest.main()
