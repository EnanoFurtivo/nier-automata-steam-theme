"""Glitch al enfocar (Task 11), as Steam really runs it: the focused item of the main menu, the
quick access menu, a cover on the home screen and a Settings row tears with `nier-glitch` in at
most 160 ms; the keyframes Steam loaded have at least 8 steps with clip-path cuts and sideways
shifts; the label's colour split is shorter than or as long as the tear; and with the option
off every one of those animations is `none`."""
import json
import re
import time

from shared.dev.tools import names, steam
from shared.tests.live.base import LiveTestCase

MAX_SECONDS = 0.16
OPTION = "Glitch al enfocar"

ANIM_JS = """((sel) => {
  const e = [...document.querySelectorAll(sel)].find(x => x.matches('.gpfocus, .gpfocuswithin'));
  if (!e) return null;
  const cs = getComputedStyle(e);
  return {name: cs.animationName, duration: cs.animationDuration};
})(%s)"""

KEYFRAMES_JS = """((name) => {
  for (const ss of document.styleSheets) {
    let rules; try { rules = ss.cssRules; } catch (e) { continue; }
    for (const r of rules) if (r.type === CSSRule.KEYFRAMES_RULE && r.name === name)
      return [...r.cssRules].map(k => ({key: k.keyText, css: k.style.cssText}));
  }
  return null;
})(%s)"""


def seconds(css_time):
    return float(css_time[:-2]) / 1000 if css_time.endswith("ms") else float(css_time[:-1])


class GlitchCase(LiveTestCase):
    def focused_anim(self, surface):
        """(page, animation) of the focused item on `surface`."""
        if surface == "menu":
            steam.open_main_menu()
            pg, sel = steam.page(steam.MAINMENU), ".mainmenu_Item"
        elif surface == "qam":
            # tab 4 = quick settings (focus lands on its rail icon); Right enters the first row
            steam.page(steam.SHARED).eval("DFL.Navigation.OpenQuickAccessMenu(4)")
            pg, sel = steam.page(steam.QAM), ".gamepaddialog_Field"
            time.sleep(1.2)
            pg.key("right")
        elif surface == "cover":
            steam.navigate("/library/home")
            pg, sel = self.bp, ".appportrait_LibraryItemBox"
            time.sleep(2)
            if not pg.eval("!!document.querySelector('.gpfocus img')"):
                pg.key("up")
        elif surface == "settings":
            steam.navigate("/settings/display")
            pg, sel = self.bp, ".gamepaddialog_Field"
            time.sleep(2)
            pg.key("right")
        time.sleep(1)
        js = ANIM_JS % json.dumps(names.selector(sel))
        try:
            return pg, steam.wait_for(pg, js, timeout=4)
        except TimeoutError:
            self.fail(f"{surface}: ningún elemento enfocado de {sel}")
        finally:
            steam.close_side_menus()
            time.sleep(0.5)

    def test_glitch_fast_everywhere(self):
        for surface in ("menu", "qam", "cover", "settings"):
            _, a = self.focused_anim(surface)
            self.assertEqual(a["name"].split(",")[0].strip(), "nier-glitch", f"{surface}: {a}")
            self.assertLessEqual(seconds(a["duration"].split(",")[0]), MAX_SECONDS, f"{surface}: {a}")

    def test_keyframes_richer(self):
        mm = steam.page(steam.MAINMENU)
        frames = mm.eval(KEYFRAMES_JS % json.dumps("nier-glitch"))
        self.assertIsNotNone(frames, "Steam no cargó @keyframes nier-glitch")
        self.assertGreaterEqual(len(frames), 8)
        css = " ".join(f["css"] for f in frames)
        self.assertIn("clip-path: polygon", css)
        self.assertRegex(css, r"translate: -?[2-6]px")
        self.assertRegex(frames[-1]["css"], r"clip-path: none")
        text = mm.eval(KEYFRAMES_JS % json.dumps("nier-glitch-text"))
        self.assertIsNotNone(text, "Steam no cargó @keyframes nier-glitch-text")
        shadows = " ".join(f["css"] for f in text)
        reds = [tuple(map(int, m)) for m in re.findall(r"rgba\((\d+), (\d+), (\d+)", shadows)]
        self.assertTrue(any(r > b for r, _, b in reds), "falta el desplazamiento cálido")
        self.assertTrue(any(b > r for r, _, b in reds), "falta el desplazamiento frío")
        self.assertIn("text-shadow: none", text[-1]["css"], "la separación de color no termina limpia")

    def test_label_split_not_longer_than_tear(self):
        steam.open_main_menu()
        mm = steam.page(steam.MAINMENU)
        time.sleep(1)
        js = ANIM_JS % json.dumps(names.selector(".mainmenu_ItemLabel"))
        label = mm.eval(js.replace("x.matches('.gpfocus, .gpfocuswithin')", "x.closest('.gpfocus')"))
        self.assertIsNotNone(label, "no hay etiqueta enfocada en el menú")
        self.assertEqual(label["name"], "nier-glitch-text")
        self.assertLessEqual(seconds(label["duration"]), MAX_SECONDS)

    def test_glitch_off(self):
        with steam.patch(OPTION, "No"):
            for surface in ("menu", "qam", "cover", "settings"):
                _, a = self.focused_anim(surface)
                self.assertEqual(a["name"].split(",")[0].strip(), "none", f"{surface}: {a}")
