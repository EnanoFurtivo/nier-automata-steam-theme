#!/usr/bin/env python3
"""Shared build engine for the repo's CSS Loader themes (NieR-Automata, NieR-Automata Desktop).

Each theme has a thin wrapper (bigpicture/dev/build.py, desktop/dev/build.py) that picks its
sources, output folder and options and calls build() here. Run the wrappers, not this file.

Source CSS (<theme>/dev/src/**.css) is written with CSS Loader "friendly" class names
(e.g. .mainmenu_Item or ._EifR99lo_FieldLeftColumn). CSS Loader rewrites every
known name to the LATEST hash listed in css_translations.json when it injects.

On SteamOS-like installs the Steam client can lag one build behind that list
(steamdeck_stable), so for each friendly name we also emit the previous hash as
an attribute selector, which CSS Loader does not rewrite:

    .mainmenu_Item   ->   :is(.mainmenu_Item,[class~='_2w9TpQwxU7vcwaAbf3KGv_'])

The fallback is emitted ONLY for the names listed in the theme's prev_hash_needed.txt
(bigpicture/dev/prev_hash_needed.txt; the desktop theme uses none); every other name stays
a plain class. An attribute alternative in the key compound stops Chromium from bucketing
the rule by class, so each such rule is tried on every element: emitting it for every name
made Big Picture's style recalculation 4-7 times slower (a Novedades/Amigos switch ~1 s of
style work instead of ~0.2 s).

detect_prev_needed() (`python3 bigpicture/dev/build.py --detect-prev-hash [steamui/css dir]`)
rewrites that list: the names the theme uses whose PREVIOUS hash still appears in the Steam
client's own CSS (default ~/.local/share/Steam/steamui/css). Run it after a Steam update,
then build.
"""
import json
import os
import re
import sys
from collections import namedtuple

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
STEAMUI_CSS = os.path.expanduser("~/.local/share/Steam/steamui/css")


def _default_translations():
    """css_translations.json: $NIER_TRANSLATIONS, else next to the repo (a checkout inside
    ~/homebrew/themes), else CSS Loader's own copy in ~/homebrew/themes."""
    env = os.environ.get("NIER_TRANSLATIONS")
    if env:
        return env
    beside = os.path.join(os.path.dirname(REPO), "css_translations.json")
    if os.path.isfile(beside):
        return beside
    return os.path.expanduser("~/homebrew/themes/css_translations.json")


DEFAULT_TRANSLATIONS = _default_translations()

HEADER = ("/* NieR-Automata theme for CSS Loader. Generated from {src}/{rel} by {script}: "
          "edit the source, not this file. */\n")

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


def load_prev_needed(path):
    """Friendly names that get the previous-hash fallback."""
    if not os.path.isfile(path):
        return frozenset()
    with open(path, encoding="utf-8") as fh:
        return frozenset(l.strip() for l in fh if l.strip() and not l.startswith("#"))


def load_aliases(path):
    """Raw class names that a friendly name also matches, {name: (raw, ...)}, from a theme's
    aliases file: one `friendly raw [raw ...]` per line, `#` starts a comment. They cover a
    Steam build whose hashes the translations file does not hold yet (the Steam beta), and
    modules that the translations file lists under another module's names. Each alias is
    emitted as a class next to the name, `:is(.name,.raw)`, so CSS Loader still rewrites it
    once its translations list it as an older value."""
    aliases = {}
    if not os.path.isfile(path):
        return aliases
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            words = line.split("#", 1)[0].split()
            if len(words) >= 2:
                aliases[words[0]] = aliases.get(words[0], ()) + tuple(words[1:])
    return aliases


def transform_selector_text(text, by_name, used, unknown, prev_for=None, aliases=None):
    def rep(m):
        name = m.group(1)
        vals = by_name.get(name)
        if not vals:
            if re.match(r"^_?[A-Za-z0-9]+_[A-Z]", name) and name not in ("Panel",):
                unknown.add(name)
            return m.group(0)
        used.add(name)
        prev = previous_hash(vals) if prev_for is None or name in prev_for else None
        alts = [f"[class~='{prev}']"] if prev else []
        alts += [f".{raw}" for raw in (aliases or {}).get(name, ())]
        if not alts:
            return m.group(0)
        return f":is(.{name},{','.join(alts)})"
    return CLASS_TOKEN.sub(rep, text)


def transform(css, by_name, used, unknown, prev_for=None, aliases=None):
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
                prelude = transform_selector_text(prelude, by_name, used, unknown, prev_for,
                                                  aliases)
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


def build(src, out, translations, prev_for=frozenset(), header=None, aliases=None):
    """Transform every .css under src into out.

    prev_for: names that get the previous-hash fallback (None = every name, frozenset() =
    none). aliases: {name: (raw class, ...)} emitted next to the name (load_aliases).
    header: first line of each file, with {rel} for the source path relative to src
    (default: HEADER with src and out relative to the repo)."""
    if header is None:
        header = HEADER.format(src=os.path.relpath(src, REPO), rel="{rel}",
                               script="a theme's dev/build.py")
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
            with open(dst, "w", encoding="utf-8") as fh:
                fh.write(header.format(rel=rel)
                         + transform(css, by_name, used, unknown, prev_for, aliases))
            n += 1
    return BuildResult(n, used, unknown)


def detect_prev_needed(css_dir, translations, src):
    """Names the theme uses whose previous hash is still in the client's CSS."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        used = build(src, tmp, translations, prev_for=frozenset()).used
    text = ""
    for f in sorted(os.listdir(css_dir)):
        if f.endswith(".css"):
            with open(os.path.join(css_dir, f), encoding="utf-8", errors="replace") as fh:
                text += fh.read()
    tokens = set(re.findall(r"\.(-?[_a-zA-Z][_a-zA-Z0-9-]*)", text))
    by_name = load_lists(translations)
    return sorted(n for n in used if previous_hash(by_name[n]) in tokens)


def write_prev_needed(path, names, command):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("# names whose previous hash the Steam client still uses: written by\n"
                 f"# `{command}`, read by the build\n")
        fh.write("".join(n + "\n" for n in names))


def report(result):
    """Print the build summary; return the exit status (1 if any name is unknown)."""
    print(f"built {result.files} files, {len(result.used)} mapped class names")
    if result.unknown:
        print("WARNING: names that look like Steam classes but are not in css_translations.json:")
        for u in sorted(result.unknown):
            print("  ", u)
        return 1
    return 0


if __name__ == "__main__":
    print("This is the shared engine: run python3 bigpicture/dev/build.py or "
          "python3 desktop/dev/build.py", file=sys.stderr)
    sys.exit(2)
