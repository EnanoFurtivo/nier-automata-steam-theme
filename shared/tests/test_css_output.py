import os
import re
import tempfile
import unittest

from tests.helpers import THEME, TRANSLATIONS, require_translations

import build

URL_RX = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)")
PREFIX = "/themes_custom/NieR-Automata/"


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
    def test_css_up_to_date(self):
        require_translations(self)
        with tempfile.TemporaryDirectory() as tmp:
            build.build(build.SRC, tmp, str(TRANSLATIONS))
            fresh, committed = css_files(tmp), css_files(build.OUT)
            self.assertEqual(sorted(fresh), sorted(committed))
            for rel, path in fresh.items():
                self.assertEqual(read(path), read(committed[rel]), f"css/{rel} está desactualizado: correr dev/build.py")

    def test_braces_balanced(self):
        for rel, path in css_files(build.OUT).items():
            text = re.sub(r"/\*.*?\*/", "", read(path).decode("utf-8"), flags=re.S)
            text = re.sub(r"url\(\s*(['\"]?)data:.*?\1\s*\)", "", text, flags=re.S)
            text = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', "", text)
            depth = 0
            for ch in text:
                depth += (ch == "{") - (ch == "}")
                self.assertGreaterEqual(depth, 0, f"css/{rel}: llave de cierre sobrante")
            self.assertEqual(depth, 0, f"css/{rel}: llaves sin balancear")

    def test_urls_resolve(self):
        checked = 0
        for rel, path in css_files(build.OUT).items():
            for m in URL_RX.finditer(read(path).decode("utf-8")):
                url = m.group(2).strip()
                if url.startswith("data:") or not url.startswith(PREFIX):
                    continue
                target = THEME / url[len(PREFIX):].split("?")[0].split("#")[0]
                self.assertTrue(target.is_file(), f"css/{rel}: {url}")
                checked += 1
        self.assertGreater(checked, 0)

    def test_no_unknown_names(self):
        require_translations(self)
        with tempfile.TemporaryDirectory() as tmp:
            result = build.build(build.SRC, tmp, str(TRANSLATIONS))
        self.assertEqual(result.unknown, set())


if __name__ == "__main__":
    unittest.main()
