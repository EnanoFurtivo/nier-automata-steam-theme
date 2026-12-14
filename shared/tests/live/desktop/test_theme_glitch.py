"""Glitch al enfocar on the desktop, as Steam really runs it: the keyframes it loaded (at least 8
steps of clip-path cuts and sideways shifts, a clean end; a warm and a cool colour split that
ends clean), a hovered library row whose child tears in at most 160 ms while the row itself does
not, and with the option off no animation at all. The option is changed only through CSS
Loader's API and restored afterwards."""
import json
import re
import time

from shared.tests.live.desktop import driver as desktop
from shared.tests.live.desktop.contract import GLITCH_OPTION, DesktopCase

MAX_SECONDS = 0.16
ROW = ".gamelistentry_Container"

KEYFRAMES_JS = """((name) => {
  for (const ss of document.styleSheets) {
    let rules; try { rules = ss.cssRules; } catch (e) { continue; }
    for (const r of rules) if (r.type === CSSRule.KEYFRAMES_RULE && r.name === name)
      return [...r.cssRules].map(k => ({key: k.keyText, css: k.style.cssText}));
  }
  return null;
})(%s)"""

# animations (name, duration) of the descendants of the `index`-th visible match
ANIMS_JS = """((sel, i) => {
  const els = [...document.querySelectorAll(sel)].filter(e => e.getBoundingClientRect().height > 1 && e.checkVisibility());
  const e = els[i]; if (!e) return null;
  const pairs = x => { const cs = getComputedStyle(x), n = cs.animationName.split(','), d = cs.animationDuration.split(',');
    return n.map((v, k) => [v.trim(), (d[k] || d[0]).trim()]); };
  return {self: pairs(e), kids: [...e.querySelectorAll('*')].flatMap(pairs).filter(([n]) => n !== 'none')};
})(%s, %d)"""


def seconds(css_time):
    return float(css_time[:-2]) / 1000 if css_time.endswith("ms") else float(css_time[:-1])


class GlitchTest(DesktopCase):
    def library_row(self):
        """Main window on the library with a visible game list row; returns its index (0)."""
        if not desktop.route().startswith("/library"):
            desktop.navigate("/library/home", wait=2)
        sel = json.dumps(desktop.selector(ROW))
        try:
            desktop.wait_for(self.main, f"[...document.querySelectorAll({sel})].some(e => e.checkVisibility())", timeout=6)
        except TimeoutError:
            self.skipTest("la lista de juegos de la biblioteca no tiene filas visibles")
        return 0

    def hovered_anims(self):
        i = self.library_row()
        r = desktop.hover(self.main, ROW, i, settle=0.05)
        self.assertIsNotNone(r, "no hay una fila de la biblioteca para pasar el mouse")
        try:
            return self.main.eval(ANIMS_JS % (json.dumps(desktop.selector(ROW)), i))
        finally:
            desktop.park_mouse(self.main)

    def test_keyframes(self):
        frames = self.main.eval(KEYFRAMES_JS % json.dumps("nier-glitch"))
        self.assertIsNotNone(frames, "Steam no cargó @keyframes nier-glitch")
        self.assertGreaterEqual(len(frames), 8)
        css = " ".join(f["css"] for f in frames)
        self.assertIn("clip-path: polygon", css)
        self.assertRegex(css, r"translate: -?[2-6]px")
        self.assertRegex(frames[-1]["css"], r"clip-path: none")
        text = self.main.eval(KEYFRAMES_JS % json.dumps("nier-glitch-text"))
        self.assertIsNotNone(text, "Steam no cargó @keyframes nier-glitch-text")
        shadows = " ".join(f["css"] for f in text)
        reds = [tuple(map(int, m)) for m in re.findall(r"rgba\((\d+), (\d+), (\d+)", shadows)]
        self.assertTrue(any(r > b for r, _, b in reds), "falta el desplazamiento cálido")
        self.assertTrue(any(b > r for r, _, b in reds), "falta el desplazamiento frío")
        self.assertIn("text-shadow: none", text[-1]["css"], "la separación de color no termina limpia")

    def test_hover_tears_a_child_fast(self):
        self.require_glitch()
        a = self.hovered_anims()
        self.assertNotIn("nier-glitch", [n for n, _ in a["self"]], f"la fila con :hover corre el glitch: {a}")
        tears = [d for n, d in a["kids"] if n == "nier-glitch"]
        self.assertTrue(tears, f"ningún hijo de la fila corre el glitch: {a}")
        for d in tears:
            self.assertLessEqual(seconds(d), MAX_SECONDS, f"el glitch dura {d}")

    def test_glitch_off(self):
        with desktop.patch(GLITCH_OPTION, "No"):
            time.sleep(0.5)
            a = self.hovered_anims()
            glitches = [n for n, _ in a["self"] + a["kids"] if n.startswith("nier-glitch")]
            self.assertEqual(glitches, [], f"con la opción apagada sigue el glitch: {a}")
        self.assertEqual(desktop.get_patch(GLITCH_OPTION), self._glitch_before, "la opción no volvió a su valor")

    def setUp(self):
        super().setUp()
        self._glitch_before = desktop.get_patch(GLITCH_OPTION)
