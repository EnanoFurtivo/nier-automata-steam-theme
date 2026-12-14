"""Base class for live tests: they run against the real Steam debugger, only with NIER_LIVE=1."""
import colorsys
import json
import os
import re
import time
import unittest

import shared.tests.helpers  # noqa: F401  (puts shared/dev/ on sys.path)
from shared.dev.tools import cdp, names, steam


def token(name):
    """Hex value of a colour token (`paper`, `ink`, `paper-hi`...) in base.css's :root, so the
    live tests follow the palette instead of copying it."""
    from shared.tests.helpers import THEME
    src = (THEME / "dev" / "src" / "base.css").read_text(encoding="utf-8")
    root = src[src.index(":root {"):]
    m = re.search(r"--nier-" + re.escape(name) + r":\s*(#[0-9a-fA-F]{6})", root)
    if not m:
        raise KeyError(name)
    return m.group(1).lower()


def pixel_stats(png, images, css_size):
    """Fractions of Steam-blue and paper pixels in a screenshot, outside the image boxes
    (CSS px, scaled to the capture)."""
    from PIL import Image
    im = Image.open(png).convert("RGB")
    sx = im.width / css_size[0]
    small_w = 384
    k = small_w / im.width
    small = im.resize((small_w, max(1, round(im.height * k))), Image.BOX)
    mask = Image.new("L", small.size, 0)
    from PIL import ImageDraw
    d = ImageDraw.Draw(mask)
    for l, t, r, b in images:
        d.rectangle([l * sx * k - 1, t * sx * k - 1, r * sx * k + 1, b * sx * k + 1], fill=255)
    px, mk = small.load(), mask.load()
    blue = paper = total = 0
    for y in range(small.height):
        for x in range(small.width):
            if mk[x, y]:
                continue
            total += 1
            r, g, b = px[x, y]
            h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
            chroma = max(r, g, b) - min(r, g, b)
            if 185 <= h * 360 <= 255 and chroma >= 24:
                blue += 1
            elif 25 <= h * 360 <= 70 and chroma <= 75 and 0.5 <= l <= 0.96:
                paper += 1
    total = max(total, 1)
    return {"blue": blue / total, "paper": paper / total, "pixels": total}



def _steam_reachable():
    try:
        cdp.targets()
        return True
    except OSError:
        return False


def restore_home(bp):
    """Close menus, press Esc twice, go home. Every step runs even if an earlier one
    fails; failures are collected and raised together at the end so they stay visible."""
    steps = [("close_side_menus", steam.close_side_menus),
             ("esc", lambda: bp.key("esc")),
             ("esc", lambda: bp.key("esc")),
             ("navigate /library/home", lambda: steam.navigate("/library/home"))]
    errors = []
    for label, step in steps:
        try:
            step()
        except Exception as exc:
            errors.append(f"{label}: {exc!r}")
    if errors:
        raise RuntimeError("falló la limpieza del tearDown: " + "; ".join(errors))


class LiveTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("NIER_LIVE") != "1":
            raise unittest.SkipTest("tests vivos: definir NIER_LIVE=1")
        if not _steam_reachable():
            raise unittest.SkipTest("el depurador de Steam no responde")
        if not steam.theme_active():
            raise AssertionError("el tema NieR-Automata no está activo")
        cls.bp = steam.page(steam.BP)

    def tearDown(self):
        # runs even when the test failed: leave Steam on the home screen, menus closed
        restore_home(self.bp)
        time.sleep(1.5)  # let Steam finish the transition before the next test navigates

    def computed(self, page, friendly_selector, props, allow_empty=False):
        """Computed style `props` of every element matching a friendly selector.
        An empty result fails (a typo or a renamed class would pass vacuously)
        unless `allow_empty` is set."""
        sel = json.dumps(names.selector(friendly_selector))
        js = f"""[...document.querySelectorAll({sel})].map(e => {{
          const cs = getComputedStyle(e);
          return Object.fromEntries({json.dumps(list(props))}.map(p => [p, cs.getPropertyValue(p)]));
        }})"""
        result = page.eval(js)
        if not result and not allow_empty:
            self.fail(f"ningún elemento coincide con {friendly_selector!r}")
        return result

    def assertColorClose(self, rgb_str, hex_color, tol=6):
        m = re.match(r"rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)", rgb_str or "")
        self.assertIsNotNone(m, f"no es un color rgb: {rgb_str!r}")
        got = tuple(int(g) for g in m.groups())
        h = hex_color.lstrip("#")
        want = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        self.assertTrue(all(abs(a - b) <= tol for a, b in zip(got, want)),
                        f"{rgb_str} no está a ±{tol} de {hex_color}")
