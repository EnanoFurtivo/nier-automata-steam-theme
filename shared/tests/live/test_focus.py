"""Focus on vertical lists (U13-b, U16): the focused item is an ink bar with the NieR pod cursor
drawn outside it on the left, and nothing else around it: no outline, no border, no glow or
ring other than the theme's soft offset shadow, and Steam's floating white focus ring
(`focusring_FocusRing`) is not drawn over themed surfaces."""
import json
import time

from shared.dev.tools import names, steam
from shared.tests.live.test_screens import ScreenCase

POD = "M1 9L8 3L24 9L8 15Z"                       # the arrow head path inside --nier-cursor
POD_URL = POD.replace(" ", "%20")
SOFT_SHADOW = "rgba(74, 71, 64, 0.25) 3px 4px 0px 0px"  # --nier-shadow, the only allowed shadow

# focused element (or the row holding it), its pseudo-elements, and Steam's focus ring
FOCUS_JS = """((rowSel, ringSel) => {
  const f = document.querySelector('.gpfocus');
  if (!f) return null;
  const row = (rowSel && f.closest(rowSel)) || f;
  const look = p => { const c = getComputedStyle(row, p);
    return {content: c.content, image: c.backgroundImage, left: parseFloat(c.left),
            outline: c.outlineStyle === 'none' ? 0 : parseFloat(c.outlineWidth),
            border: ['Top', 'Right', 'Bottom', 'Left'].map(s =>
              c['border' + s + 'Style'] === 'none' ? 0 : parseFloat(c['border' + s + 'Width'])),
            shadow: c.boxShadow}; };
  const rings = [...document.querySelectorAll(ringSel)].filter(r => {
    const b = r.getBoundingClientRect(); return b.width > 0 && b.height > 0 && r.checkVisibility();
  }).map(r => { const c = getComputedStyle(r);
    return {border: c.borderTopStyle === 'none' ? 0 : parseFloat(c.borderTopWidth),
            outline: c.outlineStyle === 'none' ? 0 : parseFloat(c.outlineWidth),
            shadow: c.boxShadow, bg: c.backgroundColor}; });
  return {text: (row.innerText || '').trim().slice(0, 40), self: look(''),
          before: look('::before'), after: look('::after'), rings};
})(%s, %s)"""

RING = names.selector(".focusring_FocusRing")


class FocusCase(ScreenCase):
    def focus_info(self, page, row=None):
        sel = json.dumps(names.selector(row)) if row else "null"
        info = page.eval(FOCUS_JS % (sel, json.dumps(RING)))
        self.assertIsNotNone(info, "ningún elemento con foco")
        return info

    def check(self, where, info):
        pods = [p for p in ("before", "after") if POD in info[p]["image"] or POD_URL in info[p]["image"]]
        self.assertTrue(pods, f"{where}: sin cursor pod en el ítem enfocado ({info['text']!r})")
        self.assertLess(info[pods[0]]["left"], 0, f"{where}: el cursor no está fuera, a la izquierda")
        for part in ("self", "before", "after"):
            p = info[part]
            self.assertEqual(p["outline"], 0, f"{where}: outline en {part}")
            self.assertEqual(p["border"], [0, 0, 0, 0], f"{where}: borde en {part} (línea por fuera)")
            self.assertIn(p["shadow"], ("none", SOFT_SHADOW), f"{where}: sombra/anillo en {part}")
        for r in info["rings"]:
            drawn = r["border"] > 0 or r["outline"] > 0 or r["shadow"] != "none" or \
                r["bg"] not in ("rgba(0, 0, 0, 0)", "transparent")
            self.assertFalse(drawn, f"{where}: el anillo de foco de Steam se dibuja: {r}")


class PodCursorTest(FocusCase):
    def test_main_menu(self):
        steam.open_main_menu()
        mm = steam.page(steam.MAINMENU)
        steam.wait_for(mm, "!!document.querySelector('.gpfocus')")
        time.sleep(0.5)
        self.check("menú principal", self.focus_info(mm))

    def test_settings_page_list(self):
        steam.navigate("/settings/display")
        time.sleep(2)
        self.check("lista de páginas", self.focus_info(self.bp))

    def test_settings_rows(self):
        steam.navigate("/settings/display")
        time.sleep(2)
        self.bp_press("right")
        for _ in range(3):  # rows with a toggle, a slider and a dropdown; Down never changes a value
            self.check("fila de Configuración", self.focus_info(self.bp, ".gamepaddialog_Field"))
            self.bp_press("down")

    def test_quick_access_rows(self):
        steam.page(steam.SHARED).eval("DFL.Navigation.OpenQuickAccessMenu(4)")  # quick settings
        qam = steam.page(steam.QAM)
        time.sleep(1.2)
        qam.key("right")
        time.sleep(0.6)
        self.check("acceso rápido", self.focus_info(qam, ".gamepaddialog_Field"))

    def test_context_menu(self):
        steam.navigate("/library")
        time.sleep(2)
        sel = json.dumps(names.selector(".gamepadcontextmenu_BasicContextMenuContainer"))
        for _ in range(3):  # F9 can be swallowed while the library is still settling
            self.bp_press("f9", wait=1.5)
            if self.bp.eval(f"!!document.querySelector({sel})"):
                break
        self.check("menú contextual", self.focus_info(self.bp))
