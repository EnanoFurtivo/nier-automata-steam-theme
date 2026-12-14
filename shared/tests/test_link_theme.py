"""shared/dev/link_theme.py, against a temporary themes folder (never ~/homebrew/themes)."""
import os
import tempfile
import unittest

from shared.tests.helpers import BIGPICTURE, DESKTOP

import link_theme


class LinkThemeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.themes = os.path.join(self._tmp.name, "themes")

    def tearDown(self):
        self._tmp.cleanup()

    def test_links_by_theme_name(self):
        for theme, folder, name in (("bigpicture", BIGPICTURE, "NieR-Automata"),
                                    ("desktop", DESKTOP, "NieR-Automata Desktop")):
            dest, _ = link_theme.link(theme, self.themes)
            self.assertEqual(dest, os.path.join(self.themes, name))
            self.assertEqual(os.path.realpath(dest), os.path.realpath(folder))
            # fonts/ and art/ resolve inside the linked theme folder
            self.assertTrue(os.path.isfile(os.path.join(dest, "fonts", "MPLUS1p-Regular.woff2")))
            self.assertTrue(os.path.isfile(os.path.join(dest, "art", "backdrop.svg")))

    def test_replaces_old_link(self):
        os.makedirs(self.themes)
        os.symlink(self._tmp.name, os.path.join(self.themes, "NieR-Automata"))
        dest, _ = link_theme.link("bigpicture", self.themes)
        self.assertEqual(os.path.realpath(dest), os.path.realpath(BIGPICTURE))

    def test_leaves_real_folder_alone(self):
        real = os.path.join(self.themes, "NieR-Automata Desktop")
        os.makedirs(real)
        with self.assertRaises(RuntimeError):
            link_theme.link("desktop", self.themes)
        self.assertFalse(os.path.islink(real))


if __name__ == "__main__":
    unittest.main()
