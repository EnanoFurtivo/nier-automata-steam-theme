"""Wired network icon (Task 10): where Steam draws a one-path globe for a wired connection, the
top bar shows KDE Breeze's network-wired icon as an ink mask (cream on a focused item); the
Wi-Fi icon (four bars, four paths) is left alone. Synthetic clones of the header item cover
both cases whatever the machine's real connection is; the real header is checked too."""
import json
import time

from dev.tools import names, steam
from tests.live.base import LiveTestCase

INK = "#4a4740"
PAPER_HI = "#e9e4d0"
ICON = "/themes_custom/NieR-Automata/icons/network-wired.svg"
FIXTURE_ID = "nier-test-net"

ITEM_CLASSES = " ".join(
    names.hashes_for(n)[0] for n in ("header_HeaderItem", "header_WirelessIcon"))

MEASURE_JS = """(() => [...document.querySelectorAll(%s)].map(item => {
  const svg = item.querySelector('svg'); if (!svg) return null;
  const cs = getComputedStyle(svg);
  return {fixture: !!item.closest('#%s'), paths: svg.querySelectorAll('path').length,
          mask: cs.maskImage || cs.webkitMaskImage, bg: cs.backgroundColor,
          pathDisplay: [...svg.querySelectorAll('path')].map(p => getComputedStyle(p).display)};
}).filter(Boolean))()""" % (json.dumps(names.selector(".header_WirelessIcon")), FIXTURE_ID)


def svg(paths):
    return ('<svg viewBox="0 0 36 36" width="24" height="24">'
            + "".join(f'<path d="M{i} 0h4v{8 + i}h-4z" fill="white"></path>' for i in range(paths))
            + "</svg>")


class NetworkIconTest(LiveTestCase):
    def setUp(self):
        steam.navigate("/library/home")
        time.sleep(1.5)

    def tearDown(self):
        try:
            self.bp.eval(f"document.getElementById({json.dumps(FIXTURE_ID)})?.remove()")
        finally:
            super().tearDown()

    def insert(self, paths, focused=False):
        cls = ITEM_CLASSES + (" gpfocus" if focused else "")
        self.bp.eval(f"""(() => {{
          document.getElementById({json.dumps(FIXTURE_ID)})?.remove();
          const box = document.createElement('div');
          box.id = {json.dumps(FIXTURE_ID)};
          box.style.cssText = 'position: fixed; top: 300px; left: 300px;';
          box.innerHTML = {json.dumps(f'<div class="{cls}">{svg(paths)}</div>')};
          document.body.appendChild(box);
        }})()""")
        time.sleep(0.3)
        return next(i for i in self.bp.eval(MEASURE_JS) if i["fixture"])

    def test_wired_icon_replaced(self):
        i = self.insert(1)
        self.assertIn(ICON, i["mask"])
        self.assertColorClose(i["bg"], INK)
        self.assertEqual(i["pathDisplay"], ["none"], "el globo de Steam sigue visible")

    def test_wifi_untouched(self):
        i = self.insert(4)
        self.assertNotIn("network-wired", i["mask"] or "")
        self.assertNotIn("none", i["pathDisplay"])
        self.assertEqual(i["bg"], "rgba(0, 0, 0, 0)")

    def test_focus_turns_cream(self):
        i = self.insert(1, focused=True)
        self.assertIn(ICON, i["mask"])
        self.assertColorClose(i["bg"], PAPER_HI)

    def test_real_header_icon(self):
        real = [i for i in self.bp.eval(MEASURE_JS) if not i["fixture"]]
        self.assertTrue(real, "la barra superior no muestra el ícono de red")
        for i in real:
            if i["paths"] == 1:
                self.assertIn(ICON, i["mask"])
                self.assertColorClose(i["bg"], INK)
            else:
                self.assertNotIn("network-wired", i["mask"] or "")
