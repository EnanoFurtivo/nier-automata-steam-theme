import json
import os
import re
import tempfile
import unittest
import urllib.parse

from shared.tests.helpers import THEMES, TRANSLATIONS, require_translations, theme_build

URL_RX = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)")


def css_files(root):
    found = {}
    for base, _, files in os.walk(root):
        for f in files:
            if f.endswith(".css"):
                path = os.path.join(base, f)
                found[os.path.relpath(path, root)] = path
    return found


def read(path):
    with open(path, "rb") as fh:
        return fh.read()


class GeneratedCssTests(unittest.TestCase):
    """Both themes: bigpicture/css and desktop/css match a fresh build of their dev/src."""

    def each_theme(self):
        for theme, root in THEMES.items():
            with self.subTest(theme=theme):
                yield theme, root, theme_build(theme)

    def test_css_up_to_date(self):
        require_translations(self)
        for theme, _, wrapper in self.each_theme():
            with tempfile.TemporaryDirectory() as tmp:
                wrapper.build(out=tmp, translations=str(TRANSLATIONS))
                fresh, committed = css_files(tmp), css_files(wrapper.OUT)
                self.assertEqual(sorted(fresh), sorted(committed))
                for rel, path in fresh.items():
                    self.assertEqual(read(path), read(committed[rel]),
                                     f"{theme}/css/{rel} está desactualizado: correr {theme}/dev/build.py")

    def test_braces_balanced(self):
        for theme, _, wrapper in self.each_theme():
            for rel, path in css_files(wrapper.OUT).items():
                text = re.sub(r"/\*.*?\*/", "", read(path).decode("utf-8"), flags=re.S)
                text = re.sub(r"url\(\s*(['\"]?)data:.*?\1\s*\)", "", text, flags=re.S)
                text = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', "", text)
                depth = 0
                for ch in text:
                    depth += (ch == "{") - (ch == "}")
                    self.assertGreaterEqual(depth, 0, f"{theme}/css/{rel}: llave de cierre sobrante")
                self.assertEqual(depth, 0, f"{theme}/css/{rel}: llaves sin balancear")

    def test_urls_resolve(self):
        """Every /themes_custom/<theme name>/... URL points at a file inside the theme folder
        (fonts/ and art/ through the committed symlinks to shared/)."""
        for theme, root, wrapper in self.each_theme():
            with open(root / "theme.json", encoding="utf-8") as fh:
                name = json.load(fh)["name"]
            prefix = "/themes_custom/" + urllib.parse.quote(name) + "/"
            checked = 0
            for rel, path in css_files(wrapper.OUT).items():
                for m in URL_RX.finditer(read(path).decode("utf-8")):
                    url = m.group(2).strip()
                    if url.startswith("data:"):
                        continue
                    self.assertFalse(url.startswith("/themes_custom/") and not url.startswith(prefix),
                                     f"{theme}/css/{rel}: {url} no es de {name}")
                    if not url.startswith(prefix):
                        continue
                    target = root / urllib.parse.unquote(url[len(prefix):].split("?")[0].split("#")[0])
                    self.assertTrue(target.is_file(), f"{theme}/css/{rel}: {url}")
                    checked += 1
            self.assertGreater(checked, 0)

    def test_no_unknown_names(self):
        require_translations(self)
        for theme, _, wrapper in self.each_theme():
            with tempfile.TemporaryDirectory() as tmp:
                result = wrapper.build(out=tmp, translations=str(TRANSLATIONS))
            self.assertEqual(result.unknown, set())


if __name__ == "__main__":
    unittest.main()
