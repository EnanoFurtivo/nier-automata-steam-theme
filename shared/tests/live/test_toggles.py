"""On/off toggles, option A (U12): a 68 x 30 rectangular rail with a 2px border in the row's
text colour and an 18 x 18 square block inset 4px inside the border. Off = paper rail with an
ink block on the left; on = ink rail with a paper block on the right (colours inverted). On a
focused row the ink and the paper swap: cream frame on the ink bar.
Steam's toggle (`gamepaddialog_Toggle`) is the only family: Big Picture settings, the quick
access menu and Decky's own panels all render it. The tests only read toggle states and move
the focus up/down; they never press A on a toggle, and check that no setting changed."""
import json
import re
import tempfile
import time
from pathlib import Path

from shared.dev.tools import crawl, names, png, steam
from shared.tests.live.base import restore_home, token
from shared.tests.live.test_screens import ScreenCase

INK = "#4a4740"
PAPER = token("paper")       # --nier-paper: the rail of a resting row (the row strip is translucent)
PAPER_HI = token("paper-hi")    # cream: text and frame on the focused ink bar
RAIL = (68, 30)
KNOB = 18
BORDER = 2
INSET = BORDER + 4      # block offset from the rail's outer edge
EPS = 0.1               # px; Chromium snaps boxes to device pixels

SEL = {k: json.dumps(names.selector(f".gamepaddialog_{k}"))
       for k in ("Toggle", "ToggleRail", "ToggleSwitch", "On")}

MEASURE_JS = """(() => {
  const focusEl = document.querySelector('.gpfocus');
  return [...document.querySelectorAll(%(Toggle)s)].map(t => {
    const rail = t.querySelector(%(ToggleRail)s), sw = t.querySelector(%(ToggleSwitch)s);
    const rr = rail.getBoundingClientRect(), sr = sw.getBoundingClientRect();
    if (rr.width < 2 || rr.height < 2 || !t.checkVisibility()) return null;
    const rc = getComputedStyle(rail), sc = getComputedStyle(sw), tc = getComputedStyle(t);
    const sides = ['top', 'right', 'bottom', 'left'].map(s =>
      [rc.getPropertyValue('border-' + s + '-width'), rc.getPropertyValue('border-' + s + '-style'),
       rc.getPropertyValue('border-' + s + '-color')]);
    return {on: t.matches(%(On)s), checked: t.getAttribute('aria-checked') === 'true',
            focused: !!focusEl && (focusEl === t || focusEl.contains(t) || t.contains(focusEl)),
            color: tc.color, outline: tc.outlineStyle,
            rail: {w: rr.width, h: rr.height, left: rr.left, top: rr.top, bg: rc.backgroundColor,
                   radius: rc.borderTopLeftRadius, sides, before: getComputedStyle(rail, '::before').content},
            knob: {w: sr.width, h: sr.height, left: sr.left, top: sr.top, bg: sc.backgroundColor,
                   radius: sc.borderTopLeftRadius, border: sc.borderTopStyle,
                   fromLeft: sr.left - rr.left, fromRight: rr.right - sr.right,
                   fromTop: sr.top - rr.top, fromBottom: rr.bottom - sr.bottom}};
  }).filter(Boolean);
})()""" % SEL


def rgb(s):
    return tuple(int(v) for v in re.match(r"rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)", s).groups())


class ToggleChecks:
    """Shared checks; subclasses open a surface."""

    def open_surface(self):
        raise NotImplementedError

    def measure(self):
        return self.page.eval(MEASURE_JS)

    def setUp(self):
        self.page = self.open_surface()
        steam.wait_for(self.page, f"document.querySelectorAll({SEL['Toggle']}).length > 0")
        time.sleep(0.5)
        self.state0 = self.page.eval(crawl.STATE_JS)
        rest = [t for t in self.measure() if not t["focused"]]
        self.on = next((t for t in rest if t["on"]), None)
        self.off = next((t for t in rest if not t["on"]), None)
        if self.on is None or self.off is None:
            # the user's real settings decide which states exist; never flip one to get both.
            # tearDown does not run after a skip in setUp: leave Steam home here
            restore_home(self.bp)
            self.skipTest("esta pantalla no tiene un interruptor de cada estado")
        self.assertTrue(self.on["checked"])
        self.assertFalse(self.off["checked"])

    def tearDown(self):
        try:
            self.assertEqual(self.page.eval(crawl.STATE_JS), self.state0,
                             "cambió el valor de algún control durante el test")
        finally:
            super().tearDown()

    def test_sizes_option_a(self):
        for state, t in (("on", self.on), ("off", self.off)):
            self.assertAlmostEqual(t["rail"]["w"], RAIL[0], delta=EPS, msg=f"riel {state}")
            self.assertAlmostEqual(t["rail"]["h"], RAIL[1], delta=EPS, msg=f"riel {state}")
            self.assertAlmostEqual(t["knob"]["w"], KNOB, delta=EPS, msg=f"bloque {state}")
            self.assertAlmostEqual(t["knob"]["h"], KNOB, delta=EPS, msg=f"bloque {state}")
            self.assertEqual(t["rail"]["radius"], "0px")
            self.assertEqual(t["knob"]["radius"], "0px")
            self.assertEqual(t["rail"]["before"], "none", "relleno propio de Steam en el riel")

    def test_rail_frame_same_in_both_states(self):
        for t in (self.on, self.off):
            sides = t["rail"]["sides"]
            self.assertEqual({s[1] for s in sides}, {"solid"})
            self.assertEqual(len({tuple(s) for s in sides}), 1, f"lados distintos: {sides}")
            # 2 CSS px snap to whole device pixels (1.95 at 2.56 dppx)
            self.assertAlmostEqual(float(sides[0][0][:-2]), BORDER, delta=0.1,
                                   msg=f"{t} dpr={self.page.eval('devicePixelRatio')} "
                                       f"ruta={self.page.eval('location.href')}")
            self.assertEqual(rgb(sides[0][2]), rgb(t["color"]), "el borde no es del color del texto")
            self.assertColorClose(sides[0][2], INK)
        self.assertEqual(self.on["rail"]["sides"], self.off["rail"]["sides"])

    def test_colours_inverted(self):
        self.assertColorClose(self.off["rail"]["bg"], PAPER)
        self.assertColorClose(self.off["knob"]["bg"], INK)
        self.assertColorClose(self.on["rail"]["bg"], INK)
        self.assertColorClose(self.on["knob"]["bg"], PAPER)
        self.assertEqual(self.on["knob"]["border"], "none")
        self.assertEqual(self.off["knob"]["border"], "none")

    def test_knob_position_mirrored(self):
        off, on = self.off["knob"], self.on["knob"]
        self.assertAlmostEqual(off["fromLeft"], INSET, delta=EPS)
        self.assertAlmostEqual(on["fromRight"], INSET, delta=EPS)
        for k in (off, on):
            self.assertAlmostEqual(k["fromTop"], INSET, delta=EPS)
            self.assertAlmostEqual(k["fromBottom"], INSET, delta=EPS)
        self.assertAlmostEqual(off["fromRight"], on["fromLeft"], delta=EPS)

    def walk_focus(self):
        """Move the focus down (then up) the rows until a focused toggle of each state is seen."""
        seen = {}
        self.page.key("right")
        time.sleep(0.4)
        for key in ("down", "up"):
            for _ in range(14):
                for t in self.measure():
                    if t["focused"]:
                        seen.setdefault(t["on"], t)
                if len(seen) == 2:
                    return seen
                self.page.key(key)
                time.sleep(0.4)
        return seen

    def test_focused_row_inverts(self):
        seen = self.walk_focus()
        if set(seen) != {True, False}:
            self.skipTest("no se pudo enfocar un interruptor de cada estado")
        for state, t in seen.items():
            self.assertColorClose(t["color"], PAPER_HI)
            self.assertColorClose(t["rail"]["sides"][0][2], PAPER_HI)
            self.assertEqual(t["outline"], "none", "marco de foco extra en el interruptor (U16)")
            # focus changes colours only: same boxes as the resting toggles
            rest = self.on if state else self.off
            for part in ("rail", "knob"):
                for key in ("w", "h"):
                    self.assertAlmostEqual(t[part][key], rest[part][key], delta=EPS)
        self.assertColorClose(seen[True]["rail"]["bg"], PAPER_HI)
        self.assertColorClose(seen[True]["knob"]["bg"], INK)
        self.assertColorClose(seen[False]["rail"]["bg"], INK)
        self.assertColorClose(seen[False]["knob"]["bg"], PAPER_HI)


class BigPictureToggleTest(ToggleChecks, ScreenCase):
    def open_surface(self):
        steam.navigate("/settings/display")
        time.sleep(2)
        return self.bp

    def test_pixels_match_in_4k(self):
        """In a real 4K screenshot the two toggles have a full frame, and the inside of the off
        toggle mirrored left-right is the on toggle with ink and paper swapped."""
        scale = self.page.eval("devicePixelRatio")  # Big Picture fills the screen from (0, 0)
        bottom = max(t["rail"]["top"] + t["rail"]["h"] for t in (self.on, self.off))
        with tempfile.TemporaryDirectory() as tmp:
            shot = str(Path(tmp) / "toggles.png")
            steam.gamescope_shot(shot)
            _, _, ch, rows = png.read(shot, max_rows=int(bottom * scale) + 8)

        def ink(x, y):
            i = x * ch
            return sum(rows[y][i:i + 3]) / 3 < 140

        def mask(t):
            """Ink mask of the rail box (origin snapped to the best of +-1 device px)."""
            x0, y0 = round(t["rail"]["left"] * scale), round(t["rail"]["top"] * scale)
            w, h = round(RAIL[0] * scale), round(RAIL[1] * scale)
            best = None
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    m = [[ink(x0 + dx + x, y0 + dy + y) for x in range(w)] for y in range(h)]
                    frame = sum(m[1][x] and m[h - 2][x] for x in range(4, w - 4)) / (w - 8)
                    if best is None or frame > best[0]:
                        best = (frame, m)
            return best

        (f_on, m_on), (f_off, m_off) = mask(self.on), mask(self.off)
        self.assertGreaterEqual(f_on, 0.97, "el marco del riel encendido se corta")
        self.assertGreaterEqual(f_off, 0.97, "el marco del riel apagado se corta")
        h, w = len(m_on), len(m_on[0])
        bw = round(BORDER * scale) + 1
        inner = [(x, y) for y in range(bw, h - bw) for x in range(bw, w - bw)]
        inverse = sum(m_on[y][x] != m_off[y][w - 1 - x] for x, y in inner) / len(inner)
        self.assertGreaterEqual(inverse, 0.97, "el interior no es el inverso espejado")


class QuickAccessToggleTest(ToggleChecks, ScreenCase):
    def open_surface(self):
        return self.qam_tab(2)  # Configuraciones rápidas
