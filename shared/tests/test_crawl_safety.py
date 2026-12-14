"""The crawler's activation rules (no Steam needed): it never presses a blocklisted control,
a toggle, a slider or a list row, and only presses buttons that open something."""
import tempfile
import unittest
from unittest import mock

from shared.tests.helpers import TRANSLATIONS

# crawl.py resolves its selectors at import, through css_translations.json (absent in CI)
if TRANSLATIONS.is_file():
    from shared.dev.tools import crawl
else:
    crawl = None


def setUpModule():
    if crawl is None:
        raise unittest.SkipTest("css_translations.json de CSS Loader no está instalado")


class BlocklistTest(unittest.TestCase):
    def test_never_presses_blocklisted(self):
        for text in ("Apagar", "Reiniciar", "Suspender", "Formatear tarjeta SD",
                     "Buscar actualizaciones", "Cerrar sesión", "Cambiar a Escritorio",
                     "Desinstalar", "Eliminar de Favoritos", "Restablecer", "Borrar caché",
                     "Reparar carpeta", "Salir del juego", "Instalar", "Actualizar", "Comprar",
                     "Aceptar", "Confirmar", "Enviar", "Activar", "Desactivar", "JUGAR",
                     "cerrar SESION", "Ver y desinstalar", "Cambiar de cuenta"):
            for kind in ("button", "dropdown", "nav"):
                self.assertFalse(crawl.may_activate(kind, text), f"{kind} {text!r}")

    def test_never_presses_blocklisted_english(self):
        """Steam in English: the same immediate actions, in Steam's English wording."""
        for text in ("Shut Down", "Restart", "Suspend", "Sleep", "Format SD Card",
                     "Check for Updates", "Sign Out", "Switch to Desktop", "Exit Big Picture",
                     "Uninstall", "Remove from Favorites", "Reset", "Clear Download Cache",
                     "Repair Library Folder", "Exit Game", "Quit", "Install", "Update", "Buy",
                     "Accept", "Confirm", "Send", "Enable", "Disable", "PLAY", "Stop",
                     "Download", "Disconnect", "Forget", "Block", "Mute", "Verify", "Invite",
                     "Apply", "Save", "Redeem", "Pair", "Launch", "View and uninstall",
                     "Change Account", "Shutdown"):
            for kind in ("button", "dropdown", "nav"):
                self.assertFalse(crawl.may_activate(kind, text), f"{kind} {text!r}")

    def test_whole_words_only(self):
        self.assertFalse(crawl.is_blocklisted("Actualizaciones automáticas"))
        self.assertFalse(crawl.is_blocklisted("Desactivado"))
        self.assertFalse(crawl.is_blocklisted("3840x2160@60"))
        self.assertFalse(crawl.is_blocklisted("Downloads"))
        self.assertFalse(crawl.is_blocklisted("Automatic updates"))
        self.assertFalse(crawl.is_blocklisted("Startup Movie"))

    def test_settings_pages_named_after_an_action_stay_reachable(self):
        """"Remote Play" is a Settings page in both languages, not the game page's Play."""
        self.assertFalse(crawl.is_blocklisted("Remote Play"))
        self.assertTrue(crawl.may_activate("nav", "Remote Play"))
        self.assertTrue(crawl.is_blocklisted("Play"))

    def test_toggles_sliders_rows_never(self):
        for kind in ("toggle", "slider", "item", "input"):
            self.assertFalse(crawl.may_activate(kind, "Ver detalles"))

    def test_buttons_only_if_they_open_something(self):
        self.assertTrue(crawl.may_activate("button", "Ajustar los colores de la pantalla"))
        self.assertTrue(crawl.may_activate("button", "Ver perfil"))
        self.assertFalse(crawl.may_activate("button", "Vista avanzada"))
        self.assertFalse(crawl.may_activate("button", "Verlo todo"))  # "Ver" as a whole word

    def test_buttons_only_if_they_open_something_english(self):
        self.assertTrue(crawl.may_activate("button", "Adjust Display Colors"))
        self.assertTrue(crawl.may_activate("button", "View Profile"))
        self.assertTrue(crawl.may_activate("button", "Manage"))
        self.assertFalse(crawl.may_activate("button", "Advanced view"))
        self.assertFalse(crawl.may_activate("button", "Viewer"))  # "View" as a whole word

    def test_dropdowns_and_navigation_allowed(self):
        self.assertTrue(crawl.may_activate("dropdown", "Nativa (3840x2160)"))
        self.assertTrue(crawl.may_activate("nav", "CSS Loader"))

    def test_slug(self):
        self.assertEqual(crawl.slug("Pantalla › Resolución máxima"), "pantalla-resolucion-maxima")


class GameOptInTest(unittest.TestCase):
    """Launching a game is opt-in: without --game / NIER_CRAWL_GAME nothing is run or closed."""

    def crawler(self, game=None):
        c = crawl.Crawler(tempfile.mkdtemp(), game=game)
        c.js = mock.Mock(side_effect=AssertionError("no debe tocar Steam"))
        return c

    def test_in_game_area_skipped_without_opt_in(self):
        c = self.crawler()
        c.area_juego_en_curso()
        c.stop_game()
        c.js.assert_not_called()
        self.assertEqual(len(c.skipped), 1)
        self.assertEqual(c.skipped[0]["area"], "juego-en-curso")
        self.assertIn("--game", c.skipped[0]["reason"])
        self.assertIsNone(c.game_started)

    def test_not_installed_game_is_not_launched(self):
        c = self.crawler(game=42)
        c.js = mock.Mock(return_value=[7, 8])
        c.area_juego_en_curso()
        self.assertFalse(any("RunGame" in str(call) for call in c.js.call_args_list))
        self.assertIn("no está instalado", c.skipped[0]["reason"])

    def test_page_game_is_first_installed_unless_chosen(self):
        c = self.crawler()
        c.js = mock.Mock(return_value=[7, 8])
        self.assertEqual(c._appid(), 7)
        c.game = 8
        self.assertEqual(c._appid(), 8)

    def test_flag_and_env(self):
        self.assertIsNone(crawl.parse_args([], env={}).game)
        self.assertEqual(crawl.parse_args(["--game", "123"], env={}).game, 123)
        self.assertEqual(crawl.parse_args([], env={"NIER_CRAWL_GAME": "55"}).game, 55)
        self.assertEqual(crawl.parse_args(["--game", "1"], env={"NIER_CRAWL_GAME": "55"}).game, 1)


if __name__ == "__main__":
    unittest.main()
