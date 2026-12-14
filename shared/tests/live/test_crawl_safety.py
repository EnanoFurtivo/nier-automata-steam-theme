"""The coverage crawler on the real Steam (Task 12, step 1): it opens a real Settings dropdown
and closes it with Esc leaving the value as it was, and while walking real pages it refuses
every control whose text is on the blocklist (power menu entries, Settings action buttons).
Screenshots are stubbed out; in the walks, the crawler's own "press" actions are replaced by
recorders, so nothing is opened or activated: only its decisions are checked."""
import json
import tempfile
import time

from shared.dev.tools import crawl, steam
from shared.tests.live.test_screens import ScreenCase


class Recorder(crawl.Crawler):
    """Crawler with screenshots stubbed and every activation recorded instead of performed."""

    def __init__(self, out, dry=True):
        super().__init__(out)
        self.shots, self.keys, self.pressed, self.dropdowns = [], [], [], []
        self.dry = dry

    def shot(self, area, item, suffix="", settle=None):
        self.shots.append((item, suffix))

    def key(self, pg, name, wait=0.35):
        self.keys.append(name)
        super().key(pg, name, wait)

    def press_button(self, pg, area, item):
        self.pressed.append(item)

    def open_dropdown(self, pg, area, item):
        self.dropdowns.append(item)
        if not self.dry:
            super().open_dropdown(pg, area, item)


class CrawlSafetyTest(ScreenCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_dropdown_opened_without_changing_value(self):
        c = Recorder(self.tmp.name, dry=False)
        steam.navigate("/settings/display")
        time.sleep(2)
        state0 = self.bp.eval(crawl.STATE_JS)
        self.bp_press("right")
        for _ in range(20):  # Down only moves the focus
            f = c.focus(self.bp)
            if f and f["kind"] == "dropdown":
                break
            self.bp_press("down", wait=0.35)
        self.assertEqual(f["kind"], "dropdown", "no hay desplegable en Pantalla")
        before = f["text"]
        c.open_dropdown(self.bp, "test", f"Pantalla › {f['label']}")
        self.assertIn(("Pantalla › " + f["label"], "-abierto"), c.shots, f"la lista no se abrió: {c.skipped}")
        self.assertEqual(c.alerts, [])
        self.assertEqual(c.skipped, [])
        self.assertIn("esc", c.keys)
        self.assertFalse(c.menu_open(self.bp), "la lista quedó abierta")
        self.assertEqual(c.focus(self.bp)["text"], before)
        self.assertEqual(self.bp.eval(crawl.STATE_JS), state0, "cambió un valor")

    def test_power_menu_entries_never_activated(self):
        c = Recorder(self.tmp.name)
        steam.page(steam.SHARED).eval("DFL.Navigation.OpenPowerMenu()")
        time.sleep(1.5)
        texts = c.js(self.bp, f"[...document.querySelectorAll({json.dumps(crawl.MENU)})]"
                              ".map(e => e.innerText.trim()).filter(Boolean)")
        blocked = [t for t in texts if crawl.is_blocklisted(t)]
        self.assertGreaterEqual(len(blocked), 2, f"el menú de apagado no muestra Apagar/Reiniciar: {texts}")
        for t in texts:
            for kind in ("menuitem", "button", "nav", "dropdown"):
                if crawl.is_blocklisted(t):
                    self.assertFalse(crawl.may_activate(kind, t), f"{kind} {t!r}")
        c.walk_rows(self.bp, "test", "apagado")
        self.assertEqual(set(c.keys) - {"down"}, set(), f"teclas distintas de Abajo: {c.keys}")
        self.assertEqual(c.pressed, [])
        self.assertTrue(c.menu_open(self.bp), "el menú de apagado se cerró solo (¿se activó algo?)")

    def test_settings_action_buttons_refused(self):
        """Walk a real Settings page with action buttons: blocklisted ones are skipped with the
        reason and never handed to press_button."""
        c = Recorder(self.tmp.name)
        seen = []
        for page in ("/settings/system",):  # "Buscar actualizaciones" lives here
            steam.navigate(page)
            time.sleep(2)
            self.bp_press("right")
            c.walk_rows(self.bp, "test", page, max_steps=40)
            seen += [s for s in c.skipped if s["reason"] == "texto en la lista negra"]
            steam.navigate("/library/home")
            time.sleep(1)
        for item in c.pressed:
            self.assertFalse(crawl.is_blocklisted(item.split(" › ")[-1]), f"se habría pulsado {item!r}")
        self.assertEqual(c.alerts, [])
        if not seen:
            self.skipTest("ninguna de esas páginas mostró un botón de la lista negra")
