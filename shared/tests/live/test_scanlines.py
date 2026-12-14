"""Option "Cuadrícula" is a fine square grid (horizontal + vertical lines, U13-d) over the whole UI:
the same number of cells per screen height at any resolution, lines and cells on whole device
pixels, darker with "Marcadas" than with "Suaves", the same period in the side-menu windows as in
Big Picture (no seam at the panel edge), and nothing at all with "No".

The computed gradient keeps its stops as unresolved `round(...vh, ...px)` expressions; the test
resolves each stop by giving it to a probe element as a width, so it measures what Chromium
really draws instead of re-deriving the numbers from the CSS."""
import json
import re
import time

from shared.dev.tools import steam
from shared.tests.live.base import LiveTestCase

CELLS_MIN, CELLS_MAX = 140, 200    # cells per screen height (the CSS asks for 170)
MIN_LINE_DEVICE_PX = 2             # thick enough to read on a 4K TV from the couch

# computed overlay: content, the two gradients' stop expressions resolved to CSS px, alpha
OVERLAY_JS = """((sel, pseudo) => {
  // without a selector: the first element (or pseudo-element) as wide as half the window
  // whose background carries both grid layers (the theme paints the grid as background layers)
  const isGrid = s => s.includes('repeating-linear-gradient(90deg') && /repeating-linear-gradient\\((rgba|transparent|180deg)/.test(s);
  let cs = null;
  if (sel) { const host = document.querySelector(sel); if (!host) return null; cs = getComputedStyle(host, pseudo); }
  else {
    outer: for (const e of document.querySelectorAll('*')) {
      if (e.getBoundingClientRect().width < innerWidth / 2) continue;
      for (const p of [null, '::before', '::after']) {
        const c = getComputedStyle(e, p);
        if (isGrid(c.backgroundImage)) { cs = c; break outer; }
      }
    }
    if (!cs) return {content: 'none', image: 'none'};
  }
  const img = cs.backgroundImage;
  if (img === 'none') return {content: cs.content, image: 'none'};
  const grads = [];
  let depth = 0, start = -1;
  for (let i = 0; i < img.length; i++) {
    if (img.startsWith('repeating-linear-gradient(', i) && depth === 0) start = i;
    if (img[i] === '(') depth++;
    if (img[i] === ')' && --depth === 0 && start >= 0) { grads.push(img.slice(start, i + 1)); start = -1; }
  }
  const probe = document.createElement('div');
  probe.style.cssText = 'position: fixed; visibility: hidden; height: 1px;';
  document.body.appendChild(probe);
  const px = expr => { probe.style.width = '0px'; probe.style.width = expr;
                       return probe.getBoundingClientRect().width; };
  const out = grads.map(g => {
    const inner = g.slice('repeating-linear-gradient('.length, -1);
    const parts = []; let d = 0, s = 0;
    for (let i = 0; i < inner.length; i++) {
      if (inner[i] === '(') d++; else if (inner[i] === ')') d--;
      else if (inner[i] === ',' && d === 0) { parts.push(inner.slice(s, i).trim()); s = i + 1; }
    }
    parts.push(inner.slice(s).trim());
    const dir = /^(\\d+deg|to )/.test(parts[0]) ? parts.shift() : '180deg';
    const stops = parts.map(p => { const m = p.match(/^(rgba?\\([^)]*\\))\\s*(.*)$/);
                                   return {color: m[1], pos: m[2] ? px(m[2]) : null}; });
    return {dir, stops};
  });
  probe.remove();
  return {content: cs.content, image: 'grid', grads: out, height: innerHeight, dpr: devicePixelRatio};
})(%s, %s)"""


def overlay(page, sel=None, pseudo=None):
    return page.eval(OVERLAY_JS % (json.dumps(sel), json.dumps(pseudo)))


def grid(info):
    """{direction: (line_px, period_px, alpha)} of the grid's gradients."""
    out = {}
    for g in info["grads"]:
        s = g["stops"]
        alpha = float(re.search(r"rgba\(.*,\s*([\d.]+)\)", s[0]["color"]).group(1))
        out[g["dir"]] = (s[1]["pos"] - s[0]["pos"], s[3]["pos"], alpha)
    return out


class ScanlinesCase(LiveTestCase):
    def bp_grid(self, value):
        with steam.patch("Cuadrícula", value):
            time.sleep(0.5)
            return overlay(self.bp)

    def test_grid_has_both_directions_same_period(self):
        for value in ("Marcadas", "Suaves"):
            g = grid(self.bp_grid(value))
            self.assertEqual(set(g), {"180deg", "90deg"}, f"{value}: no es una grilla: {g}")
            self.assertEqual(g["180deg"], g["90deg"], f"{value}: celdas no cuadradas")

    def test_cells_per_screen_and_whole_device_pixels(self):
        for value in ("Marcadas", "Suaves"):
            info = self.bp_grid(value)
            line, period, _ = grid(info)["180deg"]
            dpr = info["dpr"]
            cells = info["height"] / period
            self.assertTrue(CELLS_MIN <= cells <= CELLS_MAX, f"{value}: {cells:.0f} celdas por pantalla")
            self.assertGreaterEqual(line * dpr, MIN_LINE_DEVICE_PX - 0.05, f"{value}: línea muy fina")
            self.assertLess(line, period / 2, f"{value}: la línea tapa la celda")
            # a fractional period draws lines of alternating width: both must land on whole pixels
            for what, v in (("período", period), ("línea", line)):
                self.assertAlmostEqual(v * dpr, round(v * dpr), delta=0.02,
                                       msg=f"{value}: {what} de {v * dpr:.3f} píxeles de pantalla")

    def test_strong_darker_than_soft(self):
        strong = grid(self.bp_grid("Marcadas"))["180deg"][2]
        soft = grid(self.bp_grid("Suaves"))["180deg"][2]
        self.assertGreater(strong, soft)

    def test_menu_windows_share_the_period(self):
        """The main menu panel draws its own copy of the grid: same period as Big Picture."""
        with steam.patch("Cuadrícula", "Marcadas"):
            bp = grid(overlay(self.bp))["180deg"]
            steam.open_main_menu()
            mm = steam.page(steam.MAINMENU)
            steam.wait_for(mm, "!!document.querySelector('.gpfocus')")
            menu = overlay(mm)
            self.assertIsNotNone(menu, "no se encontró el panel del menú")
            self.assertEqual(menu["image"], "grid", "el menú no dibuja la grilla")
            self.assertEqual(grid(menu)["180deg"], bp, "período distinto en el menú")

    def test_off_has_no_overlay(self):
        info = self.bp_grid("No")
        self.assertTrue(info["content"] in ("none", "normal", "") or info["image"] == "none", info)
