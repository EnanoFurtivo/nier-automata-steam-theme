"""DeckThemes' CSS check: every shipped CSS file must pass the Nu Html Checker (vnu --css).

DeckThemes (CssLoader-ThemeApi, Services/Css/VnuCssVerifier.cs) runs
`vnu --css --asciiquotes --verbose` on a submission's CSS and rejects it on any "error:" line.
Its vnu build is older than the current release, so a pattern list covers what that build
rejected on our first submissions (2026-12-16) and the current release accepts. When
~/.cache/nier-vnu/vnu.jar and java are present, the files also go through vnu itself, offline.
"""
import os
import re
import shutil
import subprocess
import unittest

from shared.tests.helpers import REPO

import package

VNU = os.path.expanduser("~/.cache/nier-vnu/vnu.jar")

# what DeckThemes' vnu rejected, with the message it gave
REJECTED = [
    (re.compile(r"(?:min-|max-)?device-(?:width|height|aspect-ratio)\s*:"), "deprecated media feature"),
    (re.compile(r"(?:^|[;{\s])rx\s*:"), 'property "rx" does not exist'),
    (re.compile(r"\banchor-name\s*:|\bposition-anchor\s*:|\banchor\("), "anchor positioning: parse error"),
    (re.compile(r"\boverflow-clip-margin\s*:"), 'property "overflow-clip-margin" does not exist'),
    # a number times var() inside a custom property's calc(): "the types are incompatible"
    (re.compile(r"^\s*--[\w-]+\s*:[^;]*\b\d+(?:\.\d+)?\s*\*\s*var\(", re.M), "number * var() in a custom property"),
]


def shipped_css(theme):
    root = os.path.join(str(REPO), package.THEMES[theme]["dir"])
    return [os.path.join(root, f) for f in package.collect_files(root) if f.endswith(".css")]


class StoreValidatorTests(unittest.TestCase):
    def test_no_feature_deckthemes_rejected(self):
        for theme in package.THEMES:
            for path in shipped_css(theme):
                with open(path, encoding="utf-8") as fh:
                    css = fh.read()
                for pattern, why in REJECTED:
                    m = pattern.search(css)
                    if m:
                        line = css.count("\n", 0, m.start()) + 1
                        self.fail(f"{os.path.relpath(path, REPO)}:{line}: {why}")

    @unittest.skipUnless(os.path.isfile(VNU) and shutil.which("java"), "vnu.jar or java missing")
    def test_vnu_finds_no_error(self):
        for theme in package.THEMES:
            files = sorted(shipped_css(theme))
            res = subprocess.run(["java", "-jar", VNU, "--css", "--asciiquotes", "--verbose", *files],
                                 capture_output=True, text=True, timeout=300)
            errors = [line for line in res.stderr.splitlines() if "error:" in line]
            self.assertEqual(errors, [], f"{theme}: vnu errors")


if __name__ == "__main__":
    unittest.main()
