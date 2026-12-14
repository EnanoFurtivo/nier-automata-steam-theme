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

    def test_display_name_and_its_words_are_terms(self):
        """Settings and Quick access show only part of the display's stored name, so each of
        its words with a letter (3+ characters) is a term too; bare numbers are not."""
        t = gallery.device_terms(["HDMI-A-1 ACME Vista 27\"XQ81 9"])
        self.assertEqual(t, ["HDMI-A-1 ACME Vista 27\"XQ81 9", "HDMI-A-1", "ACME", "Vista",
                             "27\"XQ81"])
        self.assertEqual(gallery.device_terms(["", None, "  "]), [])

    def test_names_js_reads_the_display_name(self):
        self.assertIn("strDisplayName", gallery.NAMES_JS)
        self.assertIn("device: []", gallery.NAMES_JS)

    def test_redaction_outranks_the_themes_important_colours(self):
        """A theme rule with `color: … !important` and more classes beat the plain
        [data-nier-redact] rule and left a friend's name legible on the ink: the rule now
        carries two ids' worth of specificity and clears the text fill too."""
        css = gallery.REDACT_CSS
        self.assertIn("[data-nier-redact]:not(#nier-a):not(#nier-b) *", css)
        self.assertIn("-webkit-text-fill-color: transparent !important", css)

    def test_a_name_inside_a_longer_line_is_inked_alone_and_put_back(self):
        """Settings shows the display's name inside one text node with its label ("Escala de
        pantalla: <name>"): inking the whole element painted a full-width bar. The node is
        split for the capture and the original node put back by privacy_off."""
        self.assertIn("__nierSplits", gallery.REDACT_JS)
        self.assertIn("replaceWith", gallery.REDACT_JS)
        self.assertIn("__nierSplits", gallery.UNREDACT_JS)
        self.assertIn("insertBefore(r.orig", gallery.UNREDACT_JS)

    def test_short_terms_count_only_as_whole_words_in_both_scripts(self):
        """A friend's 4-letter name inked the "medi" of the menu's "Multimedia". The redaction
        and the leak check share one matcher, so they never disagree on what is a name."""
        for js in (gallery.REDACT_JS, gallery.LEAKS_JS):
            self.assertIn(gallery.TERM_HITS_JS, js)
            self.assertNotIn("s.includes(x)", js)
        self.assertIn("x.length < 5", gallery.TERM_HITS_JS)
        self.assertNotIn("%", gallery.TERM_HITS_JS)  # both scripts are %-formatted

    def test_leak_check_flags_text_still_painted_under_the_ink(self):
        self.assertIn("webkitTextFillColor", gallery.LEAKS_JS)
        self.assertIn("'bajo la tinta'", gallery.LEAKS_JS)


class ToastTimingTest(unittest.TestCase):
    def _fake(self, shown):
        """A Gallery whose toasts window answers `shown` in turn; records the order of events."""
        g = gallery.Gallery.__new__(gallery.Gallery)
        log = []
        g.running = lambda: []
        g.keyed = True
        g.go = lambda path, wait=2.0: log.append(("go", path))
        g.default_glyphs = lambda: log.append("glyphs")
        reads = iter(shown)
        g.toast_shown = lambda: log.append("read") or next(reads)
        g.wait_still = lambda pg, timeout=10: log.append("still")
        g.wait_toast_settled = lambda timeout=3: log.append("settled")
        g.wait_toasts_quiet = lambda quiet=8.0, timeout=60: log.append("quiet")
        g.toast_is_test = lambda: log.append("is test") or True
        g.sh = mock.Mock()
        g.sh.eval.side_effect = lambda js, **kw: log.append("notify") if "TestDownload" in js else None
        g.bp, g.toasts = mock.Mock(), mock.Mock()
        g.privacy_on = lambda: log.append("privacy")
        g.capture = lambda tag, pages=None, toast=False: log.append(("capture", toast)) or "im"
        return g, log

    def test_toast_slot_clears_the_pad_toasts_before_the_test_notification(self):
        """The pad plugged in for Steam's default glyphs makes its own toasts; the slot used to
        wait those out after triggering the test notification, so the capture missed it and
        the next slot (covers) caught it instead."""
        g, log = self._fake([False, True])
        with mock.patch.object(gallery, "crop_toast", lambda im: im), \
                mock.patch.object(gallery.time, "sleep"):
            self.assertEqual(g.s_toast(), "im")
        # glyphs first, then a quiet spell with no toast (the pad's "Control desconectado"
        # comes ~6 s after "conectado"), notify, wait until a toast is up (False, True), let
        # its slide-in end, make sure it is the test one, capture with the toast allowed.
        # Not wait_still on the toasts window: the toast runs a finite animation for as long as
        # it is up (~6.7 s), so "no animation left" meant "the toast is gone".
        self.assertEqual(log, [("go", "/library/home"), "glyphs", "quiet", "notify",
                               "read", "read", "settled", "is test", "privacy",
                               ("capture", True)])

    def test_toast_slot_refuses_another_toast(self):
        g, log = self._fake([True])
        g.toast_is_test = lambda: False
        with mock.patch.object(gallery.time, "sleep"), self.assertRaises(RuntimeError):
            g.s_toast()
        self.assertNotIn(("capture", True), log)

    def test_quiet_means_no_toast_for_the_whole_spell(self):
        g = gallery.Gallery.__new__(gallery.Gallery)
        clock = iter([0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 99])
        reads = iter([True, False, True, False, False, False, False, False, False, False,
                      False, False, False, False])
        g.toast_shown = lambda: next(reads)
        with mock.patch.object(gallery.time, "sleep"), \
                mock.patch.object(gallery.time, "time", lambda: next(clock)):
            g.wait_toasts_quiet(quiet=8.0)
        self.assertEqual(next(reads), False)  # stopped 8 s after the last toast (t=3 → t=11)

    def test_toast_settles_when_its_box_holds_for_two_reads(self):
        g = gallery.Gallery.__new__(gallery.Gallery)
        g.toasts = mock.Mock()
        g.toasts.eval.side_effect = [None, [1500, 900, 300, 20], [1420, 900, 300, 20],
                                     [1420, 900, 300, 20], "never read"]
        with mock.patch.object(gallery.time, "sleep"):
            g.wait_toast_settled()
        self.assertEqual(g.toasts.eval.call_count, 4)

    def test_other_captures_wait_for_any_toast_to_go(self):
        g, log = self._fake([True, True, False])
        with mock.patch.object(gallery.time, "sleep"):
            g.wait_toasts_gone()
        self.assertEqual(log, ["read", "read", "read"])


class SurfaceOrderTest(unittest.TestCase):
    """The order of the steps inside the game page and keyboard slots (Steam faked)."""

    def _fake(self, evals):
        g = gallery.Gallery.__new__(gallery.Gallery)
        log = []
        g.go = lambda path, wait=2.0: log.append(("go", path))
        g.default_glyphs = lambda: log.append("glyphs")
        g.capture = lambda tag, pages=None, toast=False: log.append(("capture", tag)) or "im"
        g.steam = mock.Mock()
        g.steam.wait_for = lambda pg, js, timeout=5: log.append("wait tab") or True
        g.bp, g.sh = mock.Mock(), mock.Mock()
        g.bp.eval.side_effect = lambda js, **kw: log.append(("bp", js)) or evals(js)
        g.sh.eval.side_effect = lambda js, **kw: log.append(("sh", js))
        return g, log

    def test_game_page_is_its_own_game_on_the_info_tab(self):
        """Isaac (the toast and properties game) has 480 h and five friends who played it
        recently; the page slot shows another game, on the tab with no friends."""
        steps = "\n".join(gallery.select("juego")[0].steps)
        self.assertIn(f"/library/app/{gallery.PAGE_GAME}", steps)
        self.assertNotEqual(gallery.PAGE_GAME, gallery.GAME)
        tips = iter([True, True, False])
        g, log = self._fake(lambda js: next(tips) if js == gallery.REMOTE_TIP_JS else True)
        with mock.patch.object(gallery.time, "sleep"), \
                mock.patch.object(gallery, "fit_full", side_effect=lambda im: im):
            self.assertEqual(g.s_juego(), "im")
        self.assertEqual(log[0], ("go", f"/library/app/{gallery.PAGE_GAME}"))
        self.assertIn(json.dumps(gallery.PAGE_TAB), log[1][1])  # the tab click
        self.assertEqual(log[2], "wait tab")
        self.assertEqual(log.count(("bp", gallery.REMOTE_TIP_JS)), 3)
        self.assertEqual(log[-1], ("capture", "juego"))

    def test_game_page_refuses_a_tip_that_stays(self):
        g, log = self._fake(lambda js: True)
        clock = iter(range(0, 1000, 5))
        with mock.patch.object(gallery.time, "sleep"), \
                mock.patch.object(gallery.time, "time", side_effect=lambda: next(clock)):
            with self.assertRaises(RuntimeError):
                g.s_juego()
        self.assertNotIn(("capture", "juego"), log)

    def test_keyboard_opens_after_the_glyphs_pad(self):
        """A pad plugged in or out while the keyboard is open leaves two blue trackpad
        cursors on it: the glyphs pad goes first, then the keyboard."""
        g, log = self._fake(lambda js: 0)
        with mock.patch.object(gallery.time, "sleep"), \
                mock.patch.object(gallery, "fit_full", side_effect=lambda im: im):
            self.assertEqual(g.s_teclado(), "im")
        shown = log.index(("sh", gallery.KBD_JS % "SetVirtualKeyboardVisible"))
        self.assertLess(log.index("glyphs"), shown)
        self.assertLess(shown, log.index(("bp", gallery.KBD_CURSORS_JS)))
        self.assertEqual(log[-1], ("capture", "teclado"))

    def test_keyboard_refuses_trackpad_cursors(self):
        g, log = self._fake(lambda js: 2 if js == gallery.KBD_CURSORS_JS else None)
        with mock.patch.object(gallery.time, "sleep"):
            with self.assertRaises(RuntimeError):
                g.s_teclado()
        self.assertNotIn(("capture", "teclado"), log)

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
