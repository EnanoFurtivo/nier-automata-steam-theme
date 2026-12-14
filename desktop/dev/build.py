#!/usr/bin/env python3
"""Build the NieR-Automata Desktop CSS Loader theme.

Same pipeline as the Big Picture theme (dev/build.py at the repo root, which becomes
shared/dev/build.py): sources in desktop/dev/src are written with CSS Loader's readable
class names (.steamdesktop_TitleBar, .gamelistentry_Selected, ...) and checked against
css_translations.json; CSS Loader rewrites them to Steam's hashed names when it injects.
Output goes to desktop/css/ (what desktop/theme.json injects): never edit it by hand.

css_translations.json is the file CSS Loader downloads into its themes folder
(~/homebrew/themes/css_translations.json). Override with NIER_TRANSLATIONS=path.

Usage: python3 desktop/dev/build.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
THEME = os.path.dirname(HERE)
REPO = os.path.dirname(THEME)
SRC = os.path.join(HERE, "src")
OUT = os.path.join(THEME, "css")
TRANSLATIONS = os.environ.get(
    "NIER_TRANSLATIONS", os.path.expanduser("~/homebrew/themes/css_translations.json"))

# the shared build lives at dev/ today and moves to shared/dev/ with the repo split
for candidate in (os.path.join(REPO, "shared", "dev"), os.path.join(REPO, "dev")):
    if os.path.isfile(os.path.join(candidate, "build.py")):
        sys.path.insert(0, candidate)
        break
import build as shared  # noqa: E402

# global Steam classes that look like module names but are not hashed
PLAIN = {"DialogInput_Wrapper", "DialogDropDown_CurrentDisplay", "ModalPosition_Content",
         "ModalPosition_TopBar", "SVGIcon_DownArrowContextMenu", "SVGIcon_PlusCircle",
         "Shared_Radio_Group"}

HEADER = ("/* NieR-Automata Desktop theme for CSS Loader. Generated from desktop/dev/src/{rel} "
          "by desktop/dev/build.py: edit the source, not this file. */\n")


def build(src=SRC, out=OUT, translations=TRANSLATIONS):
    by_name = shared.load_lists(translations)
    used, unknown = set(), set()
    n = 0
    for root, _, files in os.walk(src):
        for f in sorted(files):
            if not f.endswith(".css"):
                continue
            path = os.path.join(root, f)
            rel = os.path.relpath(path, src)
            dst = os.path.join(out, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(path, encoding="utf-8") as fh:
                css = fh.read()
            # no previous-hash fallback: desktop Steam follows the latest translations
            text = shared.transform(css, by_name, used, unknown, prev_for=frozenset())
            with open(dst, "w", encoding="utf-8") as fh:
                fh.write(HEADER.format(rel=rel) + text)
            n += 1
    return shared.BuildResult(n, used, unknown - PLAIN)


def main():
    result = build()
    print(f"built {result.files} files, {len(result.used)} mapped class names")
    if result.unknown:
        print("WARNING: names that look like Steam classes but are not in css_translations.json:")
        for u in sorted(result.unknown):
            print("  ", u)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
