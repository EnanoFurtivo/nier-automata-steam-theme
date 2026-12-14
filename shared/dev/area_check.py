#!/usr/bin/env python3
"""Check that an area branch only changes its own paths (run by .github/workflows/combine.yml
and .github/workflows/beta.yml).

    python3 shared/dev/area_check.py AREA [BASE]     # BASE defaults to origin/main
    ... | python3 shared/dev/area_check.py --owners  # "OWNER<TAB>PATH" for each path on stdin

Each long-lived branch owns one area of the repo (shared/docs/DEVELOPMENT.md):

    bigpicture             bigpicture/**, except its store and deck paths
    desktop                desktop/**, except its store paths
    storepages-bigpicture  bigpicture/dev/src/store/**, bigpicture/css/store/**,
                           bigpicture/dev/store/**
    storepages-desktop     the same three folders under desktop/
    deck                   bigpicture/dev/src/deck/**, bigpicture/css/deck/**,
                           bigpicture/dev/deck/** (Steam Deck adaptations of Big Picture)
    audio                  audio/**
    shared                 shared/** and everything outside the folders above
                           (README.md, LICENSE, .gitignore, .github/**, screenshots/, ...)

theme.json stays with its theme area. The beta lane (.github/workflows/beta.yml) has two more
branches, each limited to its whole theme folder (store paths included):

    beta-bigpicture  bigpicture/**
    beta-desktop     desktop/**

It lists `git diff --name-only --no-renames BASE...HEAD` (what HEAD changed since it last met
BASE; --no-renames so a move lists both its old and its new path) and exits 1 naming every
path outside AREA, 0 when there is none.
"""
import subprocess
import sys

FOLDERS = {"bigpicture": "bigpicture", "desktop": "desktop", "audio": "audio"}
# lanes inside a theme folder (sources, output, tools), carved out of the theme's area: the
# store pages of each theme, and the Steam Deck adaptations of Big Picture
SUBAREAS = {f"storepages-{theme}": (f"{theme}/dev/src/store", f"{theme}/css/store",
                                     f"{theme}/dev/store") for theme in ("bigpicture", "desktop")}
SUBAREAS["deck"] = ("bigpicture/dev/src/deck", "bigpicture/css/deck", "bigpicture/dev/deck")
# beta branches: they may change the whole folder of the theme they stand in for
BETA = {"beta-bigpicture": "bigpicture", "beta-desktop": "desktop"}
AREAS = tuple(FOLDERS) + tuple(SUBAREAS) + ("shared",) + tuple(BETA)


def _inside(path, folder):
    return path == folder or path.startswith(folder + "/")


def owner(path):
    """The area that owns `path` (repo-relative, with "/")."""
    for area, folders in SUBAREAS.items():
        if any(_inside(path, f) for f in folders):
            return area
    for area, folder in FOLDERS.items():
        if _inside(path, folder):
            return area
    return "shared"


def outside(area, paths):
    """The paths among `paths` that `area` does not own."""
    if area not in AREAS:
        raise ValueError(f"unknown area {area!r} (expected one of {', '.join(AREAS)})")
    if area in BETA:
        return [p for p in paths if not _inside(p, BETA[area])]
    return [p for p in paths if owner(p) != area]


def changed_paths(base, head="HEAD"):
    out = subprocess.run(["git", "-c", "core.quotepath=off", "diff", "--name-only", "--no-renames",
                          f"{base}...{head}"], capture_output=True, text=True, check=True).stdout
    return [p for p in out.splitlines() if p]


def main(argv=None, stdin=None):
    args = sys.argv[1:] if argv is None else argv
    if args == ["--owners"]:
        for p in (stdin or sys.stdin).read().splitlines():
            if p:
                print(f"{owner(p)}\t{p}")
        return 0
    if not 1 <= len(args) <= 2 or args[0].startswith("-"):
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    area, base = args[0], (args[1] if len(args) > 1 else "origin/main")
    try:
        paths = changed_paths(base)
        bad = outside(area, paths)
    except (ValueError, subprocess.CalledProcessError) as e:
        print(f"area_check: {e}", file=sys.stderr)
        return 2
    if bad:
        print(f"area_check: the {area} branch changes {len(bad)} path(s) outside its area:")
        for p in bad:
            print(f"  {p}  (owned by {owner(p)})")
        return 1
    print(f"area_check: {len(paths)} changed path(s), all inside the {area} area")
    return 0


if __name__ == "__main__":
    sys.exit(main())
