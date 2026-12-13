"""Base class for live tests: they run against the real Steam debugger, only with NIER_LIVE=1."""
import json
import os
import re
import time
import unittest

import tests.helpers  # noqa: F401  (puts dev/ on sys.path)
from dev.tools import cdp, names, steam


def token(name):
    """Hex value of the theme colour --nier-<name>, read from dev/src/base.css."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                        "dev", "src", "base.css")
    with open(path, encoding="utf-8") as fh:
        m = re.search(r"--nier-%s\s*:\s*(#[0-9a-fA-F]{6})\b" % re.escape(name), fh.read())
    if not m:
        raise KeyError(f"--nier-{name} no está en dev/src/base.css")
    return m.group(1)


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
