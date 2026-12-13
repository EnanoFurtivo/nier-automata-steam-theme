#!/usr/bin/env python3
"""Build the NieR-Automata CSS Loader theme.

Source CSS (dev/src/**.css) is written with CSS Loader "friendly" class names
(e.g. .mainmenu_Item or ._EifR99lo_FieldLeftColumn). CSS Loader rewrites every
known name to the LATEST hash listed in css_translations.json when it injects.

On SteamOS-like installs the Steam client can lag one build behind that list
(steamdeck_stable), so for each friendly name we also emit the previous hash as
an attribute selector, which CSS Loader does not rewrite:

    .mainmenu_Item   ->   :is(.mainmenu_Item,[class~='_2w9TpQwxU7vcwaAbf3KGv_'])

The theme therefore matches today's client and keeps matching after Steam
updates. Output goes to css/ (what theme.json injects).

Usage: python3 dev/build.py
"""
import json
import os
import re
import sys
from collections import namedtuple

HERE = os.path.dirname(os.path.abspath(__file__))
THEME = os.path.dirname(HERE)
SRC = os.path.join(HERE, "src")
OUT = os.path.join(THEME, "css")
DEFAULT_TRANSLATIONS = os.path.join(os.path.dirname(THEME), "css_translations.json")

BuildResult = namedtuple("BuildResult", "files used unknown")

FRIENDLY_RX = re.compile(r"^[a-z][a-z0-9]*_[A-Za-z][A-Za-z0-9-]*$")
CLASS_TOKEN = re.compile(r"\.(-?[_a-zA-Z][_a-zA-Z0-9-]*)")
HASH_RX = re.compile(r"^-?[_a-zA-Z][_a-zA-Z0-9-]{12,}$")


def load_lists(path):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    by_name = {}
    for uid, vals in data.items():
        for v in vals:
            by_name.setdefault(v, vals)
    return by_name


def previous_hash(vals):
    """The hash the client used one build before the latest, if any."""
    if len(vals) < 2:
        return None
    prev, latest, uid_form = vals[-2], vals[-1], vals[0]
    if prev in (latest, uid_form) or FRIENDLY_RX.match(prev):
        return None
    # old readable forms: module_Class_2w9Tp / module_Class_
    if re.match(r"^[a-z][a-z0-9]*_[A-Za-z0-9-]+_", prev):
        return None
    # pure hashes look like _2w9TpQwxU7vcwaAbf3KGv_ / S-_LaQG5eEOM2HWZ-geJI
    if not HASH_RX.match(prev) or not re.search(r"\d", prev) or len(prev) < 18:
        return None
    return prev


def transform_selector_text(text, by_name, used, unknown):
    def rep(m):
        name = m.group(1)
        vals = by_name.get(name)
        if not vals:
            if re.match(r"^_?[A-Za-z0-9]+_[A-Z]", name) and name not in ("Panel",):
                unknown.add(name)
            return m.group(0)
        used.add(name)
        prev = previous_hash(vals)
        if not prev:
            return m.group(0)
        return f":is(.{name},[class~='{prev}'])"
    return CLASS_TOKEN.sub(rep, text)


def transform(css, by_name, used, unknown):
    # strip comments
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out = []
    # walk rule by rule; only touch selector preludes (text before "{"), never
    # declarations (urls, numbers like .5s, font names...)
    i = 0
    depth = 0
    buf = ""
    while i < len(css):
        ch = css[i]
        if ch == "{":
            prelude = buf
            if not prelude.strip().startswith("@"):
                prelude = transform_selector_text(prelude, by_name, used, unknown)
            out.append(prelude + "{")
            buf = ""
            depth += 1
        elif ch == "}":
            out.append(buf + "}")
            buf = ""
            depth -= 1
        elif ch == ";" :
            out.append(buf + ";")
            buf = ""
        else:
            buf += ch
        i += 1
    out.append(buf)
    text = "".join(out)
    # tidy blank lines
    return re.sub(r"\n\s*\n+", "\n", text).strip() + "\n"


def build(src, out, translations):
    by_name = load_lists(translations)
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
            header = f"/* NieR-Automata theme for CSS Loader. Generated from dev/src/{rel} by dev/build.py: edit the source, not this file. */\n"
            with open(dst, "w", encoding="utf-8") as fh:
                fh.write(header + transform(css, by_name, used, unknown))
            n += 1
    return BuildResult(n, used, unknown)


def main():
    result = build(SRC, OUT, DEFAULT_TRANSLATIONS)
    print(f"built {result.files} files, {len(result.used)} mapped class names")
    if result.unknown:
        print("WARNING: names that look like Steam classes but are not in css_translations.json:")
        for u in sorted(result.unknown):
            print("  ", u)


if __name__ == "__main__":
    sys.exit(main())
