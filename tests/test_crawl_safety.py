"""The crawler's activation rules (no Steam needed): it never presses a blocklisted control,
a toggle, a slider or a list row, and only presses buttons that open something."""
import unittest

import tests.helpers  # noqa: F401
from dev.tools import crawl


class BlocklistTest(unittest.TestCase):
    def test_never_presses_blocklisted(self):
        for text in ("Apagar", "Reiniciar", "Suspender", "Formatear tarjeta SD",
                     "Buscar actualizaciones", "Cerrar sesión", "Cambiar a Escritorio",
                     "Desinstalar", "Eliminar de Favoritos", "Restablecer", "Borrar caché",
                     "Reparar carpeta", "Salir del juego", "Instalar", "Actualizar", "Comprar",
                     "Aceptar", "Confirmar", "Enviar", "Activar", "Desactivar", "JUGAR",
                     "cerrar SESION", "Ver y desinstalar"):
            for kind in ("button", "dropdown", "nav"):
                self.assertFalse(crawl.may_activate(kind, text), f"{kind} {text!r}")

    def test_whole_words_only(self):
        self.assertFalse(crawl.is_blocklisted("Actualizaciones automáticas"))
        self.assertFalse(crawl.is_blocklisted("Desactivado"))
        self.assertFalse(crawl.is_blocklisted("3840x2160@60"))

    def test_toggles_sliders_rows_never(self):
        for kind in ("toggle", "slider", "item", "input"):
            self.assertFalse(crawl.may_activate(kind, "Ver detalles"))

    def test_buttons_only_if_they_open_something(self):
        self.assertTrue(crawl.may_activate("button", "Ajustar los colores de la pantalla"))
        self.assertTrue(crawl.may_activate("button", "Ver perfil"))
        self.assertFalse(crawl.may_activate("button", "Vista avanzada"))
        self.assertFalse(crawl.may_activate("button", "Verlo todo"))  # "Ver" as a whole word

    def test_dropdowns_and_navigation_allowed(self):
        self.assertTrue(crawl.may_activate("dropdown", "Nativa (3840x2160)"))
        self.assertTrue(crawl.may_activate("nav", "CSS Loader"))

    def test_slug(self):
        self.assertEqual(crawl.slug("Pantalla › Resolución máxima"), "pantalla-resolucion-maxima")


if __name__ == "__main__":
    unittest.main()
