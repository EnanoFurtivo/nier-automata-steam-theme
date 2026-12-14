#!/usr/bin/env python3
"""Build the NieR-Automata Desktop CSS Loader theme.

Same pipeline as the Big Picture theme, through the shared engine (shared/dev/build.py):
sources in desktop/dev/src are written with CSS Loader's readable
class names (.steamdesktop_TitleBar, .gamelistentry_Selected, ...) and checked against
css_translations.json; CSS Loader rewrites them to Steam's hashed names when it injects.
Output goes to desktop/css/ (what desktop/theme.json injects): never edit it by hand.

css_translations.json is the file CSS Loader downloads into its themes folder
(~/homebrew/themes/css_translations.json). Override with NIER_TRANSLATIONS=path.

The raw class names in desktop/dev/aliases.txt (hand-written) are emitted next to their
friendly names, `:is(.name,.raw)`: Steam beta classes that no translations list leads to (the
beta writes some single-use hashes inline, where class mappers do not look).

Usage: python3 desktop/dev/build.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
THEME = os.path.dirname(HERE)
REPO = os.path.dirname(THEME)
SRC = os.path.join(HERE, "src")
OUT = os.path.join(THEME, "css")
ALIASES = os.path.join(HERE, "aliases.txt")
TRANSLATIONS = os.environ.get(
    "NIER_TRANSLATIONS", os.path.expanduser("~/homebrew/themes/css_translations.json"))

sys.path.insert(0, os.path.join(REPO, "shared", "dev"))
import build as shared  # noqa: E402

# global Steam classes that look like module names but are not hashed
PLAIN = {"DialogInput_Wrapper", "DialogDropDown_CurrentDisplay", "ModalPosition_Content",
         "ModalPosition_TopBar", "SVGIcon_DownArrowContextMenu", "SVGIcon_PlusCircle",
         "Shared_Radio_Group"}

HEADER = ("/* NieR-Automata Desktop theme for CSS Loader. Generated from desktop/dev/src/{rel} "
          "by desktop/dev/build.py: edit the source, not this file. */\n")


def build(src=SRC, out=OUT, translations=TRANSLATIONS, aliases=None):
    """aliases: {name: (raw class, ...)}; default aliases.txt."""
    if aliases is None:
        aliases = shared.load_aliases(ALIASES)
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
            text = shared.transform(css, by_name, used, unknown, prev_for=frozenset(),
                                    aliases=aliases)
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
