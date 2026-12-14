"""Offline tests of the gallery tool's pure parts: plan, option restore logic, image encoding."""
import io
import json
import unittest
from unittest import mock

from shared.tests.helpers import REPO, SHARED, THEME
from shared.dev.tools import gallery
from shared.dev.tools.privacy_check import jpeg_has_marker

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None


class PlanTest(unittest.TestCase):
    def test_files_match_the_readme_gallery(self):
        readme = (REPO / "README.md").read_text(encoding="utf-8")
        files = [s.file for s in gallery.SHOTS]
        self.assertEqual(len(files), 11)
        for f in files:
            self.assertIn(f"screenshots/{f}", readme)
        self.assertEqual(sorted(files), sorted(p.name for p in (REPO / "screenshots").glob("*.jpg")))

    def test_every_shot_has_a_surface(self):
        g = gallery.Gallery.__new__(gallery.Gallery)
        for s in gallery.SHOTS:
            self.assertTrue(callable(g.surface(s)), s.file)

    def test_select_by_stem_number_or_word(self):
        for name in ("10-toast", "10", "toast", "10-toast.jpg", " TOAST "):
            self.assertEqual([s.file for s in gallery.select(name)], ["10-toast.jpg"], name)
        self.assertEqual([s.file for s in gallery.select("1")], ["01-inicio.jpg"])
        self.assertEqual([s.file for s in gallery.select("caratulas,inicio")],
                         ["01-inicio.jpg", "11-caratulas.jpg"])  # gallery order
        self.assertEqual(len(gallery.select(None)), 11)

    def test_select_unknown_fails(self):
        with self.assertRaises(ValueError):
            gallery.select("tienda")

    def test_menu_does_not_match_context_menu(self):
        self.assertEqual([s.file for s in gallery.select("menu")], ["04-menu.jpg"])

    def test_dry_run_lists_setup_each_shot_and_restore(self):
        lines = gallery.plan_lines(gallery.select("toast"))
        text = "\n".join(lines)
        self.assertTrue(lines[0].startswith("preparar"))
        self.assertIn("10-toast.jpg", text)
        self.assertIn("TestDownloadComplete(250900)", text)
        self.assertNotIn("01-inicio.jpg", text)
        self.assertIn("devolver cada opción a su valor original", text)

    def test_dry_run_touches_nothing(self):
        with mock.patch.object(gallery, "Gallery") as g, \
                mock.patch("builtins.print") as out:
            self.assertEqual(gallery.main(["--dry-run"]), 0)
        g.assert_not_called()
        self.assertIn("11-caratulas.jpg", out.call_args[0][0])

    def test_bad_only_exits_2(self):
        with mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(gallery.main(["--only", "nada", "--dry-run"]), 2)


class OptionsTest(unittest.TestCase):
    THEMES = [{"name": "Otro", "patches": [{"name": "X", "value": "a"}]},
              {"name": "NieR-Automata", "patches": [
                  {"name": "Carátulas", "value": "Paleta NieR", "default": "Sepia"},
                  {"name": "Glitch al enfocar", "value": "Yes", "default": "Yes"}]}]

    def test_defaults_come_from_theme_json(self):
        theme = json.loads((THEME / "theme.json").read_text(encoding="utf-8"))
        d = gallery.theme_defaults(theme)
        self.assertEqual(d["Carátulas"], "Sepia")
        self.assertEqual(set(d), set(theme["patches"]))

    def test_current_values_of_the_theme(self):
        self.assertEqual(gallery.current_values(self.THEMES),
                         {"Carátulas": "Paleta NieR", "Glitch al enfocar": "Yes"})

    def test_current_values_missing_theme_or_value(self):
        with self.assertRaises(ValueError):
            gallery.current_values([{"name": "Otro", "patches": []}])
        with self.assertRaises(ValueError):
            gallery.current_values([{"name": "NieR-Automata", "patches": [{"name": "A"}]}])

    def test_changes_only_what_differs(self):
        current = {"A": "1", "B": "2", "C": "3"}
        self.assertEqual(gallery.changes({"A": "1", "B": "9", "C": "8"}, current),
                         [("B", "9"), ("C", "8")])
        self.assertEqual(gallery.changes(current, current), [])
        self.assertEqual(gallery.changes({"Z": "1"}, current), [])  # unknown option: left alone

    def test_round_trip_restores_the_original(self):
        original = {"A": "x", "B": "y"}
        defaults = {"A": "x", "B": "z"}
        state = dict(original)
        for n, v in gallery.changes(defaults, state):
            state[n] = v
        self.assertEqual(state, defaults)
        for n, v in gallery.changes(original, state):
            state[n] = v
        self.assertEqual(state, original)


class RestoreTest(unittest.TestCase):
    def test_every_step_runs_and_errors_are_collected(self):
        calls = []

        def boom():
            calls.append("boom")
            raise OSError("x")
        errors = gallery.run_restore([("uno", boom), ("dos", lambda: calls.append("dos"))])
        self.assertEqual(calls, ["boom", "dos"])
        self.assertEqual(len(errors), 1)
        self.assertIn("uno", errors[0])

    def _fake(self, original, fail_shot=False):
        """A Gallery whose Steam is a dict of option values; records every action."""
        g = gallery.Gallery.__new__(gallery.Gallery)
        state = {"values": dict(original), "log": []}
        g.log = lambda *a: None
        g.work = mock.MagicMock()
        g.written, g.failed, g.original, g.terms = [], [], None, []
        g.running = lambda: []
        g.read_values = lambda: dict(state["values"])
        g.steam = mock.Mock()
        g.steam._set_patch.side_effect = lambda n, v: state["values"].__setitem__(n, v)
        g.steam.navigate.side_effect = lambda p: state["log"].append(("navigate", p))
        g.load_terms = lambda: None
        g.privacy_on = lambda: state["log"].append("privacy_on")
        g.privacy_off = lambda: state["log"].append("privacy_off")
        g.close_ui = lambda: state["log"].append("close_ui")

        def surface(shot):
            def fn():
                state["log"].append(("shot", dict(state["values"])))
                if fail_shot:
                    raise RuntimeError("falló")
                return "im"
            return fn
        g.surface = surface
        g.write = lambda shot, im: g.written.append(shot.file)
        return g, state

    def test_run_uses_defaults_and_restores_the_user_values(self):
        defaults = gallery.theme_defaults(json.loads((THEME / "theme.json").read_text(encoding="utf-8")))
        original = dict(defaults, **{"Carátulas": "Paleta NieR", "Trama de fondo": "Yes"})
        g, state = self._fake(original)
        self.assertEqual(g.run(gallery.select("inicio")), 0)
        shot_values = [e[1] for e in state["log"] if isinstance(e, tuple) and e[0] == "shot"][0]
        self.assertEqual(shot_values, defaults)
        self.assertEqual(state["values"], original)
        self.assertIn("privacy_off", state["log"])
        self.assertEqual(state["log"][-1], ("navigate", "/library/home"))

    def test_restore_runs_even_if_a_shot_fails(self):
        original = {"Carátulas": "Color original"}
        g, state = self._fake(original, fail_shot=True)
        self.assertEqual(g.run(gallery.select("inicio,menu")), 1)
        self.assertEqual(len(g.failed), 2)
        self.assertEqual(state["values"], original)
        self.assertIn("privacy_off", state["log"])
        self.assertEqual(state["log"][-1], ("navigate", "/library/home"))

    def test_no_game_running_no_capture_but_still_restores(self):
        g, state = self._fake({"Carátulas": "Sepia"})
        g.running = lambda: [250900]
        self.assertEqual(g.run(gallery.select("inicio")), 1)
        self.assertFalse(any(isinstance(e, tuple) and e[0] == "shot" for e in state["log"]))
        self.assertIn("privacy_off", state["log"])

    def test_keys_are_followed_by_steam_default_glyphs(self):
        """Keys switch the help strip to keyboard glyphs; before the next capture a virtual
        pad is plugged in and out with no input, which puts back STEAM / A / B."""
        g = gallery.Gallery.__new__(gallery.Gallery)
        g.running = lambda: []
        g.steam = mock.MagicMock()
        g.wait_no_toast = lambda: None
        g.keyed = False
        pg = mock.Mock()
        with mock.patch.object(gallery.time, "sleep"):
            g.default_glyphs()
            g.steam.virtual_gamepad.assert_not_called()
            g.key(pg, "down")
            g.default_glyphs()
            g.steam.virtual_gamepad.assert_called_once_with(first_input=None)
            g.default_glyphs()  # nothing typed since: no second pad
            g.steam.virtual_gamepad.assert_called_once()

    def test_wait_still_returns_after_two_quiet_reads(self):
        g = gallery.Gallery.__new__(gallery.Gallery)
        pg = mock.Mock()
        pg.eval.side_effect = [2, 0, 1, 0, 0, "never read"]
        with mock.patch.object(gallery.time, "sleep"):
            g.wait_still(pg)
        self.assertEqual(pg.eval.call_count, 5)

    def test_wait_no_toast_waits_for_the_late_toast_to_come_and_go(self):
        g = gallery.Gallery.__new__(gallery.Gallery)
        g.toasts = mock.Mock()
        g.toasts.eval.side_effect = [False, False, True, True, True, False, "never read"]
        with mock.patch.object(gallery.time, "sleep"):
            g.wait_no_toast()
        self.assertEqual(g.toasts.eval.call_count, 6)

    def test_key_refuses_while_a_game_runs(self):
        g = gallery.Gallery.__new__(gallery.Gallery)
        g.running = lambda: [250900]
        pg = mock.Mock()
        with self.assertRaises(gallery.GameRunning):
            g.key(pg, "esc")
        pg.key.assert_not_called()


class PrivacyTermsTest(unittest.TestCase):
    def test_terms_unique_long_enough_longest_first(self):
        t = gallery.private_terms(["Ana", "ab", " ana ", "Ana María", ""], ["secreto@x"])
        self.assertEqual(t, ["Ana María", "secreto@x", "Ana"])

    def test_mask_hides_the_term(self):
        self.assertNotIn("ecreto", gallery.mask("secreto"))

    def test_privacy_css_is_present(self):
        css = (SHARED / "dev" / "tools" / "privacy_mode.css").read_text(encoding="utf-8")
        self.assertIn("avatar", css)
        self.assertIn("[data-nier-redact]", gallery.REDACT_CSS)


@unittest.skipIf(Image is None, "hace falta Pillow")
class EncodingTest(unittest.TestCase):
    def test_full_screen_is_1920_wide(self):
        im = gallery.fit_full(Image.new("RGB", (3840, 2160), (200, 190, 170)))
        self.assertEqual(im.size, (1920, 1080))
        self.assertEqual(gallery.fit_full(Image.new("RGBA", (1920, 1080))).mode, "RGB")

    def test_toast_is_the_bottom_right_quarter_at_1_to_1(self):
        src = Image.new("RGB", (3840, 2160), (0, 0, 0))
        src.paste((255, 0, 0), (1920, 1080, 3840, 2160))
        im = gallery.crop_toast(src)
        self.assertEqual(im.size, (1920, 1080))
        self.assertEqual(im.getpixel((0, 0)), (255, 0, 0))

    def test_covers_composition_size(self):
        ims = [Image.new("RGB", (3840, 2160), c) for c in ((255, 0, 0), (0, 255, 0), (0, 0, 255))]
        out = gallery.compose_covers(ims, ["A", "B", "C"])
        self.assertEqual(out.size, (1920, 1000))
        self.assertEqual(out.getpixel((300, 500)), (255, 0, 0))
        self.assertEqual(out.getpixel((640, 500)), gallery.INK)  # gutter
        self.assertEqual(out.getpixel((1600, 500)), (0, 0, 255))

    def test_cover_crop_keeps_the_panel_shape_and_skips_the_help_strip(self):
        """The crop is only scaled, never stretched, into its panel, and it stops above the
        bottom help strip (which starts at about 94% of the screen height)."""
        left, top, width, bottom = gallery.COVER_CROP
        crop_ratio = (width * 3840) / ((bottom - top) * 2160)
        panel_ratio = gallery.COVER_PANEL[0] / gallery.COVER_PANEL[1]
        self.assertAlmostEqual(crop_ratio, panel_ratio, places=2)
        self.assertLessEqual(bottom, 0.93)
        self.assertGreaterEqual(top, 0.05)  # below the clock header
        self.assertLessEqual(left + width, 1.0)

    def test_jpeg_has_marker_and_fits_the_limit(self):
        noisy = Image.effect_noise((1920, 1080), 90).convert("RGB")
        data = gallery.encode_jpeg(noisy)
        self.assertLessEqual(len(data), gallery.MAX_BYTES)
        self.assertTrue(jpeg_has_marker(data))
        self.assertEqual(Image.open(io.BytesIO(data)).size, (1920, 1080))

    def test_quality_drops_until_it_fits(self):
        noisy = Image.effect_noise((1920, 1080), 90).convert("RGB")
        big = gallery.encode_jpeg(noisy, limit=10 << 20)
        small = gallery.encode_jpeg(noisy, limit=len(big) - 1)
        self.assertLess(len(small), len(big))

    def test_impossible_limit_raises(self):
        with self.assertRaises(ValueError):
            gallery.encode_jpeg(Image.new("RGB", (64, 64)), limit=10)


if __name__ == "__main__":
    unittest.main()
