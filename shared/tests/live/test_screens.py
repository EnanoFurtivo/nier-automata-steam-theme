"""Characterization of every key screen against the real Steam: paper surface,
focused row inverted to ink, and no leftover Steam blue or pure white."""
import json
import re
import tempfile
import time
import unittest
from pathlib import Path

from shared.dev.tools import names, steam
from shared.tests.live.base import LiveTestCase, pixel_stats, token
from shared.tests.live.test_classes import PENDING_DOM, PENDING_SCANNED, present_in_dom

SURFACES = tuple(token(t) for t in ("paper", "paper-lt", "panel", "panel-deep"))
INK = token("ink")
PAPER_HI = token("paper-hi")

# Visible elements painted pure white or Steam blue rgb(26,159,255), ignoring those under a CSS
# filter (the theme tints glyphs that way) and fully hidden ones. Keyboard hint chips
# (aria-hidden, short text) are checked apart in KeyHintChipsTest.
OFFENDERS_JS = """(() => {
  const bad = [];
  const isChip = e => e.getAttribute('aria-hidden') === 'true' && (e.innerText || '').length <= 8;
  const tinted = e => { for (let x = e; x; x = x.parentElement)
    if (getComputedStyle(x).filter !== 'none') return true; return false; };
  for (const e of document.body.querySelectorAll('*')) {
    const r = e.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) continue;
    if (!e.checkVisibility({opacityProperty: true, visibilityProperty: true})) continue;
    if (isChip(e)) continue;
    const bg = getComputedStyle(e).backgroundColor;
    if ((bg === 'rgb(255, 255, 255)' || bg === 'rgb(26, 159, 255)') && !tinted(e))
      bad.push(`${typeof e.className === 'string' ? e.className.slice(0, 60) : e.tagName} ${bg} ${Math.round(r.width)}x${Math.round(r.height)}`);
  }
  return bad;
})()"""

# visible keyboard chips (aria-hidden, short text) outside a CSS filter: text, background, colour
CHIPS_JS = """(() => [...document.body.querySelectorAll('[aria-hidden="true"]')]
  .filter(e => (e.innerText || '').trim() && e.innerText.length <= 8)
  .filter(e => e.checkVisibility({opacityProperty: true, visibilityProperty: true}))
  .filter(e => { for (let x = e; x; x = x.parentElement)
    if (getComputedStyle(x).filter !== 'none') return false; return true; })
  .map(e => ({text: e.innerText.trim(), bg: getComputedStyle(e).backgroundColor,
              color: getComputedStyle(e).color})))()"""

# Classes the theme styles that only render with certain account data; absent from both
# Steam's stylesheets and every screen here, they are reported (not failed) with the reason.
DATA_DEPENDENT = {
    "appdetailsachievementssection_AchievementProgressContainer":
        "barra de progreso de logros: solo con un juego que tenga logros desbloqueados",
}

FOCUS_JS = """(() => {
  const e = document.querySelector('.gpfocus');
  if (!e) return null;
  const cs = getComputedStyle(e);
  return {bg: cs.backgroundColor, color: cs.color, shadow: cs.boxShadow, text: (e.innerText || '').trim().slice(0, 40)};
})()"""


def _near(rgb_str, hex_color, tol=6):
    m = re.match(r"rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)", rgb_str or "")
    if not m:
        return False
    want = (int(hex_color[1:3], 16), int(hex_color[3:5], 16), int(hex_color[5:7], 16))
    return all(abs(int(g) - w) <= tol for g, w in zip(m.groups(), want))


def ring_focus(f):
    """A card (Home's What's New and the like) marks focus with a ring over its own surface
    instead of turning ink: box-shadow 0 0 0 3px paper, 0 0 0 5px ink."""
    rings = re.findall(r"(rgba?\([^)]*\)) 0px 0px 0px ([\d.]+)px", (f or {}).get("shadow") or "")
    paper = [float(w) for c, w in rings if any(_near(c, h) for h in SURFACES + (PAPER_HI,))]
    ink = [float(w) for c, w in rings if _near(c, INK)]
    surface = (f or {}).get("bg") in ("rgba(0, 0, 0, 0)", "transparent") or any(_near(f["bg"], h) for h in SURFACES)
    return bool(surface and paper and ink and max(ink) > min(paper))


# The focused setting row (the focused control or one of its few nearest ancestors, while
# they stay row-sized) shows the "F4 for more info" hint.
OFFERS_F4_JS = r"""(() => {
  for (let e = document.querySelector('.gpfocus'), i = 0; e && i < 5; e = e.parentElement, i++) {
    const t = e.innerText || '';
    if (t.length > 300) break;
    if (/\bF4\b/.test(t)) return true;
  }
  return false;
})()"""


def first_installed_appid():
    appid = steam.page(steam.SHARED).eval(
        "collectionStore.localGamesCollection.allApps[0]?.appid ?? null")
    if appid is None:
        raise unittest.SkipTest("no hay juegos instalados")
    return appid


# installed games with Steam achievements (store category 22): their page shows the
# achievements section, the only screen where some classes the theme styles appear
ACHIEVEMENT_APPS_JS = ("collectionStore.localGamesCollection.allApps"
                       ".filter(a => a.store_category && a.store_category.includes(22)).map(a => a.appid)")


def open_game_page(want_js=None, wait=3):
    """Page of an installed game; with `want_js`, the first one where it is truthy (games
    with achievements first). Returns the appid shown."""
    candidates = steam.page(steam.SHARED).eval(ACHIEVEMENT_APPS_JS) or []
    candidates = candidates + [first_installed_appid()]
    for appid in candidates:
        steam.navigate(f"/library/app/{appid}")
        time.sleep(wait)
        if not want_js or steam.page(steam.BP).eval(want_js):
            return appid
    return appid


class ScreenCase(LiveTestCase):
    def tearDown(self):
        try:
            steam.page(steam.SHARED).eval(
                "SteamUIStore.ActiveWindowInstance.m_VirtualKeyboardManager.SetVirtualKeyboardHidden()")
        finally:
            super().tearDown()

    def check_screen(self, page, surface, focus=True):
        """Surface paper/panel, focused element ink-on-paper-hi (or a card with the focus
        ring, see ring_focus), no blue or white."""
        rows = self.computed(page, surface, ["background-color", "width", "height"])
        shown = [r for r in rows if float(r["width"][:-2] or 0) > 0 and float(r["height"][:-2] or 0) > 0]
        self.assertTrue(shown, f"{surface} no se ve en pantalla")
        got = shown[0]["background-color"]
        if got in ("rgba(0, 0, 0, 0)", "transparent"):
            # the surface lets the window's paper show through (layers on the page under it):
            # the capture must then be mostly paper
            with tempfile.TemporaryDirectory() as tmp:
                png = Path(tmp) / "s.png"
                page.screenshot(str(png))
                paper = pixel_stats(png, [], page.eval("[innerWidth, innerHeight]"))["paper"]
                if paper <= 0.3:
                    # a side-menu window is transparent all over: the paper under it is Big
                    # Picture's page, composited by gamescope, so look at the screen instead
                    screen = Path(tmp) / "screen.png"
                    steam.gamescope_shot(screen)
                    paper = pixel_stats(screen, [], [1280, 720])["paper"]
            self.assertGreater(paper, 0.3, f"{surface} transparente y poco papel en pantalla ({paper:.0%})")
        else:
            self.assertTrue(any(self._close(got, h) for h in SURFACES),
                            f"fondo de {surface} = {got}, no es de la paleta de superficies")
        if focus:
            f = page.eval(FOCUS_JS)
            self.assertIsNotNone(f, "ningún elemento con .gpfocus")
            if not ring_focus(f):  # rows turn ink; cards keep their surface and get the ring
                self.assertColorClose(f["bg"], INK)
                self.assertColorClose(f["color"], PAPER_HI)
        self.assertEqual(page.eval(OFFENDERS_JS), [], "elementos azules o blancos visibles")
        PENDING_DOM.difference_update(present_in_dom(page, PENDING_DOM))

    def _close(self, rgb_str, hex_color, tol=6):
        try:
            self.assertColorClose(rgb_str, hex_color, tol)
            return True
        except AssertionError:
            return False

    def bp_press(self, *keys, wait=0.5):
        for k in keys:
            self.bp.key(k)
            time.sleep(wait)

    def qam_tab(self, index):
        """Focus rail tab `index` (0 = top) of the quick access menu."""
        steam.open_qam()
        qam = steam.page(steam.QAM)
        steam.wait_for(qam, "!!document.querySelector('.gpfocus')")
        for _ in range(8):
            qam.key("up")
        for _ in range(index):
            qam.key("down")
        time.sleep(0.8)
        return qam


class ScreensTest(ScreenCase):
    def test_main_menu(self):
        steam.open_main_menu()
        mm = steam.page(steam.MAINMENU)
        steam.wait_for(mm, "!!document.querySelector('.gpfocus')")
        self.check_screen(mm, ".mainmenu_Menu")

    def test_quick_access_quick_settings(self):
        qam = self.qam_tab(2)
        text = qam.eval("document.body.innerText")  # Steam in Spanish or English
        self.assertTrue("CONFIGURACIONES RÁPIDAS" in text or "QUICK SETTINGS" in text.upper(), text[:200])
        self.check_screen(qam, ".quickaccessmenu_QuickAccessMenu")

    def test_quick_access_decky(self):
        qam = self.qam_tab(6)
        self.check_screen(qam, ".quickaccessmenu_QuickAccessMenu")

    def test_home(self):
        steam.navigate("/library/home")
        time.sleep(1.5)
        self.bp_press("down")
        self.check_screen(self.bp, ".gamepadui_BasicHome")

    def test_library(self):
        steam.navigate("/library")
        time.sleep(2)
        self.bp_press("up")  # leave the first capsule (its focus is a corner frame) for the tab row
        self.check_screen(self.bp, ".gamepadui_BasicHome")

    def test_game_page(self):
        sel = json.dumps(names.selector(".appdetailsachievementssection_AchievementHoverContainer"))
        open_game_page(f"!!document.querySelector({sel})")
        self.check_screen(self.bp, ".appdetailsoverview_Backdrop")

    def test_settings_display(self):
        steam.navigate("/settings/display")
        time.sleep(2)
        self.check_screen(self.bp, ".gamepadpagedsettings_PagedSettingsDialog_PageListColumn")

    def test_search_keyboard(self):
        steam.navigate("/library/home")
        time.sleep(1.5)
        self.bp.eval("document.querySelector('input[type=search]').focus()")
        steam.page(steam.SHARED).eval(
            "SteamUIStore.ActiveWindowInstance.m_VirtualKeyboardManager.SetVirtualKeyboardVisible()")
        time.sleep(1.5)
        self.check_screen(self.bp, ".virtualkeyboard_Keyboard", focus=False)

    def test_context_menu(self):
        steam.navigate("/library")
        time.sleep(2)
        sel = json.dumps(names.selector(".gamepadcontextmenu_BasicContextMenuContainer"))
        for _ in range(3):  # F9 can be swallowed while the library is still settling
            self.bp_press("f9", wait=1.5)
            if self.bp.eval(f"!!document.querySelector({sel})"):
                break
        self.check_screen(self.bp, ".gamepadcontextmenu_BasicContextMenuContainer")

    def test_info_dialog(self):
        steam.navigate("/settings/display")
        time.sleep(2)
        # Walk down to the first row that offers "F4 for more info": the Display page's rows
        # differ between a TV and a Steam Deck (on the Deck, four rows down is a toggle with no
        # info dialog, so F4 opened nothing).
        self.bp_press("right")
        for _ in range(10):
            if self.bp.eval(OFFERS_F4_JS):
                break
            self.bp_press("down")
        else:
            self.fail("ninguna fila de Pantalla ofrece F4 (más información)")
        self.bp_press("f4", wait=1.5)
        self.check_screen(self.bp, ".gamepaddialog_GamepadDialogContent")

    def test_power_menu(self):
        steam.page(steam.SHARED).eval("DFL.Navigation.OpenPowerMenu()")
        time.sleep(1.5)
        self.check_screen(self.bp, ".gamepadcontextmenu_BasicContextMenuContainer")

    def test_zz_deferred_classes(self):
        """Classes absent from Steam's stylesheets must at least appear in some screen's DOM
        (runs last in this class, after the other screens recorded what they showed)."""
        if not PENDING_SCANNED:
            self.skipTest("test_classes no corrió en esta tanda: no hay lista de clases pendientes")
        absent = sorted(PENDING_DOM - set(DATA_DEPENDENT))
        for name in sorted(PENDING_DOM & set(DATA_DEPENDENT)):
            print(f"\n  aviso: {name} no apareció ({DATA_DEPENDENT[name]})")
        self.assertEqual(absent, [],
                         "clases sin hash en el CSS de Steam ni en el DOM de ninguna pantalla")


class KeyHintChipsTest(ScreenCase):
    """Keyboard hint chips (F6/F7 on tab bars, F4 inside descriptions, the help strip) are ink
    chips with a cream letter, never Steam's white (defect D-keychips-white, fixed in batch C)."""

    def check_chips(self, wanted):
        chips = {c["text"]: c for c in self.bp.eval(CHIPS_JS)}
        for key in wanted:
            self.assertIn(key, chips, f"no se ve el chip {key}")
            self.assertColorClose(chips[key]["bg"], INK)
            self.assertColorClose(chips[key]["color"], PAPER_HI)
        white = [t for t, c in chips.items() if c["bg"] == "rgb(255, 255, 255)"]
        self.assertEqual(white, [], "chips blancos")

    def test_tab_bumper_chips(self):
        steam.navigate("/library")
        time.sleep(2)
        self.check_chips(("F6", "F7", "Esc"))

    def test_description_chip_in_settings(self):
        steam.navigate("/settings/display")
        time.sleep(2)
        self.check_chips(("F4",))
