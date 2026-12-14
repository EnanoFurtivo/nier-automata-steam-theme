#!/usr/bin/env python3
"""Build the NieR-Automata (Big Picture / game mode) CSS Loader theme.

Thin wrapper over the shared engine (shared/dev/build.py): sources in bigpicture/dev/src
are written with CSS Loader's readable class names and checked against
css_translations.json; output goes to bigpicture/css/ (what bigpicture/theme.json injects):
never edit it by hand.

The names listed in bigpicture/dev/prev_hash_needed.txt also get the previous-hash
fallback for clients one build behind (see the engine's docstring);
`--detect-prev-hash [steamui/css dir]` rewrites that list from the Steam client's own CSS.
The raw class names in bigpicture/dev/aliases.txt (hand-written) are emitted next to their
friendly names: Steam beta classes that no translations list leads to.

css_translations.json: $NIER_TRANSLATIONS, else next to the repo, else
~/homebrew/themes/css_translations.json (CSS Loader's copy).

Usage: python3 bigpicture/dev/build.py [--detect-prev-hash [DIR]]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
THEME = os.path.dirname(HERE)
REPO = os.path.dirname(THEME)
SRC = os.path.join(HERE, "src")
OUT = os.path.join(THEME, "css")
PREV_NEEDED = os.path.join(HERE, "prev_hash_needed.txt")
ALIASES = os.path.join(HERE, "aliases.txt")

sys.path.insert(0, os.path.join(REPO, "shared", "dev"))
import build as shared  # noqa: E402

TRANSLATIONS = shared.DEFAULT_TRANSLATIONS

HEADER = ("/* NieR-Automata theme for CSS Loader. Generated from bigpicture/dev/src/{rel} "
          "by bigpicture/dev/build.py: edit the source, not this file. */\n")


def build(src=SRC, out=OUT, translations=TRANSLATIONS, prev_for=None, aliases=None):
    """prev_for: names that get the fallback; default the tracked list.
    aliases: {name: (raw class, ...)}; default aliases.txt."""
    if prev_for is None:
        prev_for = shared.load_prev_needed(PREV_NEEDED)
    if aliases is None:
        aliases = shared.load_aliases(ALIASES)
    return shared.build(src, out, translations, prev_for=prev_for, header=HEADER,
                        aliases=aliases)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] == "--detect-prev-hash":
        css_dir = args[1] if len(args) > 1 else shared.STEAMUI_CSS
        names = shared.detect_prev_needed(css_dir, TRANSLATIONS, SRC)
        shared.write_prev_needed(PREV_NEEDED, names,
                                 "python3 bigpicture/dev/build.py --detect-prev-hash")
        print(f"{len(names)} names need the previous-hash fallback -> "
              f"{os.path.relpath(PREV_NEEDED, REPO)}")
    return shared.report(build())


if __name__ == "__main__":
    sys.exit(main())
