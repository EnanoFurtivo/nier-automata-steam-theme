#!/usr/bin/env python3
"""Link a theme folder of this repo into CSS Loader's themes folder (local development).

    python3 shared/dev/link_theme.py --theme bigpicture   # ~/homebrew/themes/NieR-Automata -> bigpicture/
    python3 shared/dev/link_theme.py --theme desktop      # ~/homebrew/themes/NieR-Automata Desktop -> desktop/

The link is named after the theme's "name" in theme.json, the folder CSS Loader serves as
/themes_custom/<name>/. fonts/ and art/ are committed symlinks inside each theme folder, so
nothing else needs linking. An existing link is replaced; a real folder (a store install, for
example) is left alone. Safe to run again. Reload the themes in CSS Loader afterwards.
"""
import argparse
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
THEMES = ("bigpicture", "desktop")


def link(theme, themes_dir):
    folder = os.path.join(REPO, theme)
    with open(os.path.join(folder, "theme.json"), encoding="utf-8") as fh:
        name = json.load(fh)["name"]
    dest = os.path.join(themes_dir, name)
    if os.path.lexists(dest) and not os.path.islink(dest):
        raise RuntimeError(f"{dest} existe y no es un enlace: no lo toco")
    os.makedirs(themes_dir, exist_ok=True)
    tmp = dest + ".link-tmp"
    if os.path.lexists(tmp):
        os.remove(tmp)
    os.symlink(folder, tmp)
    os.replace(tmp, dest)  # atomic: CSS Loader never sees the link missing
    return dest, folder


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--theme", required=True, choices=THEMES)
    ap.add_argument("--themes-dir", default=os.path.expanduser("~/homebrew/themes"),
                    help="carpeta de temas de CSS Loader (por defecto ~/homebrew/themes)")
    args = ap.parse_args(argv)
    try:
        dest, folder = link(args.theme, args.themes_dir)
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(f"{dest} -> {folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
