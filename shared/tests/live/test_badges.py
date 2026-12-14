"""ProtonDB chips (library card dot, game page tier badge) and the card's controller /
Steam Deck icons: square paper chips with ink glyphs, not Steam's blue or the plugin's
rounded black dots. Synthetic elements copy the structure the ProtonDB plugin really draws."""
import json
import time

from shared.dev.tools import names, steam
from shared.tests.live.base import LiveTestCase
from shared.tests.live.test_screens import first_installed_appid

INK = "#4a4740"
INK_MUTED = "#858170"
RED = "#b0483a"
PAPER_HI = "#d4ceb6"  # chips use the light strip colour (--nier-paper-lt)
ROW_GAP = 12  # px between the bottom of the top guard (40px bar + 24px guard) and the ProtonDB row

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
        # /library reopens the last library tab (another test may leave it on Collections)
        steam.page(steam.SHARED).eval('DFL.Navigation.NavigateToLibraryTab("AllGames")')
        time.sleep(2)
        icon = json.dumps(names.selector(".appportrait_ControllerSupportIcon svg"))
        steam.wait_for(self.bp, f"!!document.querySelector({icon})", timeout=10)
        time.sleep(0.5)
        ctrl = self.computed(self.bp, ".appportrait_ControllerSupportIcon svg",
                             ["fill"])[0]
        self.assertColorClose(ctrl["fill"], INK)
        paths = self.computed(self.bp, ".appportrait_ControllerSupportIcon path", ["fill"])
        self.assertColorClose(paths[0]["fill"], INK)
        # computed() maps the friendly name through names.selector and fails on an empty match
        deck = self.computed(self.bp, "._LnXLZIZz_SteamDeckCompatIcon, ._LnXLZIZz_SteamDeckCompatIcon *",
                             ["fill", "color"])
        for row in deck:
            self.assertColorClose(row["fill"], INK)
            self.assertColorClose(row["color"], INK)
        chip = self.computed(self.bp, ".appportrait_SteamDeckCompatIcon",
                             ["background-color", "border-radius"])[0]
        self.assertColorClose(chip["background-color"], PAPER_HI)
        self.assertEqual(chip["border-radius"], "0px")


class CopiesBadgeTest(BadgeCase):
    """Steam's "N copias" chip sits in the same bottom-left corner as the ProtonDB chip."""

    def test_copies_badge_is_paper_chip_clear_of_protondb_dot(self):
        steam.navigate("/library/home")
        time.sleep(3)
        sel = json.dumps(names.selector("._E9TkPRCA_NumberOfCopies"))
        cards = self.bp.eval("""(() => [...document.querySelectorAll(%s)].map(b => {
          let card = b; while (card && !card.querySelector('.protondb-grid-dot')) card = card.parentElement;
          const cs = getComputedStyle(b), r = b.getBoundingClientRect();
          const d = card && card.querySelector('.protondb-grid-dot').getBoundingClientRect();
          return {text: b.textContent, radius: cs.borderRadius, bg: cs.backgroundColor, color: cs.color,
                  border: cs.borderTopWidth, borderColor: cs.borderTopColor,
                  rect: [r.left, r.top, r.right, r.bottom], dot: d && [d.left, d.top, d.right, d.bottom]};
        }))()""" % sel)
        if not cards:
            self.skipTest("ninguna carátula de /library/home muestra el contador de copias")
        for c in cards:
            self.assertEqual(c["radius"], "0px", c["text"])
            self.assertColorClose(c["bg"], PAPER_HI)
            self.assertColorClose(c["color"], INK)
            self.assertColorClose(c["borderColor"], INK)
            self.assertGreater(float(c["border"][:-2]), 0.5)
            if c["dot"] is None:
                continue  # a game without ProtonDB data has no dot to line up with
            (l1, t1, r1, b1), (l2, t2, r2, b2) = c["rect"], c["dot"]
            overlap = l1 < r2 and l2 < r1 and t1 < b2 and t2 < b1
            self.assertFalse(overlap, f"el contador {c['rect']} pisa el punto ProtonDB {c['dot']}")
            # same chip: identical size and the same top and bottom edges
            self.assertAlmostEqual(r1 - l1, r2 - l2, delta=0.1, msg="ancho distinto")
            self.assertAlmostEqual(b1 - t1, b2 - t2, delta=0.1, msg="alto distinto")
            self.assertAlmostEqual(t1, t2, delta=0.1, msg="borde superior distinto")
            self.assertAlmostEqual(b1, b2, delta=0.1, msg="borde inferior distinto")


class GamePageBadgeTest(BadgeCase):
    def test_game_page_tier_badge(self):
        self.insert('<div class="protondb-decky-indicator protondb-decky-indicator-gold">GOLD</div>')
        el = self.bp.eval("""(() => { const e = document.querySelector('#%s .protondb-decky-indicator');
          const cs = getComputedStyle(e); return {r: cs.borderRadius, bg: cs.backgroundColor, c: cs.color}; })()"""
                          % FIXTURE_ID)
        self.assertEqual(el["r"], "0px")
        self.assertColorClose(el["bg"], PAPER_HI)
        self.assertColorClose(el["c"], INK)

    def test_badge_row_clears_top_guard(self):
        steam.navigate(f"/library/app/{first_installed_appid()}")
        try:
            steam.wait_for(self.bp, "!!document.querySelector('.protondb-decky-indicator')", timeout=8)
        except TimeoutError:
            self.skipTest("el juego no tiene datos de ProtonDB (o el plugin no está)")
        time.sleep(1)
        gaps = self.bp.eval("""(() => {
          const h = document.querySelector(%s);
          const guard = h.getBoundingClientRect().bottom + parseFloat(getComputedStyle(h, '::after').height);
          return [...document.querySelectorAll(
            '.protondb-decky-indicator, .protondb-decky-info-button, .protondb-decky-submit-button')]
            .map(e => e.getBoundingClientRect().top - guard);
        })()""" % json.dumps(names.selector(".header_Header")))
        self.assertTrue(gaps, "no hay botones de ProtonDB en la ficha")
        for g in gaps:
            self.assertGreaterEqual(g, ROW_GAP - 1, f"fila ProtonDB pegada a la guarda ({g:.1f}px)")
