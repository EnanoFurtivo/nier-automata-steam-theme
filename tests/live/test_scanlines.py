"""Scanlines scale with the screen height: N lines per screen, thick enough to see on a 4K TV."""
import re

from dev.tools import steam
from tests.live.base import LiveTestCase

LINES_MIN, LINES_MAX = 180, 240
MIN_DEVICE_PX = 4

OVERLAY_JS = """(() => {
  const cs = getComputedStyle(document.body, '::after');
  return {content: cs.content, image: cs.backgroundImage, height: innerHeight, dpr: devicePixelRatio};
})()"""


def parse_overlay(info):
    """(line_css_px, period_css_px, alpha) of the first repeating gradient."""
    img = info["image"]
    alpha = float(re.search(r"rgba\(\s*\d+,\s*\d+,\s*\d+,\s*([\d.]+)\)", img).group(1))
    # the browser keeps vh units in computed gradient stops: convert them to CSS px
    px = [float(n) * (info["height"] / 100 if unit == "vh" else 1)
          for n, unit in re.findall(r"([\d.]+)(px|vh)", img)]
    return px[1] - px[0], px[3], alpha


class ScanlinesCase(LiveTestCase):
    def overlay(self, value):
        with steam.patch("Scanlines", value):
            return self.bp.eval(OVERLAY_JS)

    def test_line_thickness_scales_with_height(self):
        for value in ("Marcadas", "Suaves"):
            info = self.overlay(value)
            line, period, _ = parse_overlay(info)
            self.assertGreaterEqual(line * info["dpr"], MIN_DEVICE_PX, f"{value}: línea muy fina")
            lines = info["height"] / period
            self.assertTrue(LINES_MIN <= lines <= LINES_MAX, f"{value}: {lines:.0f} líneas por pantalla")
            self.assertAlmostEqual(period * lines, info["height"], delta=1)

    def test_strong_darker_than_soft(self):
        strong = parse_overlay(self.overlay("Marcadas"))[2]
        soft = parse_overlay(self.overlay("Suaves"))[2]
        self.assertGreater(strong, soft)

    def test_off_has_no_overlay(self):
        info = self.overlay("No")
        self.assertTrue(info["content"] in ("none", "normal", "") or info["image"] == "none", info)
