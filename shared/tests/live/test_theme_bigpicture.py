"""Whole theme, Big Picture window: every page the theme dresses, each checked against the
contract (shared/tests/live/contract.py) with a screenshot in .shots/live/<fecha>/.

Home and its tabs, the library tabs, the game page (top, every tab, scrolled, play strip,
ProtonDB / compatibility / family badges), every Settings page, the game's Properties, search
and its tabs, the on-screen keyboard (letters, symbols), Downloads, Media, context menus,
modals and the power menu. Read only: nothing is activated but navigation, menus and tabs."""
import json
import time

from shared.dev.tools import names, steam
from shared.tests.live.contract import ISAAC, ThemeCase, require_installed

TAB = names.selector(".gamepadtabbedpage_Tab")
PAGE_ITEM = names.selector(".gamepadpagedsettings_PagedSettingsDialog_PageListItem")
CONTEXT = names.selector(".gamepadcontextmenu_BasicContextMenuContainer")


class BigPictureCase(ThemeCase):
    def tabs(self):
        return self.bp.eval(f"[...document.querySelectorAll({json.dumps(TAB)})]"
                            ".filter(t => t.getBoundingClientRect().width > 0)"
                            ".map(t => t.innerText.trim().split('\\n')[0])")

    def click_tab(self, i):
        self.bp.eval(f"[...document.querySelectorAll({json.dumps(TAB)})]"
                     f".filter(t => t.getBoundingClientRect().width > 0)[{i}].click()")
        time.sleep(1.2)

    def each_tab(self, base, **kw):
        tabs = self.tabs()
        self.assertTrue(tabs, f"{base}: sin pestañas")
        for i, t in enumerate(tabs):
            with self.subTest(pestaña=t):
                self.click_tab(i)
                self.check_surface(self.bp, f"{base} {t}", **kw)
        return tabs

    def context_menu_open(self):
        return self.bp.eval(f"!!document.querySelector({json.dumps(CONTEXT)})")


class HomeTest(BigPictureCase):
    def test_home_with_focus(self):
        self.go("/library/home")
        self.bp_press("down")
        self.check_surface(self.bp, "inicio", focus="any")

    def test_home_tabs(self):
        """Novedades / Amigos / Recomendados."""
        self.go("/library/home")
        self.bp.eval(f"document.querySelector({json.dumps(TAB)})?.scrollIntoView({{block: 'center'}})")
        time.sleep(1)
        tabs = self.each_tab("inicio")
        self.assertGreaterEqual(len(tabs), 3, tabs)


class LibraryTest(BigPictureCase):
    def test_library_tabs(self):
        self.go("/library")
        tabs = self.each_tab("biblioteca")
        self.assertGreaterEqual(len(tabs), 3, tabs)

    def test_library_badges_on_paper(self):
        """ProtonDB dot, controller / Deck compatibility icons and family copies over the
        covers: square chips with the page's grid on the paper (9f6916b, 1ca3f1a)."""
        self.go("/library")
        chips = self.bp.eval("""(() => [...document.querySelectorAll(
            '.protondb-grid-dot, [class*=GameInfoIcons] > *, [class*=CompatibilityIcon], [class*=FamilyShare]')]
          .filter(e => e.getBoundingClientRect().width > 0).slice(0, 12)
          .map(e => ({cls: String(e.className).slice(0, 50), bg: getComputedStyle(e).backgroundImage,
                      color: getComputedStyle(e).backgroundColor})))()""")
        if not chips:
            self.skipTest("ninguna insignia visible en la biblioteca")
        for c in chips:
            self.assertNotIn("rgb(14, 20, 27)", c["color"], c)


class GamePageTest(BigPictureCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        require_installed(ISAAC)

    def open(self):
        self.go(f"/library/app/{ISAAC}", 3)

    def test_top_with_play_strip(self):
        """Hero, the Jugar strip (focused: ink band), ProtonDB badge and the stats."""
        self.open()
        data = self.check_surface(self.bp, "juego arriba", focus="bar")
        badge = self.bp.eval("""(() => { const b = document.querySelector('.protondb-decky-indicator');
          return b && {bg: getComputedStyle(b).backgroundImage, color: getComputedStyle(b).color}; })()""")
        if badge:  # the ProtonDB Badges plugin is optional
            self.assertIn("repeating-linear-gradient", badge["bg"], "la insignia de ProtonDB sin cuadrícula")
        self.assertGreater(data["texts"], 5)

    def test_tabs(self):
        """Actividad, Tus cosas, Comunidad, Información del juego: each tab's content."""
        self.open()
        tabs = self.tabs()
        self.assertGreaterEqual(len(tabs), 3, tabs)
        for i, t in enumerate(tabs):
            with self.subTest(pestaña=t):
                self.click_tab(i)
                self.bp.eval(f"[...document.querySelectorAll({json.dumps(TAB)})]"
                             f".filter(t => t.getBoundingClientRect().width > 0)[{i}]"
                             ".scrollIntoView({block: 'start'})")
                self.check_surface(self.bp, f"juego pestaña {t}")

    def test_scrolled_to_the_end(self):
        self.open()
        self.bp.eval("""(() => { for (const e of document.querySelectorAll('*'))
          if (e.scrollHeight > e.clientHeight + 200 && getComputedStyle(e).overflowY !== 'visible')
            e.scrollTop = e.scrollHeight; })()""")
        self.check_surface(self.bp, "juego al final")

    def test_manage_menu(self):
        """Administrar (the gear): the game's context menu."""
        self.open()
        self.bp.eval("document.querySelector('[aria-label=\"Administrar\"], [aria-label=\"Manage\"]')?.click()")
        steam.wait_for(self.bp, f"!!document.querySelector({json.dumps(CONTEXT)})")
        self.check_surface(self.bp, "juego menú administrar", focus="bar", grid=False)

    def test_properties_pages(self):
        self.shared.eval(f"DFL.Navigation.NavigateToAppProperties({ISAAC})")
        time.sleep(2)
        n = self.bp.eval(f"document.querySelectorAll({json.dumps(PAGE_ITEM)}).length")
        self.assertGreater(n, 3)
        for i in range(n):
            label = self.bp.eval(f"document.querySelectorAll({json.dumps(PAGE_ITEM)})[{i}].innerText.trim()")
            with self.subTest(página=label):
                self.bp.eval(f"document.querySelectorAll({json.dumps(PAGE_ITEM)})[{i}].click()")
                time.sleep(1.2)
                self.check_surface(self.bp, f"propiedades {label}", settle=0.4)


class SettingsTest(BigPictureCase):
    def test_every_settings_page(self):
        self.go("/settings/display")
        n = self.bp.eval(f"document.querySelectorAll({json.dumps(PAGE_ITEM)}).length")
        self.assertGreater(n, 10)
        for i in range(n):
            label = self.bp.eval(f"document.querySelectorAll({json.dumps(PAGE_ITEM)})[{i}].innerText.trim()")
            with self.subTest(página=label):
                self.bp.eval(f"document.querySelectorAll({json.dumps(PAGE_ITEM)})[{i}].click()")
                time.sleep(1.3)
                self.check_surface(self.bp, f"configuración {label}", settle=0.4)

    def test_settings_rows_focus(self):
        """Focus walked into the rows: the focused row is the ink bar."""
        self.go("/settings/display")
        self.bp_press("right", wait=0.8)
        self.check_surface(self.bp, "configuración fila enfocada", focus="bar",
                           focus_row=".gamepaddialog_Field")

    def test_info_modal(self):
        """A modal dialog (the info sheet F4 opens on a Settings row)."""
        self.go("/settings/display")
        self.bp_press("right", "down", "down", "down", "down")
        self.bp_press("f4", wait=1.5)
        self.assertTrue(self.exists(self.bp, ".gamepaddialog_GamepadDialogContent"), "no se abrió el diálogo")
        self.check_surface(self.bp, "diálogo de información", grid=False)


class MenusTest(BigPictureCase):
    def test_library_context_menu(self):
        self.go("/library")
        self.bp_press("down", wait=0.8)
        for _ in range(3):  # F9 can be swallowed while the library is still settling
            self.bp_press("f9", wait=1.5)
            if self.context_menu_open():
                break
        self.assertTrue(self.context_menu_open(), "no se abrió el menú contextual")
        self.check_surface(self.bp, "menú contextual", focus="bar", grid=False)

    def test_power_menu(self):
        self.go("/library/home")
        self.shared.eval("DFL.Navigation.OpenPowerMenu()")
        time.sleep(1.5)
        self.assertTrue(self.context_menu_open(), "no se abrió el menú de apagado")
        self.check_surface(self.bp, "menú de apagado", focus="bar", grid=False)


class SearchKeyboardTest(BigPictureCase):
    def test_search_tabs(self):
        self.go("/search")
        self.check_surface(self.bp, "búsqueda")
        if self.tabs():
            self.each_tab("búsqueda")

    def test_keyboard_letters_and_symbols(self):
        self.go("/library/home")
        self.bp.eval("document.querySelector('input[type=search]')?.focus()")
        self.shared.eval("SteamUIStore.ActiveWindowInstance.m_VirtualKeyboardManager.SetVirtualKeyboardVisible()")
        time.sleep(1.5)
        self.assertTrue(self.exists(self.bp, ".virtualkeyboard_Keyboard"), "no se abrió el teclado")
        self.check_surface(self.bp, "teclado letras", grid=False)
        key = json.dumps(names.selector(".virtualkeyboard_KeyboardKey"))
        self.bp.eval(f"""(() => {{ const k = [...document.querySelectorAll({key})]
          .find(e => /^(MAYÚS|SHIFT)$/i.test(e.innerText.trim())); if (!k) return;
          for (const t of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'])
            k.dispatchEvent(new PointerEvent(t, {{bubbles: true}})); }})()""")
        time.sleep(0.8)
        self.check_surface(self.bp, "teclado mayúsculas", grid=False)
        self.assertEqual(self.bp.eval("document.querySelector('input[type=search]')?.value || ''"), "",
                         "quedó texto escrito")


class DownloadsMediaTest(BigPictureCase):
    def test_downloads(self):
        self.go("/library/downloads")
        self.check_surface(self.bp, "descargas")

    def test_media(self):
        self.go("/media/grid")
        self.check_surface(self.bp, "multimedia")
        if self.tabs():
            self.each_tab("multimedia")


class StoreTest(BigPictureCase):
    def test_store_out_of_scope(self):
        self.skipTest("la Tienda es una página web: fuera del alcance del tema (spec)")


class ControllerTest(BigPictureCase):
    """Controller configuration of a game (the game page's controller button: its route) with
    no pad connected ("No hay controles conectados") and with the virtual Xbox pad (the layout
    summary), and Settings › Controller with the pad listed, plus its calibration page."""

    def open_configurator(self):
        self.go(f"/library/app/{ISAAC}", 2)
        self.go(f"/app/{ISAAC}/controllerconfigurator/main", 3)

    def open_settings_controller(self):
        """The Controller page of Settings (its route carries the pad: found by clicking)."""
        self.go("/settings/display")
        n = self.bp.eval(f"document.querySelectorAll({json.dumps(PAGE_ITEM)}).length")
        for i in range(n):
            self.bp.eval(f"document.querySelectorAll({json.dumps(PAGE_ITEM)})[{i}].click()")
            time.sleep(0.4)
            if "/settings/controller" in self.shared.eval(
                    "SteamUIStore.ActiveWindowInstance.m_history.location.pathname"):
                time.sleep(1)
                return True
        return False

    def test_no_controllers(self):
        require_installed(ISAAC)
        if self.shared.eval("ControllerStore.GetControllers().length"):
            self.skipTest("hay un control conectado")
        self.open_configurator()
        self.assertIn("controllerconfigurator", self.shared.eval(
            "SteamUIStore.ActiveWindowInstance.m_history.location.pathname"))
        self.check_surface(self.bp, "configuración del control sin controles")

    def test_with_virtual_pad(self):
        require_installed(ISAAC)
        with steam.virtual_gamepad():
            self.open_configurator()
            self.check_surface(self.bp, "configuración del control con mando")
            self.go("/library/home", 1.5)
            self.assertTrue(self.open_settings_controller(), "no se encontró Configuración › Control")
            self.check_surface(self.bp, "configuración control con mando")
            click = """(rx => { const b = [...document.querySelectorAll('.DialogButton, [role=button]')]
              .find(e => rx.test((e.innerText || '').trim())); if (!b) return false; b.click(); return true; })(%s)"""
            if self.bp.eval(click % "/^(detalles|details)$/i"):
                time.sleep(2)
                self.check_surface(self.bp, "detalles del control con mando")
            # "Calibración y configuración avanzada": the button of the row whose label says so
            calib = self.bp.eval("""(() => { const row = [...document.querySelectorAll(%s)]
              .find(f => /calibra/i.test(f.innerText || ''));
              const b = row && row.querySelector('.DialogButton'); if (!b) return false; b.click(); return true; })()"""
                                 % json.dumps(names.selector(".gamepaddialog_Field")))
            if calib:
                time.sleep(2.5)
                self.check_surface(self.bp, "calibración con mando")
