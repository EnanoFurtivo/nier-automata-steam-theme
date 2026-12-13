"""On/off toggles: same rail frame and block size in both states, colours inverted between them:
off = empty rail with a solid ink block on the left, on = ink-filled rail with a hollow paper block
on the right (the theme's original "on" look). No pattern fill.
Steam's toggle (`gamepaddialog_Toggle`) is the only family: Big Picture settings, the quick access
menu and Decky's own panels all render it (Decky's ToggleField wraps Steam's component).
The tests only read toggle states; they never press A on a toggle."""
import json
import re
import tempfile
import time
from pathlib import Path

from dev.tools import names, png, steam
from tests.live.test_screens import ScreenCase

INK = "#4e4b42"
PAPER = "#d3cfb9"
PAPER_HI = "#dad4bb"
EPS = 0.05  # px; Chromium snaps these to device pixels, equal boxes stay equal

SEL = {k: json.dumps(names.selector(f".gamepaddialog_{k}"))
       for k in ("Toggle", "ToggleRail", "ToggleSwitch", "On")}

# Measurements of every visible toggle: state, focus, rail frame, block box and fill.
MEASURE_JS = """(() => {
  const side = (cs, s) => [cs.getPropertyValue('border-' + s + '-width'),
                           cs.getPropertyValue('border-' + s + '-style'),
                           cs.getPropertyValue('border-' + s + '-color')];
  const px = v => parseFloat(v) || 0;
  const focusEl = document.querySelector('.gpfocus');
  return [...document.querySelectorAll(%(Toggle)s)].map(t => {
    const rail = t.querySelector(%(ToggleRail)s), sw = t.querySelector(%(ToggleSwitch)s);
    const rr = rail.getBoundingClientRect(), sr = sw.getBoundingClientRect();
    if (rr.width < 2 || rr.height < 2) return null;
    const rc = getComputedStyle(rail), sc = getComputedStyle(sw), bc = getComputedStyle(rail, '::before');
    const tc = getComputedStyle(t);
    return {on: t.matches(%(On)s), checked: t.getAttribute('aria-checked') === 'true',
            focused: !!focusEl && (focusEl === t || focusEl.contains(t) || t.contains(focusEl)),
            color: tc.color,
            rail: {w: rr.width, h: rr.height, left: rr.left, top: rr.top, bg: rc.backgroundColor,
                   radius: rc.borderTopLeftRadius,
                   sides: ['top', 'right', 'bottom', 'left'].map(s => side(rc, s))},
            knob: {w: sr.width, h: sr.height, bg: sc.backgroundColor, clip: sc.backgroundClip,
                   sides: ['top', 'right', 'bottom', 'left'].map(s => side(sc, s)),
                   left: sr.left, top: sr.top, radius: sc.borderTopLeftRadius,
                   fromLeft: sr.left - rr.left, fromRight: rr.right - sr.right,
                   fromTop: sr.top - rr.top, fromBottom: rr.bottom - sr.bottom},
            fill: {w: px(bc.width), bg: bc.backgroundColor, image: bc.backgroundImage}};
  }).filter(Boolean);
})()""" % SEL


def rgb(s):
    return tuple(int(v) for v in re.match(r"rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)", s).groups())


def alpha(s):
    m = re.match(r"rgba\(.*,\s*([\d.]+)\)", s)
    return float(m.group(1)) if m else 1.0


class Pixels:
    """Ink / paper view of a screenshot (ink is darker than the middle of ink and paper)."""
    CUT = 145

    def __init__(self, rows, channels):
        self.rows, self.ch = rows, channels
        self.width = len(rows[0]) // channels

    def ink(self, x, y):
        if not (0 <= y < len(self.rows) and 0 <= x < self.width):
            return False
        i = x * self.ch
        r = self.rows[y]
        return (r[i] + r[i + 1] + r[i + 2]) / 3 < self.CUT

    def fraction(self, x0, y0, x1, y1):
        """Ink share of the pixels in [x0, x1) x [y0, y1)."""
        pts = [self.ink(x, y) for y in range(y0, y1) for x in range(x0, x1)]
        return sum(pts) / len(pts) if pts else 0.0

    def measure_toggle(self, t, scale, ox, oy):
        """Measurements at the best of the 3x3 origins around (ox, oy): Chromium snaps each box
        to device pixels on its own, so a fractional CSS position can land one pixel off."""
        tries = [self._measure(t, scale, ox + dx, oy + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
        return max(tries, key=lambda m: m["frame_score"])

    def _measure(self, t, scale, ox, oy):
        rail, knob = t["rail"], t["knob"]
        x0, y0 = ox + round(rail["left"] * scale), oy + round(rail["top"] * scale)
        w, h = round(rail["w"] * scale), round(rail["h"] * scale)
        x1, y1 = x0 + w, y0 + h
        # frame: a band 1..2 px inside each outer edge (the rail border is ~3 device px)
        frame = tuple(round(f, 3) for f in (
            self.fraction(x0 + 4, y0 + 1, x1 - 4, y0 + 3), self.fraction(x0 + 4, y1 - 3, x1 - 4, y1 - 1),
            self.fraction(x0 + 1, y0 + 4, x0 + 3, y1 - 4), self.fraction(x1 - 3, y0 + 4, x1 - 1, y1 - 4)))
        outside = self.fraction(x0 + 4, y0 - 3, x1 - 4, y0 - 1)
        score = min(frame) - outside
        kx0, ky0 = ox + round(knob["left"] * scale), oy + round(knob["top"] * scale)
        kw, kh = round(knob["w"] * scale), round(knob["h"] * scale)
        kx1, ky1 = kx0 + kw, ky0 + kh
        ring = min(self.fraction(kx0 + 1, ky0 + 1, kx1 - 1, ky0 + 4), self.fraction(kx0 + 1, ky1 - 4, kx1 - 1, ky1 - 1),
                   self.fraction(kx0 + 1, ky0 + 1, kx0 + 4, ky1 - 1), self.fraction(kx1 - 4, ky0 + 1, kx1 - 1, ky1 - 1))
        inner = self.fraction(kx0 + 11, ky0 + 11, kx1 - 11, ky1 - 11)
        # the rail beyond the block: right of it when the block is on the left, left of it otherwise
        if kx0 - x0 < x1 - kx1:
            rest = self.fraction(kx1 + 4, y0 + 5, x1 - 5, y1 - 5)
        else:
            rest = self.fraction(x0 + 5, y0 + 5, kx0 - 4, y1 - 5)
        xs = [x for x in range(x0 - 6, x1 + 6) for y in (y0 + h // 2,) if self.ink(x, y)]
        ys = [y for y in range(y0 - 6, y1 + 6) for x in (x0 + 1,) if self.ink(x, y)]
        bbox = (max(xs) - min(xs) + 1, max(ys) - min(ys) + 1) if xs and ys else (0, 0)
        return {"frame": frame, "frame_score": score, "knob_ring": ring, "knob_inner_ink": inner,
                "rest_ink": rest, "bbox": bbox}


class ToggleChecks:
    """Shared checks; subclasses open a surface and say how to walk its rows."""
    enter_keys = ()

    def open_surface(self):
        raise NotImplementedError

    def measure(self):
        return self.page.eval(MEASURE_JS)

    def setUp(self):
        self.page = self.open_surface()
        steam.wait_for(self.page, f"document.querySelectorAll({SEL['Toggle']}).length > 0")
        time.sleep(0.5)
        rest = [t for t in self.measure() if not t["focused"]]
        self.on = next((t for t in rest if t["on"]), None)
        self.off = next((t for t in rest if not t["on"]), None)
        self.assertIsNotNone(self.on, "ningún interruptor encendido en esta pantalla")
        self.assertIsNotNone(self.off, "ningún interruptor apagado en esta pantalla")
        self.assertEqual(self.on["checked"], True)
        self.assertEqual(self.off["checked"], False)

    def test_rail_same_box_on_and_off(self):
        on, off = self.on["rail"], self.off["rail"]
        self.assertAlmostEqual(on["w"], off["w"], delta=EPS)
        self.assertAlmostEqual(on["h"], off["h"], delta=EPS)
        for rail in (on, off):
            widths = {float(s[0][:-2]) for s in rail["sides"]}
            self.assertEqual(len(widths), 1, f"lados con grosor distinto: {rail['sides']}")
            self.assertGreater(widths.pop(), 0)
            self.assertEqual({s[1] for s in rail["sides"]}, {"solid"})
            self.assertEqual(len({s[2] for s in rail["sides"]}), 1, f"colores distintos: {rail['sides']}")
            self.assertColorClose(rail["sides"][0][2], INK)
        self.assertEqual(on["sides"], off["sides"])

    def test_knob_identical(self):
        on, off = self.on["knob"], self.off["knob"]
        self.assertAlmostEqual(on["w"], off["w"], delta=EPS)
        self.assertAlmostEqual(on["h"], off["h"], delta=EPS)
        for state, t in (("on", self.on), ("off", self.off)):
            sides = t["knob"]["sides"]
            self.assertEqual(len({tuple(s) for s in sides}), 1, f"bordes distintos en {state}")
            self.assertEqual(rgb(sides[0][2]), rgb(t["color"]), f"borde del bloque {state} no es del color del texto")
        self.assertEqual(on["sides"], off["sides"])
        # inverted colours: solid ink when off, hollow (row background) when on
        self.assertColorClose(off["bg"], INK)
        self.assertColorClose(on["bg"], PAPER)

    def test_knob_position(self):
        self.assertAlmostEqual(self.off["knob"]["fromLeft"], 0, delta=1)
        self.assertGreater(self.off["knob"]["fromRight"], 10)
        self.assertAlmostEqual(self.on["knob"]["fromRight"], 0, delta=1)
        self.assertGreater(self.on["knob"]["fromLeft"], 10)

    def test_fill_only_when_on(self):
        off, on = self.off["fill"], self.on["fill"]
        self.assertLess(off["w"], 0.5, off)
        self.assertGreater(on["w"], self.on["rail"]["w"] * 0.8, "el relleno no cubre el riel")
        self.assertColorClose(on["bg"], INK)
        self.assertEqual(on["image"], "none")

    def test_geometry_identical_to_a_tenth_of_a_pixel(self):
        on, off = self.on, self.off
        for key in ("w", "h"):
            self.assertAlmostEqual(on["rail"][key], off["rail"][key], delta=0.1, msg=f"riel {key}")
            self.assertAlmostEqual(on["knob"][key], off["knob"][key], delta=0.1, msg=f"bloque {key}")
        self.assertEqual(on["rail"]["radius"], off["rail"]["radius"])
        self.assertEqual(on["knob"]["radius"], off["knob"]["radius"])
        self.assertEqual(on["rail"]["sides"], off["rail"]["sides"])
        # the block's insets are mirrored: off sits on the left edge, on sits on the right edge
        self.assertAlmostEqual(off["knob"]["fromLeft"], on["knob"]["fromRight"], delta=0.1)
        self.assertAlmostEqual(off["knob"]["fromRight"], on["knob"]["fromLeft"], delta=0.1)
        self.assertAlmostEqual(off["knob"]["fromTop"], on["knob"]["fromTop"], delta=0.1)
        self.assertAlmostEqual(off["knob"]["fromBottom"], on["knob"]["fromBottom"], delta=0.1)
        self.assertAlmostEqual(off["knob"]["fromTop"], 0, delta=0.1)

    def test_pixels_identical_in_4k(self):
        """Crop both toggles from a real screenshot: same silhouette and ring, inverted fills."""
        scale = self.page.eval("devicePixelRatio")
        with tempfile.TemporaryDirectory() as tmp:
            shot = str(Path(tmp) / "toggles.png")
            steam.gamescope_shot(shot)
            _, _, ch, rows = png.read(shot, max_rows=1500)
        view = Pixels(rows, ch)
        ox, oy = self.screen_offset(view, scale)
        got = {}
        for state, t in (("on", self.on), ("off", self.off)):
            got[state] = view.measure_toggle(t, scale, ox, oy)
        on, off = got["on"], got["off"]
        # Chromium snaps each box to device pixels from its fractional layout position (the
        # rows sit at y = 249.54 and 493.49 css px), so the same 21.997px box is 56 or 57
        # device px tall: one pixel of snapping is the floor, anything beyond is a real difference.
        self.assertLessEqual(abs(on["bbox"][0] - off["bbox"][0]), 1, "silueta de distinto ancho")
        self.assertLessEqual(abs(on["bbox"][1] - off["bbox"][1]), 1, "silueta de distinto alto")
        self.assertEqual(on["frame"], off["frame"])
        self.assertGreaterEqual(min(on["frame"]), 0.97, "el marco del riel se corta (on)")
        self.assertGreaterEqual(min(off["frame"]), 0.97, "el marco del riel se corta (off)")
        self.assertGreaterEqual(on["knob_ring"], 0.97)
        self.assertGreaterEqual(off["knob_ring"], 0.97)
        self.assertLessEqual(on["knob_inner_ink"], 0.03, "bloque on: el centro debe ser papel")
        self.assertGreaterEqual(off["knob_inner_ink"], 0.97, "bloque off: macizo")
        self.assertGreaterEqual(on["rest_ink"], 0.97, "riel on: relleno de tinta")
        self.assertLessEqual(off["rest_ink"], 0.03, "riel off: vacío")

    def screen_offset(self, view, scale):
        """Where this window's top-left lands on the 4K screen. Candidates come from ink runs as
        long as the rail; the one where both the on and the off toggle show their frame wins
        (every toggle looks alike, so one toggle alone could match its neighbour)."""
        probe = self.off
        rail = probe["rail"]
        w = round(rail["w"] * scale)
        best = (0.0, 0, 0)
        for y, row in enumerate(view.rows):
            run = 0
            for x in range(view.width + 1):
                if x < view.width and view.ink(x, y):
                    run += 1
                    continue
                if abs(run - w) <= 2:
                    ox, oy = x - run - round(rail["left"] * scale), y - round(rail["top"] * scale)
                    score = min(view.measure_toggle(t, scale, ox, oy)["frame_score"]
                                for t in (self.off, self.on))
                    if score > best[0]:
                        best = (score, ox, oy)
                run = 0
        self.assertGreaterEqual(best[0], 0.9, "no se encontró el interruptor en la captura")
        return best[1], best[2]

    def walk_focus(self):
        """Move the focus down the rows until a focused toggle of each state was measured."""
        seen = {}
        for key in self.enter_keys:
            self.page.key(key)
            time.sleep(0.4)
        # where "right" lands depends on the last focus: sweep down, then back up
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

    def test_focused_row_inverts_consistently(self):
        seen = self.walk_focus()
        self.assertEqual(set(seen), {True, False}, "no se enfocó un interruptor de cada estado")
        for state, t in seen.items():
            self.assertColorClose(t["color"], PAPER_HI)
            self.assertEqual(len({s[2] for s in t["rail"]["sides"]}), 1)
            self.assertColorClose(t["rail"]["sides"][0][2], PAPER_HI)
            self.assertColorClose(t["knob"]["sides"][0][2], PAPER_HI)
        # on: paper-hi fill with an ink (row background) block; off: empty rail, paper-hi block
        self.assertColorClose(seen[True]["fill"]["bg"], PAPER_HI)
        self.assertColorClose(seen[True]["knob"]["bg"], INK)
        self.assertColorClose(seen[False]["knob"]["bg"], PAPER_HI)
        self.assertLess(seen[False]["fill"]["w"], 0.5)
        self.assertEqual(seen[True]["rail"]["sides"][0][0], seen[False]["rail"]["sides"][0][0])
        # focus changes colours only: same boxes as the resting toggles, to a tenth of a pixel
        for t, rest in ((seen[True], self.on), (seen[False], self.off)):
            for key in ("w", "h"):
                self.assertAlmostEqual(t["rail"][key], rest["rail"][key], delta=0.1)
                self.assertAlmostEqual(t["knob"][key], rest["knob"][key], delta=0.1)
            self.assertEqual(t["rail"]["sides"][0][0], rest["rail"]["sides"][0][0])
        self.assertAlmostEqual(seen[False]["knob"]["fromLeft"], seen[True]["knob"]["fromRight"], delta=0.1)


class BigPictureToggleTest(ToggleChecks, ScreenCase):
    enter_keys = ("right",)

    def open_surface(self):
        steam.navigate("/settings/display")
        time.sleep(2)
        return self.bp


class QuickAccessToggleTest(ToggleChecks, ScreenCase):
    enter_keys = ("right",)

    def open_surface(self):
        qam = self.qam_tab(2)  # Configuración rápida
        return qam
