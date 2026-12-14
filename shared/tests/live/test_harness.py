"""Smoke test of the live harness: the theme is loaded and CSS Loader reports no errors."""
from shared.dev.tools import steam
from shared.tests.live.base import LiveTestCase


class HarnessTest(LiveTestCase):
    def test_theme_loaded_without_errors(self):
        self.assertEqual(steam.css_loader("get_last_load_errors")["fails"], [])
        self.assertTrue(steam.theme_active())
