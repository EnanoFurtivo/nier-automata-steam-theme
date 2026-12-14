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

    def test_outside(self):
        paths = ["bigpicture/css/a.css", "shared/dev/build.py", "README.md", "desktop/x"]
        self.assertEqual(area_check.outside("bigpicture", paths),
                         ["shared/dev/build.py", "README.md", "desktop/x"])
        self.assertEqual(area_check.outside("shared", paths), ["bigpicture/css/a.css", "desktop/x"])
        with self.assertRaises(ValueError):
            area_check.outside("main", paths)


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


if __name__ == "__main__":
    unittest.main()
