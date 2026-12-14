"""shared/dev/tools/shots.py, offline: where the library lives, names and sidecars, import,
migrate, find/latest, mask, compare and gallery. Every image is made here with PIL."""
import contextlib
import datetime
import io
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

import shared.tests.helpers  # noqa: F401
from shared.dev.tools import shots

GIT_ENV = {
    "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@users.noreply.github.com",
    "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@users.noreply.github.com",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
}
WHEN = datetime.datetime(2026, 12, 13, 21, 30, 5).astimezone()


def png(size=(64, 40), color=(200, 30, 30), fmt="PNG"):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, fmt)
    return buf.getvalue()


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], env=dict(os.environ, **GIT_ENV),
                          check=True, capture_output=True, text=True).stdout


class FakePage:
    """What capture() needs from a cdp.Page."""

    def __init__(self, data, metrics=None):
        self.data = data
        self.metrics = metrics or {"x": 0, "y": 300, "w": 64, "h": 40, "dpr": 1, "sw": 64, "sh": 900}
        self.calls = []

    def capture(self, full_page=False):
        self.calls.append(full_page)
        return self.data, self.metrics


class LibraryCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.root = self.tmp / "shots"
        patcher = mock.patch.object(shots, "repo_info",
                                    return_value={"branch": "desktop", "commit": "0" * 40})
        patcher.start()
        self.addCleanup(patcher.stop)

    def add(self, theme="desktop", screen="library-home", lane="stable", machine="pc",
            when=WHEN, color=(200, 30, 30), personal=True, tags=(), size=(64, 40)):
        meta = shots.base_meta(theme, screen, lane, machine, when, source="capture",
                               personal=personal, tags=tags)
        return shots.add_entry(self.root, png(size, color), meta, when)

    def sidecar(self, image):
        return json.loads(shots.sidecar_path(image).read_text(encoding="utf-8"))


class RootTest(unittest.TestCase):
    def test_worktrees_share_the_main_checkout_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            main, wt = Path(tmp) / "main", Path(tmp) / "wt"
            main.mkdir()
            git(main, "init", "-q", "-b", "main")
            (main / "README.md").write_text("x\n")
            git(main, "add", "-A")
            git(main, "commit", "-q", "-m", "init")
            git(main, "worktree", "add", "-q", "-b", "side", str(wt))
            expected = main.resolve() / "shared" / "shots"
            self.assertEqual(shots.library_root(environ={}, repo=wt), expected)
            self.assertEqual(shots.library_root(environ={}, repo=main), expected)
            self.assertEqual(shots.library_root(environ={"NIER_SHOTS": str(Path(tmp) / "elsewhere")},
                                                repo=wt), (Path(tmp) / "elsewhere").resolve())
            with self.assertRaises(shots.ShotsError):
                shots.library_root(environ={}, repo=Path(tmp))

            # first use inside the main checkout: mode 700, ignored by git, tracked files untouched
            root = shots.ensure_root(expected)
            self.assertEqual((root / ".gitignore").read_text(), "*\n")
            self.assertEqual(os.stat(root).st_mode & 0o777, 0o700)
            meta = shots.base_meta("desktop", "library-home", "stable", "pc", WHEN,
                                   source="capture", personal=True, repo={})
            shots.add_entry(root, png(), meta, WHEN)
            self.assertEqual(git(main, "status", "--porcelain"), "")
            self.assertEqual(git(main, "ls-files", "--others", "--exclude-standard"), "")
            shots.ensure_root(root)  # idempotent
            self.assertEqual((root / ".gitignore").read_text(), "*\n")


class NamingTest(LibraryCase):
    def test_name_format(self):
        name = shots.entry_name(WHEN, "deck", "beta", "png")
        self.assertRegex(name, r"^20261213-213005_deck_beta_[0-9a-f]{6}\.png$")
        self.assertTrue(shots.NAME_RX.match(name))
        for machine, lane in (("myhost", "stable"), ("pc", "nightly")):
            with self.assertRaises(shots.ShotsError):
                shots.entry_name(WHEN, machine, lane)

    def test_layout_and_files(self):
        image = self.add()
        self.assertEqual(image.parent.relative_to(self.root).as_posix(), "desktop/library-home")
        self.assertTrue(shots.thumb_path(image).is_file())
        self.assertTrue(shots.sidecar_path(image).is_file())
        self.assertEqual([p.name for p in image.parent.iterdir() if p.name.startswith(".")], [])

    def test_same_second_never_overwrites(self):
        tokens = iter(["aaaaaa", "aaaaaa", "bbbbbb", "aaaaaa", "bbbbbb", "cccccc"])
        with mock.patch.object(shots.secrets, "token_hex",
                               side_effect=lambda n: next(tokens) if n == 3 else "ffffffff"):
            a, b, c = (self.add(color=(i, i, i)) for i in (10, 20, 30))
        self.assertEqual(len({a, b, c}), 3)
        self.assertEqual([p.name.split("_")[-1] for p in (a, b, c)],
                         ["aaaaaa.png", "bbbbbb.png", "cccccc.png"])
        with self.assertRaises(FileExistsError):
            shots.publish_new(a, b"other")

    def test_unknown_screen_and_theme_mismatch(self):
        screens = shots.load_screens()
        shots.check_screen("store-home", "bigpicture", screens)
        shots.check_screen("game-list", "other", screens)
        with self.assertRaisesRegex(shots.ShotsError, "did you mean"):
            shots.check_screen("store-hom", "desktop", screens)
        with self.assertRaisesRegex(shots.ShotsError, "not bigpicture"):
            shots.check_screen("game-list", "bigpicture", screens)
        with self.assertRaises(shots.ShotsError):
            shots.check_screen("unsorted", "desktop", screens)
        shots.check_screen("unsorted", "desktop", screens, allow_unsorted=True)


class ScreensListTest(unittest.TestCase):
    def test_list(self):
        screens = shots.load_screens()
        self.assertGreater(len(screens), 50)
        for name, s in screens.items():
            self.assertRegex(name, shots.SCREEN_RX)
            self.assertTrue(s["themes"] and set(s["themes"]) <= set(shots.THEMES), name)
            self.assertTrue(s["title"], name)
        for name in ("store-home", "store-app", "store-search", "library-home", "game-page",
                     "settings", "properties", "quick-access", "main-menu", "toast", "chat"):
            self.assertIn(name, screens)
        self.assertNotIn(shots.UNSORTED, screens)

    def test_migrate_rules_point_at_listed_screens(self):
        screens = shots.load_screens()
        for rx, screen in shots.MIGRATE_RULES:
            if "\\" not in screen:
                self.assertIn(screen, screens, rx.pattern)
        for ref in ("start", "menu", "map", "skills", "items", "settings", "hud"):
            self.assertEqual(shots.infer_screen(f"ref/nier-{ref}.jpg"), f"nier-{ref}")
            self.assertIn(f"nier-{ref}", screens)

    def test_crawler_areas_are_mapped(self):
        # read from the source: importing crawl.py needs css_translations.json
        src = (Path(shots.__file__).with_name("crawl.py")).read_text(encoding="utf-8")
        areas = re.findall(r'^\s+"([a-z-]+)": "area_', src, re.M)
        self.assertGreater(len(areas), 10)
        for area in areas:
            if area == "tienda":
                continue  # skipped by the crawler: the store is a web page
            self.assertNotEqual(shots.infer_screen(f"2026-12-13/{area}/001-x.png"),
                                shots.UNSORTED, area)


class CaptureTest(LibraryCase):
    def test_sidecar_schema(self):
        page = FakePage(png((64, 40)))
        image = shots.capture(self.root, theme="desktop", screen="store-app", lane="store",
                              machine="pc", page=page, steam={"build": 1765000000,
                                                              "bundler": "webpack",
                                                              "language": "spanish"},
                              theme_options={"Cuadrícula": "Marcadas"}, tags=["x", "x", "a"],
                              notes="hover on the buy button")
        meta = self.sidecar(image)
        self.assertEqual(shots.validate(meta, shots.load_screens()), [])
        self.assertEqual(page.calls, [False])
        self.assertEqual(image.read_bytes(), page.data)          # stored as captured, never shrunk
        self.assertEqual((meta["theme"], meta["screen"], meta["lane"], meta["machine"]),
                         ("desktop", "store-app", "store", "pc"))
        self.assertEqual(meta["steam"]["channel"], "stable")      # webpack client
        self.assertEqual(meta["viewport"], {"width": 64, "height": 40, "dpr": 1, "full_page": False})
        self.assertEqual(meta["image"]["width"], 64)
        self.assertEqual(meta["tags"], ["a", "x"])
        self.assertEqual(meta["theme_options"], {"Cuadrícula": "Marcadas"})
        self.assertTrue(meta["personal"])                         # assumed unless told otherwise
        self.assertEqual((meta["source"], meta["masked"], meta["original_path"]), ("capture", [], None))
        self.assertEqual(meta["repo"], {"branch": "desktop", "commit": "0" * 40})
        with Image.open(shots.thumb_path(image)) as th:
            self.assertLessEqual(max(th.size), 480)

    def test_channel(self):
        for lane, steam, channel in (("beta", {}, "beta"), ("stable", {"bundler": "vite", "build": 1}, "beta"),
                                     ("stable", {"bundler": "vite"}, None), ("stable", {}, None)):
            meta = self.sidecar(shots.capture(self.root, theme="bigpicture", screen="library-home",
                                              lane=lane, machine="deck", page=FakePage(png()),
                                              steam=steam))
            self.assertEqual(meta["steam"]["channel"], channel, (lane, steam))
        meta = self.sidecar(shots.capture(self.root, theme="bigpicture", screen="library-home",
                                          lane="stable", machine="deck", page=FakePage(png()),
                                          channel="beta", full_page=True))
        self.assertEqual(meta["steam"]["channel"], "beta")
        self.assertTrue(meta["viewport"]["full_page"])

    def test_defaults_from_branch_and_endpoint(self):
        self.assertEqual(shots.default_lane("beta-desktop"), "beta")
        self.assertEqual(shots.default_lane("storepages-bigpicture"), "store")
        self.assertEqual(shots.default_lane("desktop"), "stable")
        self.assertEqual(shots.default_theme("storepages-bigpicture"), "bigpicture")
        self.assertEqual(shots.default_theme("desktop-tests"), "desktop")
        self.assertIsNone(shots.default_theme("shared"))
        self.assertEqual(shots.default_theme("deck"), "bigpicture")
        self.assertEqual(shots.default_machine({}), "pc")
        self.assertEqual(shots.default_machine({"NIER_CDP": "127.0.0.1:18080"}), None)
        self.assertEqual(shots.default_machine({"NIER_CDP": "127.0.0.1:18080",
                                                "NIER_MACHINE": "living"}), "living")


class ImportTest(LibraryCase):
    def test_local_files(self):
        jpg, bmp = self.tmp / "a.jpg", self.tmp / "b.bmp"
        jpg.write_bytes(png(fmt="JPEG"))
        bmp.write_bytes(png(fmt="BMP", color=(1, 2, 3)))
        os.utime(jpg, (WHEN.timestamp(), WHEN.timestamp()))
        done = shots.import_sources(self.root, [str(jpg), str(bmp)], theme="other",
                                    screen=shots.UNSORTED, lane="stable", log=lambda *_: None)
        (a, dup_a), (b, dup_b) = done
        self.assertFalse(dup_a or dup_b)
        self.assertEqual((a.suffix, b.suffix), (".jpg", ".png"))      # JPEG kept, BMP -> PNG
        self.assertTrue(a.name.startswith("20261213-213005_pc_stable_"))  # file time
        meta = self.sidecar(a)
        self.assertEqual(shots.validate(meta), [])
        self.assertEqual((meta["source"], meta["original_path"]), ("import", str(jpg.resolve())))
        again = shots.import_sources(self.root, [str(jpg)], theme="other", screen=shots.UNSORTED,
                                     lane="stable", log=lambda *_: None)
        self.assertEqual(again, [(a, True)])
        self.assertTrue(jpg.exists() and bmp.exists())
        with self.assertRaises(shots.ShotsError):
            shots.import_sources(self.root, [str(self.tmp)], theme="other", screen="unsorted",
                                 lane="stable", log=lambda *_: None)

    def test_remote_through_scp(self):
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            dest = Path(cmd[-1])
            (dest / "deck-shot.png").write_bytes(png(color=(9, 9, 9)))
            return subprocess.CompletedProcess(cmd, 0, "", "")

        done = shots.import_sources(self.root, ["deck:Pictures/*.png"],
                                    theme="bigpicture", screen="library-home", lane="beta",
                                    run=fake_run, log=lambda *_: None)
        self.assertEqual(calls[0][:5], ["scp", "-q", "-p", "-o", "BatchMode=yes"])
        self.assertEqual(calls[0][5], "deck:Pictures/*.png")
        meta = self.sidecar(done[0][0])
        self.assertEqual((meta["machine"], meta["lane"]), ("deck", "beta"))
        self.assertEqual(meta["original_path"], "deck:Pictures/deck-shot.png")

        def failing(cmd, **kw):
            return subprocess.CompletedProcess(cmd, 1, "", "no route")
        with self.assertRaisesRegex(shots.ShotsError, "scp"):
            shots.import_sources(self.root, ["living:/x.png"], theme="bigpicture",
                                 screen="library-home", lane="stable", run=failing)


class MigrateTest(LibraryCase):
    def test_migrate(self):
        src = self.tmp / "old"
        files = {
            "ref/nier-map.jpg": png(fmt="JPEG", color=(1, 1, 1)),
            "2026-12-13/configuracion/001-pantalla.png": png(color=(2, 2, 2)),
            "2026-12-13/configuracion/001-pantalla.jpg": png(fmt="JPEG", color=(3, 3, 3)),
            "live/2026-12-13/desktop/storehometest--carousel.png": png(color=(4, 4, 4)),
            "live/2026-12-13/hometest--focus.png": png(color=(5, 5, 5)),
            "dlg-4-Account.png": png(color=(6, 6, 6)),
            "en-set03.png": png(color=(7, 7, 7)),
            "x.png": png(color=(8, 8, 8)),
            "notes.txt": b"not an image",
        }
        for rel, data in files.items():
            (src / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / rel).write_bytes(data)
        before = {p: p.stat().st_mtime for p in src.rglob("*")}
        stats = shots.migrate(self.root, src, theme="desktop", log=lambda *_: None)
        self.assertEqual(stats["imported"], 7)
        self.assertEqual(stats["screens"], {
            "ref/nier-map": 1, "bigpicture/settings": 1, "desktop/store-home": 1,
            "bigpicture/library-home": 1, "desktop/settings-account": 1, "desktop/settings": 1,
            "desktop/unsorted": 1})
        found = {(e.meta["theme"], e.meta["screen"]): e.meta for e in shots.entries(self.root)}
        self.assertFalse(found[("ref", "nier-map")]["personal"])
        self.assertTrue(found[("desktop", "settings")]["personal"])
        self.assertEqual(found[("desktop", "settings")]["steam"]["language"], "en")
        self.assertEqual(found[("desktop", "settings")]["tags"], ["migrated"])
        # originals untouched, and a second run imports nothing
        self.assertEqual(before, {p: p.stat().st_mtime for p in src.rglob("*")})
        again = shots.migrate(self.root, src, theme="desktop", log=lambda *_: None)
        self.assertEqual((again["imported"], again["duplicates"]), (0, 7))


class QueryTest(LibraryCase):
    def setUp(self):
        super().setUp()
        day = datetime.timedelta(days=1)
        self.a = self.add("desktop", "library-home", "stable", "pc", WHEN - day, (10, 0, 0), tags=["x"])
        self.b = self.add("desktop", "library-home", "stable", "pc", WHEN, (20, 0, 0))
        self.c = self.add("bigpicture", "library-home", "beta", "deck", WHEN, (30, 0, 0), personal=False)
        self.d = self.add("ref", "nier-menu", "stable", "pc", WHEN, (40, 0, 0), personal=False)

    def test_find_and_latest(self):
        items = shots.entries(self.root)
        self.assertEqual([e.image for e in items][0], self.a)           # oldest first
        sel = lambda **kw: [e.image for e in shots.select(items, **kw)]  # noqa: E731
        self.assertEqual(sel(theme="desktop"), [self.a, self.b])
        self.assertEqual(sel(machine="deck"), [self.c])
        self.assertEqual(sel(lane="beta", screen="library-home"), [self.c])
        self.assertEqual(sel(tags=["x"]), [self.a])
        self.assertEqual(sel(until=(WHEN - datetime.timedelta(days=1)).date()), [self.a])
        self.assertEqual(set(sel(since=WHEN.date())), {self.b, self.c, self.d})
        self.assertEqual(sel(personal=False, theme="bigpicture"), [self.c])
        self.assertEqual({e.image for e in shots.latest(items)}, {self.b, self.c, self.d})

    def test_unfinished_entries_are_invisible(self):
        shots.sidecar_path(self.b).unlink()               # a writer that has not finished
        (self.b.parent / ".x.png.1.tmp").write_bytes(b"partial")
        self.assertNotIn(self.b, [e.image for e in shots.entries(self.root)])

    def test_mask(self):
        new = shots.mask(self.root, self.b, [(0, 0, 10, 5), (60, 35, 100, 100)], personal=False)
        self.assertNotEqual(new, self.b)
        self.assertEqual(new.parent, self.b.parent)
        meta, orig = self.sidecar(new), self.sidecar(self.b)
        self.assertEqual(shots.validate(meta), [])
        self.assertEqual(meta["masked"], [[0, 0, 10, 5], [60, 35, 4, 5]])   # clipped to the image
        self.assertEqual(meta["masked_from"], self.b.name)
        self.assertFalse(meta["personal"])
        self.assertTrue(orig["personal"])
        with Image.open(new) as im:
            self.assertEqual(im.getpixel((2, 2)), (0, 0, 0))
            self.assertEqual(im.getpixel((30, 20)), (20, 0, 0))
        with Image.open(self.b) as im:
            self.assertEqual(im.getpixel((2, 2)), (20, 0, 0))               # original kept
        with self.assertRaises(shots.ShotsError):
            shots.mask(self.root, self.b, [(500, 500, 10, 10)])

    def test_compare(self):
        out = shots.compare(self.root, "library-home", across="theme")
        self.assertEqual(out.parent, self.root / shots.COMPARE_DIR)
        self.assertTrue(out.name.startswith("library-home__theme__"))
        with Image.open(out) as im:
            # bigpicture (deck) then desktop (newest pc one), 40 px tall each under a label
            self.assertEqual(im.height, 12 + 34 + 40 + 12)
            self.assertEqual(im.getpixel((12 + 5, 12 + 34 + 5)), (30, 0, 0))
        grid = shots.compare(self.root, "library-home", across="machine", grid=True)
        self.assertTrue(grid.is_file())
        with self.assertRaisesRegex(shots.ShotsError, "two"):
            shots.compare(self.root, "nier-menu")
        self.assertEqual(len(shots.entries(self.root)), 4)   # compare output is not an entry

    def test_gallery(self):
        shots.mask(self.root, self.b, [(0, 0, 5, 5)])
        path = shots.gallery(self.root)
        self.assertEqual(path, self.root / "index.html")
        text = path.read_text(encoding="utf-8")
        for theme in shots.THEMES:
            self.assertIn(f"<th>{theme}</th>", text)
        self.assertIn("id='library-home'", text)
        self.assertIn("id='nier-menu'", text)
        self.assertEqual(text.count('class="b personal"'), 3)    # a, b and b's masked copy
        self.assertEqual(text.count('class="b masked"'), 1)
        self.assertEqual(text.count('class="b beta"'), 1)
        for link in re.findall(r'(?:href|src)="([^"#]+)"', text):
            self.assertFalse(link.startswith("/"), link)
            self.assertTrue((self.root / link).is_file(), link)
        # newest first in a cell
        self.assertLess(text.index(self.b.name), text.index(self.a.name))


class CliTest(LibraryCase):
    def test_find_root_and_errors(self):
        self.add()
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"NIER_SHOTS": str(self.root)}), \
                contextlib.redirect_stdout(out):
            self.assertEqual(shots.main(["root"]), 0)
            self.assertEqual(shots.main(["find", "--theme", "desktop", "--json"]), 0)
        lines = out.getvalue().split("\n", 1)
        self.assertEqual(Path(lines[0]), self.root.resolve())
        self.assertEqual(json.loads(lines[1])[0]["theme"], "desktop")
        err = io.StringIO()
        with mock.patch.dict(os.environ, {"NIER_SHOTS": str(self.root)}), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(shots.main(["capture", "--theme", "desktop", "--screen", "nope",
                                         "--url", "x", "--machine", "pc"]), 2)
        self.assertIn("unknown screen", err.getvalue())


if __name__ == "__main__":
    unittest.main()
