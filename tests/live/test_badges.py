"""ProtonDB chips (library card dot, game page tier badge) and the card's controller /
Steam Deck icons: square paper chips with ink glyphs, not Steam's blue or the plugin's
rounded black dots. Synthetic elements copy the structure the ProtonDB plugin really draws."""
import json
import re
import time

from dev.tools import names, steam
from tests.live.base import LiveTestCase
from tests.live.test_screens import first_installed_appid

INK = "#4e4b42"
INK_MUTED = "#858170"
RED = "#b0483a"
PAPER_HI = "#dad4bb"
ROW_GAP = 12  # px between the top bar rule and the ProtonDB button row

FIXTURE_ID = "nier-test-fixture"

ATOM = ('<svg viewBox="0 0 512 512" width="16" height="16">'
        '<circle cx="256" cy="256" r="36" fill="{c}"></circle>'
        '<ellipse cx="256" cy="256" rx="220" ry="88" fill="none" stroke="{c}" stroke-width="28"></ellipse>'
        '</svg>')
DOT_STYLE = ("position: absolute; bottom: 4px; left: 4px; width: 20px; height: 20px; z-index: 9999; "
             "pointer-events: none; background: rgba(0, 0, 0, 0.7); border-radius: 20px; padding: 2px; "
             "display: flex; align-items: center; justify-content: center;")
STATUS_RGB = {"working": "rgb(74, 194, 100)", "not_working": "rgb(200, 30, 30)",
              "unknown": "rgb(166, 166, 166)"}

DOT_PROPS_JS = """(() => {
  const dot = document.querySelector('#%(id)s .protondb-grid-dot');
  const cs = getComputedStyle(dot);
  const paint = e => { const c = getComputedStyle(e); return {fill: c.fill, stroke: c.stroke}; };
  return {radius: cs.borderRadius, bg: cs.backgroundColor, border: cs.borderTopWidth,
          borderColor: cs.borderTopColor, circle: paint(dot.querySelector('circle')),
          ellipse: paint(dot.querySelector('ellipse'))};
})()""" % {"id": FIXTURE_ID}


class BadgeCase(LiveTestCase):
    def tearDown(self):
        try:
            self.bp.eval(f"document.getElementById({json.dumps(FIXTURE_ID)})?.remove()")
        finally:
            super().tearDown()

    def insert(self, html):
        self.bp.eval(f"""(() => {{
          document.getElementById({json.dumps(FIXTURE_ID)})?.remove();
          const box = document.createElement('div');
          box.id = {json.dumps(FIXTURE_ID)};
          box.style.cssText = 'position: fixed; top: 300px; left: 300px; width: 400px; height: 100px;';
          box.innerHTML = {json.dumps(html)};
          document.body.appendChild(box);
        }})()""")
        time.sleep(0.3)

    def dot(self, status):
        self.insert(f'<div class="protondb-grid-dot" data-status="{status}" style="{DOT_STYLE}">'
                    + ATOM.format(c=STATUS_RGB[status]) + "</div>")
        return self.bp.eval(DOT_PROPS_JS)


class ProtonDbDotTest(BadgeCase):
    def test_grid_dot_is_square_paper_chip(self):
        d = self.dot("working")
        self.assertEqual(d["radius"], "0px")
        self.assertColorClose(d["bg"], PAPER_HI)
        # a CSS 1px is snapped to whole device pixels (0.78 on this 4K panel)
        self.assertTrue(0.7 <= float(d["border"][:-2]) <= 1.0, d["border"])
        self.assertColorClose(d["borderColor"], INK)
        self.assertColorClose(d["circle"]["fill"], INK)
        self.assertColorClose(d["ellipse"]["stroke"], INK)

    def test_grid_dot_status_colors(self):
        d = self.dot("not_working")
        self.assertColorClose(d["circle"]["fill"], RED)
        self.assertColorClose(d["ellipse"]["stroke"], RED)
        d = self.dot("unknown")
        self.assertColorClose(d["circle"]["fill"], INK_MUTED)
        self.assertColorClose(d["ellipse"]["stroke"], INK_MUTED)


class CardIconsTest(BadgeCase):
    def test_controller_icon_chip(self):
        steam.navigate("/library")
        time.sleep(2.5)
        ctrl = self.computed(self.bp, ".appportrait_ControllerSupportIcon svg",
                             ["fill"])[0]
        self.assertColorClose(ctrl["fill"], INK)
        paths = self.computed(self.bp, ".appportrait_ControllerSupportIcon path", ["fill"])
        self.assertColorClose(paths[0]["fill"], INK)
        for row in self.computed(self.bp, "._LnXLZIZz_SteamDeckCompatIcon", ["fill", "color"]):
            for value in row.values():
                self.assertNotEqual(self._tuple(value), (26, 159, 255), "azul de Steam en el ícono")
        chip = self.computed(self.bp, ".appportrait_SteamDeckCompatIcon",
                             ["background-color", "border-radius"])[0]
        self.assertColorClose(chip["background-color"], PAPER_HI)
        self.assertEqual(chip["border-radius"], "0px")

    @staticmethod
    def _tuple(rgb):
        return tuple(int(x) for x in re.match(r"rgba?\((\d+)[, ]+(\d+)[, ]+(\d+)", rgb).groups())


class GamePageBadgeTest(BadgeCase):
    def test_game_page_tier_badge(self):
        self.insert('<div class="protondb-decky-indicator protondb-decky-indicator-gold">GOLD</div>')
        el = self.bp.eval("""(() => { const e = document.querySelector('#%s .protondb-decky-indicator');
          const cs = getComputedStyle(e); return {r: cs.borderRadius, bg: cs.backgroundColor, c: cs.color}; })()"""
                          % FIXTURE_ID)
        self.assertEqual(el["r"], "0px")
        self.assertColorClose(el["bg"], PAPER_HI)
        self.assertColorClose(el["c"], INK)

    def test_badge_row_clears_top_bar_rule(self):
        steam.navigate(f"/library/app/{first_installed_appid()}")
        steam.wait_for(self.bp, "!!document.querySelector('.protondb-decky-indicator')", timeout=8)
        time.sleep(1)
        gaps = self.bp.eval("""(() => {
          const rule = document.querySelector(%s).getBoundingClientRect().bottom;
          return [...document.querySelectorAll(
            '.protondb-decky-indicator, .protondb-decky-info-button, .protondb-decky-submit-button')]
            .map(e => e.getBoundingClientRect().top - rule);
        })()""" % json.dumps(names.selector(".header_Header")))
        self.assertTrue(gaps, "no hay botones de ProtonDB en la ficha")
        for g in gaps:
            self.assertGreaterEqual(g, ROW_GAP - 1, f"fila ProtonDB pegada a la regla ({g:.1f}px)")
