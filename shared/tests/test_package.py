"""Store package (shared/dev/package.py): what goes into the DeckThemes zip and the store checks."""
import copy
import json
import os
import shutil
import tempfile
import unittest
import zipfile

from shared.tests.helpers import DESKTOP, REPO, SHARED, THEME

import package

ROOT = str(THEME)


def quiet(*_args, **_kwargs):
    pass


class CollectTests(unittest.TestCase):
    def setUp(self):
        self.files = package.collect_files(ROOT)

    def test_ships_runtime_files_only(self):
        tops = {f.split("/")[0] for f in self.files}
        self.assertEqual(tops, {"theme.json", "LICENSE", "NOTICE.txt", "css", "fonts", "art"})

    def test_dev_files_not_shipped(self):
        for f in self.files:
            for banned in ("dev/", "tests/", "docs/", "screenshots/", ".superpowers/", "dist/", "README"):
                self.assertFalse(f.startswith(banned), f)
            self.assertNotIn("config_USER.json", f)
            self.assertNotIn("__pycache__", f)

    def test_font_licences_shipped_with_fonts(self):
        self.assertIn("fonts/OFL-MPLUS1p.txt", self.files)
        self.assertIn("fonts/OFL-ZenKakuGothicNew.txt", self.files)
        self.assertTrue(any(f.startswith("fonts/MPLUS1p-") for f in self.files))
        self.assertTrue(any(f.startswith("fonts/ZenKakuGothicNew-") for f in self.files))

    def test_fonts_are_woff2(self):
        # "uses the least disk space possible": fonts ship as WOFF2 only.
        fonts = [f for f in self.files if f.startswith("fonts/") and not f.endswith(".txt")]
        self.assertEqual(len(fonts), 6)
        for f in fonts:
            self.assertTrue(f.endswith(".woff2"), f)
            with open(os.path.join(ROOT, f), "rb") as fh:
                self.assertEqual(fh.read(4), b"wOF2", f)

    def test_excludes_user_config_and_hidden(self):
        with tempfile.TemporaryDirectory() as tmp:
            for rel in ("theme.json", "LICENSE", "css/a.css", "css/config_USER.json", "css/.hidden",
                        "fonts/old.ttf", "fonts/old.woff", "dev/build.py", "config_USER.json"):
                path = os.path.join(tmp, rel)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                open(path, "w").close()
            self.assertEqual(package.collect_files(tmp), ["LICENSE", "css/a.css", "theme.json"])


class ManifestCheckTests(unittest.TestCase):
    def setUp(self):
        self.manifest = package.load_manifest(ROOT)
        self.files = package.collect_files(ROOT)

    def errors(self, manifest):
        return package.validate_manifest(manifest, self.files)

    def test_real_manifest_passes(self):
        self.assertEqual(self.errors(self.manifest), [])

    def test_store_fields(self):
        m = self.manifest
        self.assertEqual(m["name"], "NieR-Automata")
        self.assertEqual(m["manifest_version"], 9)
        self.assertEqual(m["target"], "System-Wide")
        self.assertTrue(m["author"])
        self.assertIn("not affiliated with Square Enix", m["description"])
        self.assertLessEqual(len(m["description"]), package.MAX_DESCRIPTION)

    def test_keyboard_is_toggleable(self):
        # DeckThemes: a system-wide theme that styles the keyboard must make it toggleable.
        self.assertNotIn("css/keyboard.css", self.manifest["inject"])
        patch = self.manifest["patches"]["Teclado en pantalla"]
        self.assertEqual(patch["type"], "checkbox")
        self.assertEqual(patch["default"], "Yes")
        self.assertEqual(patch["values"]["Yes"], {"css/keyboard.css": ["bigpicture"],
                                                  "css/deck/keyboard.css": ["bigpicture"]})
        self.assertEqual(patch["values"]["No"], {})

    def test_search_not_tied_to_keyboard_toggle(self):
        self.assertIn("css/search.css", self.manifest["inject"])
        with open(os.path.join(ROOT, "css/keyboard.css"), encoding="utf-8") as fh:
            self.assertNotIn("gamepadsearch_", fh.read())

    def test_rejects_bad_target(self):
        m = copy.deepcopy(self.manifest)
        m["target"] = "Everything"
        self.assertTrue(any("target" in e for e in self.errors(m)))

    def test_rejects_target_list(self):
        # The site enforces a single target even though manifest 9 accepts a list.
        m = copy.deepcopy(self.manifest)
        m["target"] = ["System-Wide", "Keyboard"]
        self.assertTrue(any("target" in e for e in self.errors(m)))

    def test_version_is_semver(self):
        # docs.deckthemes.com recommends semantic versioning.
        self.assertRegex(self.manifest["version"], r"^v\d+\.\d+\.\d+$")

    def test_css_variables_prefixed(self):
        self.assertEqual(package.check_css_variables(self.files, ROOT), [])

    def test_unprefixed_css_variable_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "css"))
            with open(os.path.join(tmp, "css/a.css"), "w", encoding="utf-8") as fh:
                fh.write(":root { --nier-ok: 1; --radius-sm: 0; --paper: red; }\n"
                         "a { color: var(--other); }\n/* --commented: 1; */\n")
            errs = package.check_css_variables(["css/a.css"], tmp)
        self.assertEqual(len(errs), 1)
        self.assertIn("--paper", errs[0])

    def test_store_palette_overrides_allowed(self):
        # Valve's store namespaces may be overridden; look-alike names stay errors.
        ok = ["--gpStoreDarkerGrey", "--gpBackground-Neutral", "--gpColor-Green",
              "--color-blue-7", "--color-text-light-body", "--color-neutral-10"]
        bad = ["--gpMine", "--color-mine", "--color-blue-100", "--gpColor-"]
        for name in ok:
            self.assertTrue(package.STEAM_VAR_PATTERNS.match(name), name)
        for name in bad:
            self.assertFalse(package.STEAM_VAR_PATTERNS.match(name), name)

    def test_keyboard_toggle_check(self):
        self.assertEqual(package.check_keyboard_toggle(self.manifest, self.files, ROOT), [])
        m = copy.deepcopy(self.manifest)
        m["inject"]["css/keyboard.css"] = ["bigpicture"]
        self.assertTrue(package.check_keyboard_toggle(m, self.files, ROOT))
        m = copy.deepcopy(self.manifest)
        del m["patches"]["Teclado en pantalla"]
        self.assertTrue(package.check_keyboard_toggle(m, self.files, ROOT))

    def test_rejects_slash_in_name(self):
        m = copy.deepcopy(self.manifest)
        m["name"] = "NieR/Automata"
        self.assertTrue(any("'/'" in e for e in self.errors(m)))

    def test_rejects_long_version_and_description(self):
        m = copy.deepcopy(self.manifest)
        m["version"] = "v" + "1" * 20
        m["description"] = "x" * 1001
        errs = self.errors(m)
        self.assertTrue(any(e.startswith("version") for e in errs))
        self.assertTrue(any(e.startswith("description") for e in errs))

    def test_rejects_default_missing_from_values(self):
        m = copy.deepcopy(self.manifest)
        m["patches"]["Glitch al enfocar"]["default"] = "Maybe"
        self.assertTrue(any("default" in e for e in self.errors(m)))

    def test_rejects_missing_or_non_css_inject(self):
        m = copy.deepcopy(self.manifest)
        m["inject"]["css/nope.css"] = ["bigpicture"]
        m["inject"]["fonts/OFL-MPLUS1p.txt"] = ["bigpicture"]
        errs = self.errors(m)
        self.assertTrue(any("css/nope.css" in e for e in errs))
        self.assertTrue(any("no es .css" in e for e in errs))

    def test_rejects_manifest_10(self):
        m = copy.deepcopy(self.manifest)
        m["manifest_version"] = 10
        self.assertTrue(any("manifest_version" in e for e in self.errors(m)))

    def test_asset_urls_resolve(self):
        self.assertEqual(package.check_asset_urls(self.manifest, self.files, ROOT), [])

    def test_asset_url_missing_reported(self):
        files = [f for f in self.files if not f.startswith("fonts/MPLUS1p-Regular")]
        errs = package.check_asset_urls(self.manifest, files, ROOT)
        self.assertTrue(any("MPLUS1p-Regular" in e for e in errs))


class ImageTests(unittest.TestCase):
    def test_store_images_ok(self):
        self.assertEqual(package.check_images(package.STORE_IMAGES, str(REPO)), [])

    def test_too_many_images(self):
        errs = package.check_images(package.STORE_IMAGES + ["screenshots/03-juego.jpg"], str(REPO))
        self.assertTrue(errs)


class ZipTests(unittest.TestCase):
    def test_zip_layout_and_limits(self):
        with tempfile.TemporaryDirectory() as out:
            errors, path = package.run(ROOT, out_dir=out, log=quiet)
            self.assertEqual(errors, [])
            self.assertLessEqual(os.path.getsize(path), package.MAX_ZIP_BYTES)
            with zipfile.ZipFile(path) as zf:
                names = zf.namelist()
                self.assertIn("theme.json", names)  # theme at the root of the zip
                self.assertEqual(names, package.collect_files(ROOT))
                unpacked = sum(i.file_size for i in zf.infolist())
                self.assertLessEqual(unpacked, package.MAX_THEME_BYTES)
                self.assertEqual(json.loads(zf.read("theme.json")), package.load_manifest(ROOT))
            self.assertEqual(len(os.listdir(os.path.join(out, "imagenes"))), len(package.STORE_IMAGES))

    def test_zip_is_reproducible(self):
        files = package.collect_files(ROOT)
        self.assertEqual(package.build_zip(files, ROOT), package.build_zip(files, ROOT))

    def test_check_only_writes_nothing(self):
        with tempfile.TemporaryDirectory() as out:
            errors, path = package.run(ROOT, out_dir=out, check_only=True, log=quiet)
            self.assertEqual(errors, [])
            self.assertIsNone(path)
            self.assertEqual(os.listdir(out), [])

    def test_oversized_theme_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            for rel in package.SHIP_FILES:
                with open(os.path.join(tmp, rel), "wb") as dst, open(os.path.join(ROOT, rel), "rb") as src:
                    dst.write(src.read())
            for d in package.SHIP_DIRS:
                shutil.copytree(os.path.join(ROOT, d), os.path.join(tmp, d))
            with open(os.path.join(tmp, "art", "big.bin"), "wb") as fh:
                fh.write(os.urandom(package.MAX_THEME_BYTES))
            errors, path = package.run(tmp, out_dir=os.path.join(tmp, "dist"), images=[], log=quiet)
            self.assertIsNone(path)
            self.assertTrue(any("descomprimido" in e for e in errors))


class DesktopPackageTests(unittest.TestCase):
    """The desktop theme packages on its own too: same runtime files, checks pass."""

    def setUp(self):
        self.root = str(DESKTOP)

    def test_ships_runtime_files_only(self):
        tops = {f.split("/")[0] for f in package.collect_files(self.root)}
        self.assertEqual(tops, {"theme.json", "LICENSE", "NOTICE.txt", "css", "fonts", "art"})

    def test_checks_pass(self):
        with tempfile.TemporaryDirectory() as out:
            errors, path = package.run(self.root, out_dir=out, check_only=True, log=quiet)
            self.assertEqual(errors, [])
            self.assertIsNone(path)

    def test_store_branches_differ(self):
        self.assertEqual({t["branch"] for t in package.THEMES.values()},
                         {"store-bigpicture", "store-desktop"})


class GitignoreTests(unittest.TestCase):
    def test_dist_ignored(self):
        with open(os.path.join(REPO, ".gitignore"), encoding="utf-8") as fh:
            self.assertIn("dist/", fh.read().split())


class StoreDocTests(unittest.TestCase):
    def test_store_description_fits(self):
        import re
        with open(os.path.join(SHARED, "docs", "STORE.md"), encoding="utf-8") as fh:
            doc = fh.read()
        descs = re.findall(r"\*\*Description\*\* \(.*?```\n(.*?)```", doc, re.S)
        self.assertEqual(len(descs), len(package.THEMES), "one store description per theme")
        for desc in descs:
            desc = desc.strip()
            self.assertLessEqual(len(desc), package.MAX_DESCRIPTION)
            self.assertIn("not affiliated", desc)


if __name__ == "__main__":
    unittest.main()
