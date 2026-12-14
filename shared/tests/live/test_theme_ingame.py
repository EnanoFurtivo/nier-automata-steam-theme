"""Whole theme with a game running: the launch splash, then over The Binding of Isaac: Rebirth
(250900) the main menu with its second column, every in-game page of the right panel
(Achievements, Guides, Notes, Game recording...), the controller configuration and the quick
access menu, at the native size and at the half size Steam renders the menu window in when a
game runs at a low resolution (emulated here on that window only: 750x423 CSS px).

The game is launched once for the class and quit through Steam's own "Exit game" on the game
page; while it runs nothing is typed: Steam's APIs and DOM clicks open the menus and pages.
Skipped unless Isaac is installed and no other game is running."""
import json
import time
import unittest

from shared.dev.tools import names, steam
from shared.tests.live.contract import ISAAC, ThemeCase, inject_privacy, inspect, require_installed

MENU_ITEM = names.selector("._xfZ18oWU_NavigationMenuItem")
SPLASH = names.selector(".applaunchingdetails_Container")
RUNNING = f"SteamUIStore.RunningApps.some(a => a.appid == {ISAAC})"
# exit buttons, Spanish or English Steam
EXIT_RX = r"/^(salir del juego|exit game)$/i"
CONFIRM_RX = r"/^(salir del juego|exit game|salir|exit|confirmar|confirm|aceptar|ok)$/i"
LOW = {"width": 750, "height": 423}
# over the game the menu windows are transparent (the game shows through, the window's CDP
# capture is black there): no paper fraction nor page grid to ask of them, the rest holds
OVER_GAME = {"paper": 0, "grid": False}


def running():
    return steam.page(steam.SHARED).eval(RUNNING)


def quit_game():
    """Exit game from the game page (BP navigated to it opens the overlay over the game);
    Steam's terminate only if that did not work within a minute."""
    shared, bp = steam.page(steam.SHARED), steam.page(steam.BP)
    if not running():
        return
    steam.close_side_menus()
    time.sleep(0.8)
    steam.navigate(f"/library/app/{ISAAC}")
    time.sleep(2.5)
    clicked = bp.eval(f"""(() => {{ const b = [...document.querySelectorAll('.DialogButton, [role=button], button')]
      .find(e => {EXIT_RX}.test((e.innerText || '').trim()));
      if (!b) return false; b.click(); return true; }})()""")
    time.sleep(1.5)
    if clicked:  # Steam may ask to confirm
        bp.eval(f"""(() => {{ const b = [...document.querySelectorAll('.DialogButton')]
          .filter(e => e.getBoundingClientRect().width > 0)
          .find(e => {CONFIRM_RX}.test((e.innerText || '').trim())); b?.click(); }})()""")
    try:
        steam.wait_for(shared, f"!({RUNNING})", timeout=60)
    except TimeoutError:
        shared.eval(f"SteamClient.Apps.TerminateApp('{ISAAC}', false)")
        steam.wait_for(shared, f"!({RUNNING})", timeout=60)
    time.sleep(2)
    steam.navigate("/library/home")


class InGameTest(ThemeCase):
    # test_a/b/c run first: once a page of the right panel has been opened, the menu reopens
    # on that page with its own column folded away
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        require_installed(ISAAC)
        shared = steam.page(steam.SHARED)
        if shared.eval("SteamUIStore.RunningApps.length"):
            raise unittest.SkipTest("ya hay un juego en curso: no se toca")
        cls.splash = None
        steam.navigate(f"/library/app/{ISAAC}")
        time.sleep(2.5)
        shared.eval(f"SteamClient.Apps.RunGame('{ISAAC}', '', -1, 100)")
        cls.launched = True
        bp = steam.page(steam.BP)
        try:  # the launch splash lasts a few seconds: catch it as it appears
            steam.wait_for(bp, f"!!document.querySelector({json.dumps(SPLASH)})", timeout=20)
            inject_privacy()
            cls.splash = inspect(bp, "ingametest--arranque", settle=1.2, paper=0)  # the art fills it
        except TimeoutError:
            cls.splash = None
        steam.wait_for(shared, RUNNING, timeout=120)
        has_window = (f"SteamUIStore.ActiveWindowInstance.m_CompositionStateStore"
                      f".BHasAnyFocusableWindowsForAppID({ISAAC})")
        steam.wait_for(shared, has_window, timeout=150)
        time.sleep(15)  # past the game's own splash screens

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "launched", False):
                quit_game()
        finally:
            super().tearDownClass()

    def tearDown(self):
        # no keys while the game runs: close menus through Steam, keep the game running
        self.mm.call("Emulation.clearDeviceMetricsOverride")
        steam.close_side_menus()
        time.sleep(1.2)

    @property
    def mm(self):
        return steam.page(steam.MAINMENU)

    def setUp(self):
        if not running():
            self.fail("el juego no está en curso")

    # ---------------------------------------------------------------- helpers
    def open_menu(self):
        steam.open_main_menu()  # opens (never toggles closed, unlike the home button)
        steam.wait_for(self.mm, f"!!document.querySelector({json.dumps(MENU_ITEM)})", timeout=8)
        time.sleep(1.2)
        return self.mm

    def items(self):
        return self.mm.eval(f"[...document.querySelectorAll({json.dumps(MENU_ITEM)})]"
                            ".map(e => e.innerText.trim())")

    def click_item(self, rx):
        ok = self.mm.eval(f"""(() => {{ const e = [...document.querySelectorAll({json.dumps(MENU_ITEM)})]
          .find(e => {rx}.test(e.innerText.trim())); if (!e) return false;
          (e.querySelector('.Focusable') || e).click(); e.click(); return true; }})()""")
        time.sleep(2)
        return ok

    def low_res(self):
        self.mm.call("Emulation.setDeviceMetricsOverride", deviceScaleFactor=0, mobile=False, **LOW)
        time.sleep(1.2)

    # ---------------------------------------------------------------- tests
    def test_a_launch_splash(self):
        if not self.splash:
            self.skipTest("no se vio la pantalla de arranque (el juego arrancó antes)")
        # (inspected in setUpClass, while it was on screen)
        self.assertEqual(self.splash["problems"], [], self.splash["shot"])

    def test_b_main_menu_over_game(self):
        mm = self.open_menu()
        items = self.items()
        self.assertGreaterEqual(len(items), 4, items)
        self.check_surface(mm, "juego menú principal", **OVER_GAME)

    def check_pages(self, suffix):
        mm = self.open_menu()
        pages = (("logros", r"/^(logros|achievements)$/i"), ("guías", r"/^(guías|guides)$/i"),
                 ("notas", r"/^(notas|notes)$/i"),
                 ("grabación", r"/^(grabación de partidas|game recording|grabaciones)/i"))
        seen = 0
        for name, rx in pages:
            with self.subTest(página=name):
                self.open_menu()
                if not self.click_item(rx):
                    self.skipTest(f"{name}: no está en el menú ({self.items()})")
                seen += 1
                self.check_surface(mm, f"juego {name}{suffix}", **OVER_GAME)
                steam.close_side_menus()
                time.sleep(1)
        self.assertGreater(seen, 0)

    def test_in_game_pages(self):
        self.check_pages("")

    def test_in_game_pages_low_res(self):
        self.low_res()
        self.check_pages(" baja resolución")

    def test_c_main_menu_low_res(self):
        self.low_res()
        mm = self.open_menu()
        self.check_surface(mm, "juego menú principal baja resolución", **OVER_GAME)

    def test_controller_configuration(self):
        self.open_menu()
        if not self.click_item(r"/^(configuración del control|controller settings|controller configuration)/i"):
            self.skipTest("sin entrada de configuración del control")
        time.sleep(1.5)
        page = self.bp if self.exists(self.bp, "._PSZey2wn_ControllerConfiguratorMain") else self.mm
        self.check_surface(page, "juego configuración del control", **OVER_GAME)

    def test_quick_access_over_game(self):
        self.shared.eval("SteamUIStore.ActiveWindowInstance.OnQuickAccessButtonPressed()")
        time.sleep(1.8)
        self.check_surface(steam.page(steam.QAM), "juego acceso rápido", **OVER_GAME)
