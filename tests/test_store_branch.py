"""dev/store_branch.py: the `store` branch built with git plumbing, in a throwaway repo."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from tests.helpers import THEME

import package
import store_branch

GIT_ENV = {
    "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@users.noreply.github.com",
    "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@users.noreply.github.com",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
}


def quiet(*_a, **_k):
    pass


class StoreBranchTests(unittest.TestCase):
    def setUp(self):
        self._env = {k: os.environ.get(k) for k in GIT_ENV}
        os.environ.update(GIT_ENV)
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, "repo")
        os.makedirs(self.root)
        for rel in package.SHIP_FILES:
            shutil.copyfile(os.path.join(THEME, rel), os.path.join(self.root, rel))
        for d in package.SHIP_DIRS:
            shutil.copytree(os.path.join(THEME, d), os.path.join(self.root, d))
        for rel in package.STORE_IMAGES + ["README.md", "dev/build.py"]:
            os.makedirs(os.path.dirname(os.path.join(self.root, rel)) or self.root, exist_ok=True)
            shutil.copyfile(os.path.join(THEME, rel), os.path.join(self.root, rel))
        self.git("init", "-q", "-b", "main")
        self.git("remote", "add", "origin", "git@github.com:someone/some-theme.git")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "inicio")

    def tearDown(self):
        shutil.rmtree(self.tmp)
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def git(self, *args):
        return subprocess.run(["git", "-C", self.root, *args], check=True, capture_output=True,
                              text=True).stdout.strip()

    def test_branch_root_is_the_package(self):
        head_before = self.git("rev-parse", "HEAD")
        sha = store_branch.release(self.root, log=quiet)
        self.assertEqual(self.git("rev-parse", "refs/heads/store"), sha)
        listed = self.git("ls-tree", "-r", "--name-only", sha).splitlines()
        self.assertEqual(sorted(listed), package.collect_files(self.root))
        self.assertNotIn("README.md", listed)
        self.assertFalse(any(f.startswith(("dev/", "screenshots/")) for f in listed))
        self.assertEqual(self.git("log", "-1", "--format=%s", sha), "Tienda: v1.0.0")
        self.assertEqual(self.git("rev-list", "--count", sha), "1")  # no development history
        # the working tree, index and current branch are untouched
        self.assertEqual(self.git("rev-parse", "HEAD"), head_before)
        self.assertEqual(self.git("rev-parse", "--abbrev-ref", "HEAD"), "main")
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_blob_contents_match(self):
        sha = store_branch.release(self.root, log=quiet)
        shown = subprocess.run(["git", "-C", self.root, "show", f"{sha}:fonts/MPLUS1p-Regular.woff2"],
                               check=True, capture_output=True).stdout
        with open(os.path.join(self.root, "fonts/MPLUS1p-Regular.woff2"), "rb") as fh:
            self.assertEqual(shown, fh.read())

    def test_unchanged_tree_reuses_commit(self):
        first = store_branch.release(self.root, log=quiet)
        self.assertEqual(store_branch.release(self.root, log=quiet), first)

    def test_version_bump_adds_child_commit(self):
        first = store_branch.release(self.root, log=quiet)
        second = store_branch.release(self.root, version="v1.1", log=quiet)
        self.assertNotEqual(first, second)
        self.assertEqual(self.git("rev-parse", f"{second}^"), first)
        self.assertEqual(self.git("log", "-1", "--format=%s", second), "Tienda: v1.1")
        self.assertEqual(self.git("log", "-1", "--format=%s", "main"), "Versión v1.1")
        self.assertEqual(json.loads(self.git("show", f"{second}:theme.json"))["version"], "v1.1")
        self.assertEqual(self.git("status", "--porcelain"), "")
        with open(os.path.join(self.root, "theme.json"), encoding="utf-8") as fh:
            self.assertIn('"version": "v1.1"', fh.read())

    def test_version_must_grow(self):
        for bad in ("v1.0", "v0.9", "1.1", "v1.1-beta"):
            with self.assertRaises(RuntimeError, msg=bad):
                store_branch.release(self.root, version=bad, log=quiet)
        self.assertEqual(self.git("rev-list", "--count", "main"), "1")

    def test_dirty_tree_refused(self):
        with open(os.path.join(self.root, "css", "base.css"), "a", encoding="utf-8") as fh:
            fh.write("\n/* sin commitear */\n")
        with self.assertRaises(RuntimeError):
            store_branch.release(self.root, log=quiet)
        self.assertIsNone(store_branch.current_sha(self.root))

    def test_dry_run_changes_nothing(self):
        self.assertIsNone(store_branch.release(self.root, version="v2.0", dry_run=True, log=quiet))
        self.assertIsNone(store_branch.current_sha(self.root))
        self.assertEqual(self.git("rev-list", "--count", "main"), "1")

    def test_prints_values_to_paste(self):
        lines = []
        sha = store_branch.release(self.root, log=lines.append)
        text = "\n".join(lines)
        self.assertIn("https://github.com/someone/some-theme", text)
        self.assertIn(sha, text)
        self.assertIn("Subfolder", text)

    def test_refuses_branch_checked_out_in_worktree(self):
        store_branch.release(self.root, log=quiet)
        self.git("worktree", "add", "-q", os.path.join(self.tmp, "wt"), "store")
        self.git("commit", "-q", "--allow-empty", "-m", "otro")
        with open(os.path.join(self.root, "NOTICE.txt"), "a", encoding="utf-8") as fh:
            fh.write("x\n")
        self.git("commit", "-q", "-am", "cambio")
        with self.assertRaises(RuntimeError):
            store_branch.release(self.root, log=quiet)


class RepoUrlTests(unittest.TestCase):
    def test_this_repo_url_is_public_https(self):
        url = store_branch.repo_url(str(THEME))
        self.assertTrue(url.startswith("https://github.com/"), url)
        self.assertFalse(url.endswith(".git"))


if __name__ == "__main__":
    unittest.main()
