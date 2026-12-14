"""Network icon in the top bar: Steam's own icon (a one-path globe for a wired connection, bars
for Wi-Fi) painted in ink, cream when its item holds the focus; NieR adds no mask or
replacement image (a separate theme such as "Ethernet Icon" may, and then it owns the icon). A synthetic clone of the header item covers both states whatever the real connection."""
import json
import time

from shared.dev.tools import names, steam
from shared.tests.live.base import LiveTestCase, token

INK = token("ink")
PAPER_HI = token("paper-hi")
FIXTURE_ID = "nier-test-net"

ITEM_CLASSES = " ".join(
    names.hashes_for(n)[0] for n in ("header_HeaderItem", "header_WirelessIcon"))

MEASURE_JS = """(() => [...document.querySelectorAll(%s)].map(item => {
  const svg = item.querySelector('svg'); if (!svg) return null;
  const cs = getComputedStyle(svg);
  return {fixture: !!item.closest('#%s'), mask: cs.maskImage || cs.webkitMaskImage || 'none',
          fills: [...svg.querySelectorAll('path')].map(p => getComputedStyle(p).fill),
          shown: [...svg.querySelectorAll('path')].map(p => getComputedStyle(p).display)};
}).filter(Boolean))()""" % (json.dumps(names.selector(".header_WirelessIcon")), FIXTURE_ID)

GLOBE = '<svg viewBox="0 0 36 36" width="24" height="24"><path d="M0 0h36v36H0z" fill="white"></path></svg>'


class NetworkIconTest(LiveTestCase):
    def setUp(self):
        steam.navigate("/library/home")
        time.sleep(1.5)

    def tearDown(self):
        try:
            self.bp.eval(f"document.getElementById({json.dumps(FIXTURE_ID)})?.remove()")
        finally:
            super().tearDown()

    def insert(self, focused=False):
        cls = ITEM_CLASSES + (" gpfocus" if focused else "")
        self.bp.eval(f"""(() => {{
          document.getElementById({json.dumps(FIXTURE_ID)})?.remove();
          const box = document.createElement('div');
          box.id = {json.dumps(FIXTURE_ID)};
          box.className = {json.dumps(names.hashes_for("header_Header")[0])};
          box.style.cssText = 'position: fixed; top: 300px; left: 300px;';
          box.innerHTML = {json.dumps(f'<div class="{cls}">{GLOBE}</div>')};
          document.body.appendChild(box);
        }})()""")
        time.sleep(0.3)
        return next(i for i in self.bp.eval(MEASURE_JS) if i["fixture"])

    def check(self, i, colour):
        # NieR adds no mask or replacement image (another theme, such as "Ethernet Icon", may)
        self.assertNotIn("NieR-Automata", i["mask"], "el tema NieR enmascara el ícono")
        if i["mask"] != "none":
            return
        self.assertNotIn("none", i["shown"], "el globo de Steam está oculto")
        for f in i["fills"]:
            self.assertColorClose(f, colour)

    def test_globe_in_ink(self):
        self.check(self.insert(), INK)

    def test_focused_globe_cream(self):
        self.check(self.insert(focused=True), PAPER_HI)

    def test_real_header_icon(self):
        real = [i for i in self.bp.eval(MEASURE_JS) if not i["fixture"]]
        self.assertTrue(real, "la barra superior no muestra el ícono de red")
        for i in real:
            self.check(i, INK)
