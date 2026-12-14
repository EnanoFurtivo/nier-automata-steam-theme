"""shared/dev/area_check.py: which branch owns which path, and the diff it checks."""
import contextlib
import io
import os
import subprocess
import tempfile
import unittest

import shared.tests.helpers  # noqa: F401  (puts shared/dev on sys.path)

import area_check

GIT_ENV = {
    "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@users.noreply.github.com",
    "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@users.noreply.github.com",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
}


class OwnerTests(unittest.TestCase):
    def test_owners(self):
        cases = {
            "bigpicture/css/base.css": "bigpicture", "bigpicture/fonts": "bigpicture",
            "desktop/theme.json": "desktop", "audio/menu-music/pack.json": "audio",
            "shared/dev/build.py": "shared", "README.md": "shared", "LICENSE": "shared",
            ".github/workflows/combine.yml": "shared", "screenshots/01-inicio.jpg": "shared",
            "bigpicture-notes.md": "shared", "audiox/a": "shared",
        }
        for path, area in cases.items():
            self.assertEqual(area_check.owner(path), area, path)

    def test_store_owners(self):
        cases = {
            "desktop/dev/src/store/store.css": "storepages-desktop",
            "desktop/dev/src/store/generated/store-assets.css": "storepages-desktop",
            "desktop/css/store/store.css": "storepages-desktop",
            "desktop/css/store/generated/store-assets.css": "storepages-desktop",
            "desktop/dev/store/store_fonts.py": "storepages-desktop",
            "bigpicture/dev/src/store/store.css": "storepages-bigpicture",
            "bigpicture/css/store/store.css": "storepages-bigpicture",
            "bigpicture/dev/store/tool.py": "storepages-bigpicture",
            # theme.json, the theme's other files and look-alike names stay with the theme
            "desktop/theme.json": "desktop", "bigpicture/theme.json": "bigpicture",
            "desktop/css/base.css": "desktop", "desktop/dev/build.py": "desktop",
            "desktop/dev/src/storefront.css": "desktop", "desktop/css/store.css": "desktop",
            "desktop/dev/store_fonts.py": "desktop", "bigpicture/css/storex/a.css": "bigpicture",
            # store folders only count under the theme folders
            "shared/dev/store/x.py": "shared", "css/store/a.css": "shared",
        }
        for path, area in cases.items():
            self.assertEqual(area_check.owner(path), area, path)

    def test_store_lanes_and_themes_exclude_each_other(self):
        store = ["desktop/dev/src/store/store.css", "desktop/css/store/store.css",
                 "desktop/dev/store/store_fonts.py"]
        theme = ["desktop/theme.json", "desktop/css/base.css", "desktop/dev/src/base.css"]
        other = ["bigpicture/css/store/store.css", "shared/dev/build.py"]
        self.assertEqual(area_check.outside("storepages-desktop", store + theme + other), theme + other)
        self.assertEqual(area_check.outside("desktop", store + theme + other), store + other)
        self.assertEqual(area_check.outside("storepages-bigpicture", store + theme + other),
                         store + theme + other[1:])
        # beta branches keep their whole theme folder, store included
        self.assertEqual(area_check.outside("beta-desktop", store + theme + other), other)

    def test_deck_lane(self):
        deck = ["bigpicture/dev/src/deck/deck.css", "bigpicture/css/deck/deck.css",
                "bigpicture/dev/deck/measure.py"]
        theme = ["bigpicture/theme.json", "bigpicture/css/base.css", "bigpicture/dev/src/decks.css",
                 "bigpicture/css/deckx/a.css"]
        store = ["bigpicture/css/store/store.css"]
        other = ["desktop/css/deck/x.css", "shared/dev/build.py"]
        for p in deck:
            self.assertEqual(area_check.owner(p), "deck", p)
        for p in theme:
            self.assertEqual(area_check.owner(p), "bigpicture", p)
        self.assertEqual(area_check.owner(other[0]), "desktop")
        everything = deck + theme + store + other
        self.assertEqual(area_check.outside("deck", everything), theme + store + other)
        self.assertEqual(area_check.outside("bigpicture", everything), deck + store + other)
        self.assertEqual(area_check.outside("storepages-bigpicture", everything), deck + theme + other)
        # beta-bigpicture keeps the whole folder, deck and store included
        self.assertEqual(area_check.outside("beta-bigpicture", everything), other)

    def test_owners_cli(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = area_check.main(["--owners"], stdin=io.StringIO(
                "desktop/css/store/store.css\n\nbigpicture/css/base.css\nREADME.md\n"))
        self.assertEqual(status, 0)
        self.assertEqual(out.getvalue(), "storepages-desktop\tdesktop/css/store/store.css\n"
                         "bigpicture\tbigpicture/css/base.css\nshared\tREADME.md\n")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(area_check.main(["--owner"]), 2)

    def test_outside(self):
        paths = ["bigpicture/css/a.css", "shared/dev/build.py", "README.md", "desktop/x"]
        self.assertEqual(area_check.outside("bigpicture", paths),
                         ["shared/dev/build.py", "README.md", "desktop/x"])
        self.assertEqual(area_check.outside("shared", paths), ["bigpicture/css/a.css", "desktop/x"])
        with self.assertRaises(ValueError):
            area_check.outside("main", paths)

    def test_beta_branches_own_only_their_theme(self):
        paths = ["bigpicture/css/a.css", "desktop/css/b.css", "audio/x", "shared/dev/build.py",
                 "README.md", ".github/workflows/beta.yml"]
        self.assertEqual(area_check.outside("beta-bigpicture", paths), paths[1:])
        self.assertEqual(area_check.outside("beta-desktop", paths), [paths[0]] + paths[2:])
        for area in ("beta-audio", "beta-shared", "beta", "beta-"):
            with self.assertRaises(ValueError, msg=area):
                area_check.outside(area, paths)


class DiffTests(unittest.TestCase):
    """In a throwaway repo: a move out of another area is caught (both paths are listed)."""

    def setUp(self):
        self._env = {k: os.environ.get(k) for k in GIT_ENV}
        os.environ.update(GIT_ENV)
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = os.getcwd()
        os.chdir(self._tmp.name)
        self.git("init", "-q", "-b", "main")
        self.write("shared/a.txt", "a\n" * 20)
        self.write("bigpicture/b.css", "b\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.git("checkout", "-q", "-b", "bigpicture")

    def tearDown(self):
        os.chdir(self.cwd)
        self._tmp.cleanup()
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def git(self, *args):
        subprocess.run(["git", *args], check=True, capture_output=True)

    def check(self, area):
        with contextlib.redirect_stdout(io.StringIO()):
            return area_check.main([area, "main"])

    def write(self, rel, text):
        os.makedirs(os.path.dirname(rel), exist_ok=True)
        with open(rel, "w", encoding="utf-8") as fh:
            fh.write(text)

    def test_own_change_passes(self):
        self.write("bigpicture/b.css", "c\n")
        self.git("commit", "-q", "-am", "own")
        self.assertEqual(self.check("bigpicture"), 0)

    def test_move_out_of_shared_is_caught(self):
        self.git("mv", "shared/a.txt", "bigpicture/a.txt")
        self.git("commit", "-q", "-m", "move")
        self.assertIn("shared/a.txt", area_check.changed_paths("main"))
        self.assertEqual(self.check("bigpicture"), 1)

    def test_changes_from_merged_main_are_not_counted(self):
        self.git("checkout", "-q", "main")
        self.write("shared/a.txt", "changed on main\n")
        self.git("commit", "-q", "-am", "shared change on main")
        self.git("checkout", "-q", "bigpicture")
        self.git("merge", "-q", "--no-edit", "main")
        self.assertEqual(self.check("bigpicture"), 0)

    def test_store_lane_diff(self):
        self.git("checkout", "-q", "main")
        self.write("desktop/theme.json", "{}\n")
        self.write("desktop/dev/src/store/store.css", "a\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "desktop with a store")
        self.git("checkout", "-q", "-b", "storepages-desktop")
        self.write("desktop/dev/src/store/store.css", "b\n")
        self.write("desktop/css/store/store.css", "b\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "store work")
        self.assertEqual(self.check("storepages-desktop"), 0)
        self.assertEqual(self.check("desktop"), 1)       # the theme branch may not do this
        self.assertEqual(self.check("beta-desktop"), 0)  # the beta branch may
        self.write("desktop/theme.json", '{"inject": {}}\n')
        self.git("commit", "-q", "-am", "manifest edit")
        self.assertEqual(self.check("storepages-desktop"), 1)

    def test_deck_lane_diff(self):
        self.git("checkout", "-q", "main")
        self.write("bigpicture/theme.json", "{}\n")
        self.write("bigpicture/dev/src/deck/deck.css", "a\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "bigpicture with a deck lane")
        self.git("checkout", "-q", "-b", "deck")
        self.write("bigpicture/dev/src/deck/deck.css", "@media (max-width: 1280px) {}\n")
        self.write("bigpicture/css/deck/deck.css", "b\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "deck work")
        self.assertEqual(self.check("deck"), 0)
        self.assertEqual(self.check("bigpicture"), 1)
        self.assertEqual(self.check("beta-bigpicture"), 0)
        self.write("bigpicture/theme.json", '{"inject": {}}\n')
        self.git("commit", "-q", "-am", "manifest edit")
        self.assertEqual(self.check("deck"), 1)

    def beta_branch(self, name):
        """A beta branch cut from main, with a desktop/ file on main to work on."""
        self.git("checkout", "-q", "main")
        self.write("desktop/d.css", "d\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "desktop on main")
        self.git("checkout", "-q", "-b", name)

    def test_beta_own_theme_passes_other_theme_fails(self):
        self.beta_branch("beta-desktop")
        self.write("desktop/d.css", "beta client fix\n")
        self.git("commit", "-q", "-am", "beta fix")
        self.assertEqual(self.check("beta-desktop"), 0)
        self.assertEqual(self.check("beta-bigpicture"), 1)
        self.write("bigpicture/b.css", "not ours\n")
        self.git("commit", "-q", "-am", "touches the other theme")
        self.assertEqual(self.check("beta-desktop"), 1)

    def test_beta_shared_change_fails(self):
        self.beta_branch("beta-bigpicture")
        self.write("shared/a.txt", "engine tweak\n")
        self.git("commit", "-q", "-am", "shared change on a beta branch")
        self.assertEqual(self.check("beta-bigpicture"), 1)

    def test_beta_merges_from_main_are_not_counted(self):
        """What the sync job brings in (main's shared, other theme and own theme changes)."""
        self.beta_branch("beta-bigpicture")
        self.write("bigpicture/b.css", "beta\n")
        self.git("commit", "-q", "-am", "beta fix")
        self.git("checkout", "-q", "main")
        self.write("shared/a.txt", "changed on main\n")
        self.write("desktop/d.css", "changed on main\n")
        self.write("bigpicture/new.css", "stable fix\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "main moves on")
        self.git("checkout", "-q", "beta-bigpicture")
        self.git("merge", "-q", "--no-ff", "--no-edit", "main")
        self.assertEqual(area_check.changed_paths("main"), ["bigpicture/b.css"])
        self.assertEqual(self.check("beta-bigpicture"), 0)


if __name__ == "__main__":
    unittest.main()
