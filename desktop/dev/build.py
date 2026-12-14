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

# The store pages tab (store.steampowered.com) is also the store that Big Picture shows, where
# the site marks <html> with GamepadMode (DesktopUI in the desktop client). Every rule of the
# files injected there must stay out of it, so the build adds this condition to the first
# compound of each selector. :where() adds no specificity, so the desktop look is unchanged.
GUARD = ":where(:root:not(.GamepadMode), :root:not(.GamepadMode) *)"
# at-rules whose blocks hold rules; the others (@font-face, @keyframes, ...) are copied as they are
GROUPING = ("@media", "@supports", "@layer", "@container")


def store_reaching(theme_json=os.path.join(THEME, "theme.json")):
    """Source paths (relative to src) that theme.json injects into the store pages tab, directly
    or through `everywhere`. The store's own files (store/) carry their own guard."""
    import json
    with open(theme_json, encoding="utf-8") as fh:
        theme = json.load(fh)
    maps = [theme.get("inject", {})]
    for patch in theme.get("patches", {}).values():
        maps += [v for v in patch.get("values", {}).values() if isinstance(v, dict)]
    out = set()
    for m in maps:
        for path, tabs in m.items():
            if path.startswith("css/") and {"everywhere", "storepages"} & set(tabs):
                rel = path[len("css/"):]
                if not rel.startswith("store/"):
                    out.add(rel)
    return out


def _skip_block(css, i):
    """css[i] == '{': index just past its matching '}' (comments and strings skipped)."""
    depth = 0
    while i < len(css):
        c = css[i]
        if css.startswith("/*", i):
            i = css.index("*/", i + 2) + 2
            continue
        if c in "\"'":
            i = css.index(c, i + 1) + 1
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise ValueError("unbalanced braces")


def _split_top(text, seps):
    """Split text at characters in seps that sit outside (), [] and strings."""
    parts, depth, cur, quote = [], 0, "", None
    for c in text:
        if quote:
            cur += c
            if c == quote:
                quote = None
            continue
        if c in "\"'":
            quote = c
        elif c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        elif c in seps and depth == 0:
            parts.append(cur)
            cur = ""
            continue
        cur += c
    parts.append(cur)
    return parts


def _guard_selector(sel):
    """Add GUARD to the first compound of one complex selector, before any pseudo-element."""
    sel = sel.strip()
    first = _split_top(sel, " >+~")[0]
    pseudo = first.find("::")
    at = pseudo if pseudo >= 0 else len(first)
    return sel[:at] + GUARD + sel[at:]


def guard(css):
    """Return css with GUARD in every style rule's selectors (inside grouping at-rules too)."""
    out, i, n = [], 0, len(css)
    while i < n:
        j = i
        # the prelude runs to the next '{' or ';' outside comments and strings
        while j < n and css[j] not in "{;":
            if css.startswith("/*", j):
                j = css.index("*/", j + 2) + 2
            elif css[j] in "\"'":
                j = css.index(css[j], j + 1) + 1
            else:
                j += 1
        if j >= n:
            out.append(css[i:])
            break
        prelude = css[i:j]
        # comments before the selector stay where they are; comments inside it are dropped
        lead, k = "", 0
        while True:
            m = len(prelude[k:]) - len(prelude[k:].lstrip())
            k += m
            if prelude.startswith("/*", k):
                end = prelude.index("*/", k + 2) + 2
                k = end
                continue
            break
        lead = prelude[:k]
        head = prelude[k:]
        if css[j] == ";":                      # @import / @charset ...
            out.append(css[i:j + 1])
            i = j + 1
            continue
        end = _skip_block(css, j)
        if head.startswith("@"):
            if head.split(None, 1)[0].lower() in GROUPING:
                out.append(prelude + "{" + guard(css[j + 1:end - 1]) + "}")
            else:
                out.append(css[i:end])
        else:
            import re
            plain = re.sub(r"/\*.*?\*/", "", head, flags=re.S)
            sels = [s for s in _split_top(plain, ",") if s.strip()]
            out.append(lead + ",\n".join(_guard_selector(s) for s in sels) + " " + css[j:end])
        i = end
    return "".join(out)


def build(src=SRC, out=OUT, translations=TRANSLATIONS, aliases=None):
    """aliases: {name: (raw class, ...)}; default aliases.txt."""
    if aliases is None:
        aliases = shared.load_aliases(ALIASES)
    by_name = shared.load_lists(translations)
    guarded = store_reaching()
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
            if rel.replace(os.sep, "/") in guarded:
                text = guard(text)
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
