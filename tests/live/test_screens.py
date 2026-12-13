"""Characterization of every key screen against the real Steam: paper surface,
focused row inverted to ink, and no leftover Steam blue or pure white."""
import json
import time
import unittest

from dev.tools import names, steam
from tests.live.base import LiveTestCase
from tests.live.test_classes import PENDING_DOM, present_in_dom

SURFACES = ("#d3cfb9", "#dad4bb", "#c8c3ac", "#bcb7a0")  # paper, paper-hi, panel, panel-deep
INK = "#4e4b42"
PAPER_HI = "#dad4bb"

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

CHIPS_JS = """(() => [...document.body.querySelectorAll('[aria-hidden="true"]')]
  .filter(e => (e.innerText || '').trim() && e.innerText.length <= 8)
  .filter(e => e.checkVisibility({opacityProperty: true, visibilityProperty: true}))
  .filter(e => { for (let x = e; x; x = x.parentElement)
    if (getComputedStyle(x).filter !== 'none') return false; return true; })
  .filter(e => getComputedStyle(e).backgroundColor === 'rgb(255, 255, 255)')
  .map(e => e.innerText.trim()))()"""

FOCUS_JS = """(() => {
  const e = document.querySelector('.gpfocus');
  if (!e) return null;
  const cs = getComputedStyle(e);
  return {bg: cs.backgroundColor, color: cs.color, text: (e.innerText || '').trim().slice(0, 40)};
})()"""


def first_installed_appid():
    return steam.page(steam.SHARED).eval(
        "collectionStore.localGamesCollection.allApps[0].appid")


class ScreenCase(LiveTestCase):
    def tearDown(self):
        try:
            steam.page(steam.SHARED).eval(
                "SteamUIStore.ActiveWindowInstance.m_VirtualKeyboardManager.SetVirtualKeyboardHidden()")
        finally:
            super().tearDown()

    def check_screen(self, page, surface, focus=True):
        """Surface paper/panel, focused element ink-on-paper-hi, no blue or white."""
        rows = self.computed(page, surface, ["background-color", "width", "height"])
        shown = [r for r in rows if float(r["width"][:-2] or 0) > 0 and float(r["height"][:-2] or 0) > 0]
        self.assertTrue(shown, f"{surface} no se ve en pantalla")
        got = shown[0]["background-color"]
        self.assertTrue(any(self._close(got, h) for h in SURFACES),
                        f"fondo de {surface} = {got}, no es de la paleta de superficies")
        if focus:
            f = page.eval(FOCUS_JS)
            self.assertIsNotNone(f, "ningún elemento con .gpfocus")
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
        self.assertIn("CONFIGURACIONES RÁPIDAS", qam.eval("document.body.innerText"))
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
        steam.navigate(f"/library/app/{first_installed_appid()}")
        time.sleep(2.5)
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
        self.bp_press("right", "down", "down", "down", "down")
        self.bp_press("f4", wait=1.5)
        self.check_screen(self.bp, ".gamepaddialog_GamepadDialogContent")

    def test_power_menu(self):
        steam.page(steam.SHARED).eval("DFL.Navigation.OpenPowerMenu()")
        time.sleep(1.5)
        self.check_screen(self.bp, ".gamepadcontextmenu_BasicContextMenuContainer")

    def test_zz_deferred_classes(self):
        """Classes absent from Steam's stylesheets must at least appear in some screen's DOM
        (runs last in this class, after the other screens recorded what they showed)."""
        self.assertEqual(sorted(PENDING_DOM), [],
                         "clases sin hash en el CSS de Steam ni en el DOM de ninguna pantalla")


class KeyHintChipsTest(ScreenCase):
    """Keyboard hint chips (F6/F7 on tab bars, F4 inside descriptions) must not be pure white."""

    # defect: D-keychips-white
    @unittest.expectedFailure
    def test_tab_bumper_chips(self):
        steam.navigate("/library")
        time.sleep(2)
        self.assertEqual(self.bp.eval(CHIPS_JS), [])

    # defect: D-keychips-white
    @unittest.expectedFailure
    def test_description_chip_in_settings(self):
        steam.navigate("/settings/display")
        time.sleep(2)
        self.assertEqual(self.bp.eval(CHIPS_JS), [])
