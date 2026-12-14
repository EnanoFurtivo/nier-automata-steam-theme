"""Map Steam UI CSS-module class hashes from one client build to another.

CSS Loader rewrites the class names a theme uses to the LAST value of each list in
its translations file (DeckThemes' stable.json / beta.json, format
{uid: [aliases..., hashes oldest -> newest]}). When Valve ships a client whose
hashes DeckThemes does not list yet, a theme matches nothing there. The Steam Deck
beta of Dec 2026 is such a client: its UI moved from webpack to Vite/Rolldown and
every class hash changed (`_2w9TpQwxU7vcwaAbf3KGv_` style -> `c1eoWoB8Zpw-` style).

`map` reads two steamui/ dirs, the build the translations describe (--stable) and
the new one (--beta), and writes the translations with the new hash appended to
every list whose current hash it matched. Two kinds of evidence:

  keys  CSS-module export objects ({ClassKey: hash}) are read from both bundles
        (webpack: `e.exports={Key:"hash"}`; Vite: ``a=`hash-` `` bindings collected
        in `{Key:a}`) and modules are paired by the overlap of their class keys,
        ties broken by the CSS evidence. In a pair, a shared key maps its hash.
  css   Vite inlines most class strings and drops many export objects, so the
        stylesheets are aligned too: each stable module's rules are located in
        the new CSS by selector shape and property families (hashes blanked out)
        and the hashes at the same places in aligned selectors are paired.

A hash is mapped when the evidence agrees: one source, or both naming the same new
hash. The beta CSS holds several copies of some stylesheets, each with its own
hashes, of which the JS uses one: when the CSS fits several copies, the one the
JS uses wins. Ties, disagreements and anything else unsettled are left unmapped
and reported, never guessed. steamui/ keeps files of older builds; only the
files of the current build are read (see `live_files`).

`translate` does what CSS Loader does at injection time: it copies a built css/
dir, rewriting every class name found in a translations list to that list's last
value, so the theme can be tried with a translations file CSS Loader does not have.

Usage:
    python3 -m shared.dev.tools.beta_map [map] --stable DIR --beta DIR \\
        --translations stable.json --out beta-local.json [--report report.json]
    python3 -m shared.dev.tools.beta_map translate --translations beta-local.json \\
        --src css --out DIR
"""
import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict, namedtuple
from difflib import SequenceMatcher

# ---------------------------------------------------------------- JS bundles

IDENT = r"[A-Za-z_$][\w$]*"
DQ_STR = r'"[^"\\\n]*"'
TPL_STR = r"`[^`\\$]*`"  # template literal without ${...}
KEY = rf"(?:{IDENT}|{DQ_STR})"
VALUE = rf"(?:{DQ_STR}|{TPL_STR}|{IDENT})"
PROP = rf"{KEY}:{VALUE}"
# An object literal whose properties are all `key:"string"` or `key:identifier`.
OBJECT_RX = re.compile(rf"\{{{PROP}(?:,{PROP})*\}}")
PROP_RX = re.compile(rf"({KEY}):({VALUE})")
# `name=`hash`` / `name="hash"`: a declaration or assignment, not `a.b=` or `a==`.
BINDING_RX = re.compile(rf"(?<![\w$.=!<>])({IDENT})=({TPL_STR}|{DQ_STR})")
# Relative imports of an ES module: static, dynamic and Vite's __vite__mapDeps list.
IMPORT_RX = re.compile(r"""["'`]\./((?:css/)?[\w~.-]+\.(?:js|css))(?:\?[^"'`]*)?["'`]""")
ESM_IMPORT = re.compile(r'import\{[^}]*\}from"\./')
CSS_NAME = re.compile(r"-?[_a-zA-Z][\w-]*", re.ASCII)
JS_TOKEN = re.compile(r"[\w-]+", re.ASCII)


def _read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def is_es_module(path):
    """True for a Vite/Rolldown chunk, False for webpack (or other IIFE) output."""
    with open(path, "rb") as fh:
        head = fh.read(4096).decode("utf-8", "replace").lstrip()
        fh.seek(max(0, os.path.getsize(path) - 4096))
        tail = fh.read().decode("utf-8", "replace")
    return (head.startswith(("import", "export", "const __vite__mapDeps"))
            or bool(ESM_IMPORT.search(head)) or "export{" in tail)


def live_files(steamui, entry="library.js"):
    """The .js and css/*.css files (relative paths) of the build `entry` belongs to.

    steamui/ keeps the files of earlier builds. A Vite build is what `entry`
    imports, directly or not; a webpack build is every .js that is not an ES
    module, plus the css/ file of the same name.
    """
    if is_es_module(os.path.join(steamui, entry)):
        seen, todo = set(), [entry]
        while todo:
            rel = todo.pop()
            path = os.path.join(steamui, rel)
            if rel in seen or not os.path.isfile(path):
                continue
            seen.add(rel)
            if rel.endswith(".js"):
                todo += IMPORT_RX.findall(_read(path))
        return seen
    js = {f for f in os.listdir(steamui) if f.endswith(".js")
          and not is_es_module(os.path.join(steamui, f))}
    css = {f"css/{f[:-3]}.css" for f in js}
    return js | {c for c in css if os.path.isfile(os.path.join(steamui, c))}


def export_objects(js):
    """Object literals of `js` whose values are all strings: [{key: value}].

    Identifier values are resolved through ``name=`...` `` bindings of the same
    file. Objects with a value that does not resolve (a name bound to two
    different strings, or to anything but a string) are skipped: CSS-module
    exports always resolve, JSX props and the like usually do not.
    """
    bound, clash = {}, set()
    for m in BINDING_RX.finditer(js):
        name, value = m.group(1), m.group(2)[1:-1]
        if bound.setdefault(name, value) != value:
            clash.add(name)
    objects = []
    for obj in OBJECT_RX.finditer(js):
        props = {}
        for m in PROP_RX.finditer(obj.group(0)):
            key, value = m.group(1).strip('"'), m.group(2)
            if value[0] in "\"`":
                props[key] = value[1:-1]
            elif value in bound and value not in clash:
                props[key] = bound[value]
            else:
                break
        else:
            objects.append(props)
    return objects


def merge_modules(objects, is_hash, keep=None):
    """Group export objects into CSS modules: [{key: hash}].

    Values accepted by `is_hash` are the hashes (this drops exported @values such
    as `800ms`); objects where they are under half of the identifier-like values
    are data (localization tables...), not CSS modules. Of the hashes, those
    accepted by `keep` are kept. Objects sharing a hash are one module: webpack
    repeats a module's object per chunk, trimmed to the keys that chunk uses.
    """
    modules, owner = [], {}  # owner: hash -> index in modules
    for props in objects:
        names = {k: v for k, v in props.items() if v != k and CSS_NAME.fullmatch(v)}
        hashes = {k: v for k, v in names.items() if is_hash(v)}
        classes = {k: v for k, v in hashes.items() if keep is None or keep(v)}
        if not classes or 2 * len(hashes) < len(names):
            continue
        hits = sorted({owner[h] for h in classes.values() if h in owner})
        if not hits:
            modules.append({})
            hits = [len(modules) - 1]
        into = hits[0]
        for other in hits[1:]:
            modules[into].update(modules[other])
            modules[other] = None
        modules[into].update(classes)
        for h in modules[into].values():
            owner[h] = into
    return [m for m in modules if m]


# ---------------------------------------------------------------- stylesheets

COMMENT = re.compile(r"/\*.*?\*/", re.S)
CLASS_SELECTOR = re.compile(r"\.(-?[_a-zA-Z][\w-]*)")
KEYFRAMES = re.compile(r"@(?:-webkit-)?keyframes\s+(-?[_a-zA-Z][\w-]*)")
STRINGS = re.compile(r"url\([^)]*\)|\"[^\"]*\"|'[^']*'")
PROPERTY = re.compile(r"(?:^|;)\s*(-*[a-zA-Z][\w-]*)\s*:")
TOP_LEVEL_COMMA = re.compile(r",(?![^()]*\))")
# Families the minifiers convert into each other (top/left... <-> inset, place-*).
FAMILY_ALIAS = {"top": "inset", "right": "inset", "bottom": "inset", "left": "inset",
                "place": "align", "justify": "align"}

Item = namedtuple("Item", "sig hashes")  # sig: (at-rule, selector shape, families)


def families(body):
    """Property families of a declaration block: min-height -> min, -webkit-box-x -> box.

    Coarse on purpose: webpack's and Vite's minifiers order, merge and split
    declarations differently (transition-* -> transition, top/left -> inset).
    """
    out = set()
    for name in PROPERTY.findall(STRINGS.sub("", body)):
        if name.startswith("--"):
            out.add(name)
        else:
            family = re.sub(r"^-(?:webkit|moz|ms|o)-", "", name).split("-")[0]
            out.add(FAMILY_ALIAS.get(family, family))
    return frozenset(out)


def style_rules(css):
    """(at-rule, selector list, families) for every rule of a stylesheet, in order.

    The at-rule is the keyword of the innermost enclosing at-rule (`@media`...).
    A @keyframes block is one rule with selector `.NAME` and at-rule `@keyframes`,
    so its (hashed) name is handled like a class.
    """
    css = COMMENT.sub("", css)
    stack, frames, start = [], set(), 0
    for m in re.finditer(r"[{}]", css):
        text, start = css[start:m.start()], m.end()
        if m.group() == "{":
            stack.append(text.rsplit(";", 1)[-1].strip())
            if KEYFRAMES.match(stack[-1]):
                frames = set()
            continue
        if not stack:
            continue
        prelude = stack.pop()
        outer = next((p for p in reversed(stack) if p.startswith("@")), "")
        if KEYFRAMES.match(prelude):
            yield "@keyframes", "." + KEYFRAMES.match(prelude).group(1), frozenset(frames)
        elif KEYFRAMES.match(outer):
            frames |= families(text)
        elif not prelude.startswith("@"):
            yield (re.match(r"@[\w-]*", outer).group() if outer else ""), prelude, families(text)


def _shape(selector):
    selector = re.sub(r"\s*([>+~])\s*", r"\1", selector.strip())
    return re.sub(r"\s+", " ", selector).replace("::", ":").replace('"', "").replace("'", "")


def css_items(rules, is_hash):
    """One Item per complex selector; hashes are blanked to `.#` in its shape."""
    items = []
    for at_rule, prelude, fams in rules:
        for selector in TOP_LEVEL_COMMA.split(prelude):
            hashes = []

            def blank(m):
                if not is_hash(m.group(1)):
                    return m.group(0)
                hashes.append(m.group(1))
                return ".#"
            items.append(Item((at_rule, _shape(CLASS_SELECTOR.sub(blank, selector)), fams),
                              tuple(hashes)))
    return items


# ---------------------------------------------------------------- one build

class Build:
    """The live JS export objects and CSS rules of one steamui/ dir.

    names: class and @keyframes names of its CSS; in_js: the class names its JS
    mentions (a class no script mentions never reaches the DOM).
    """

    def __init__(self, steamui):
        live = live_files(steamui)
        self.objects, self.rules, scripts = [], {}, []
        for rel in sorted(live):
            path = os.path.join(steamui, rel)
            if rel.endswith(".js"):
                scripts.append(path)
            elif rel.endswith(".css"):
                self.rules[rel] = list(style_rules(_read(path)))
        self.names = {name for rules in self.rules.values() for _, prelude, _ in rules
                      for name in CLASS_SELECTOR.findall(prelude)}
        self.keyframes = {prelude[1:] for rules in self.rules.values()
                          for at_rule, prelude, _ in rules if at_rule == "@keyframes"}
        self.in_js = set()
        for path in scripts:
            js = _read(path)
            self.objects += export_objects(js)
            self.in_js.update(t for t in JS_TOKEN.findall(js) if t in self.names)

    def index(self, shared, keep=None):
        """Set self.modules ([{key: hash}]) and self.items ({css file: [Item]}).

        `shared`: class names both builds use (unhashed, such as gpfocus); every
        other class name of the build is a hash. `keep`: which hashes to keep in
        self.modules.
        """
        def is_hash(name):
            return name in self.names and name not in shared
        self.modules = merge_modules(self.objects, is_hash, keep)
        self.items = {rel: css_items(rules, lambda n: n not in shared)
                      for rel, rules in self.rules.items()}


# ---------------------------------------------------------------- matching

def _block(module_hashes, where, items):
    """The stable items of a module: those using its hashes, in the file using most."""
    files = Counter(f for h in module_hashes for f, _ in where.get(h, ()))
    if not files:
        return []
    best = files.most_common(1)[0][0]
    rows = sorted({i for h in module_hashes for f, i in where.get(h, ()) if f == best})
    return [items[best][i] for i in rows]


def _regions(block, index, limit=40, keep=6):
    """Up to `keep` beta stretches that may hold `block`: [(file, offset)], best first.

    Each item votes for the places its signature occurs (rarer signatures weigh
    more, very common ones not at all). Offsets closer than half the block add
    up as one region; copies of a stylesheet, a block or more apart, do not.
    """
    votes = Counter()
    for i, item in enumerate(block):
        hits = index.get(item.sig, ())
        if len(hits) <= limit:
            for f, j in hits:
                votes[f, j - i] += 1 / len(hits)

    def near(a, b):
        return a[0] == b[0] and abs(a[1] - b[1]) <= len(block) // 2
    regions = []
    for spot, _ in votes.most_common(4 * keep):
        if not any(near(spot, r) for _, r in regions):
            regions.append((sum(w for s, w in votes.items() if near(s, spot)), spot))
    return [spot for _, spot in sorted(regions, reverse=True)[:keep]]


def _align(block, items, spot):
    """[(stable item, beta item)] aligning `block` with the beta stretch at `spot`.

    Items pair when their signatures are equal, and in a run of rules whose
    declarations changed (same count, same selector shapes, in order). The
    window starts less than a block before `spot`, so that a whole earlier
    copy of the same rules cannot win the alignment.
    """
    f, offset = spot
    n = len(block)
    window = items[f][max(0, offset - n // 2):offset + n + n // 2 + 5]
    pairs = []
    matcher = SequenceMatcher(None, [x.sig for x in block], [x.sig for x in window],
                              autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        old, new = block[i1:i2], window[j1:j2]
        if tag == "equal" or (tag == "replace" and len(old) == len(new) and all(
                a.sig[:2] == b.sig[:2] for a, b in zip(old, new))):
            pairs += zip(old, new)
    return pairs


def css_votes(stable, beta):
    """({stable hash: Counter(beta hash)}, stable hashes whose module was located).

    Each stable module's rules are aligned with the candidate beta stretches;
    every stretch aligning nearly as well as the best one votes: copies of one
    stylesheet, or look-alike modules, split the votes and `css_decisions`
    sorts them out.
    """
    where = defaultdict(list)
    for f, items in stable.items.items():
        for i, item in enumerate(items):
            for h in item.hashes:
                where[h].append((f, i))
    index = defaultdict(list)
    for f, items in beta.items.items():
        for j, item in enumerate(items):
            index[item.sig].append((f, j))
    votes, located = defaultdict(Counter), set()
    for module in stable.modules:
        block = _block(set(module.values()), where, stable.items)
        aligned = [_align(block, beta.items, spot) for spot in _regions(block, index)]
        best = max(map(len, aligned), default=0)
        if best < min(3, len(block)):
            continue  # too little of the module found to trust its position
        located.update(module.values())
        for pairs in aligned:
            if 10 * len(pairs) >= 9 * best:
                for old, new in pairs:
                    for s, t in zip(old.hashes, new.hashes):
                        votes[s][t] += 1
    return votes, located


def css_decisions(votes, keys, live):
    """{stable hash: beta hash, or None when the votes do not settle it}.

    Candidates in `live` (classes the beta JS uses, keyframes) are preferred:
    of several copies of a stylesheet only one is used. Then s -> t when t has
    the most votes from s (no tie) and no stable class with a different key has
    as many votes for t. Classes with the same key may share a target: webpack
    gave every copy of a shared stylesheet its own hashes, Vite may give one.
    """
    def candidates(counter):
        alive = Counter({t: n for t, n in counter.items() if t in live})
        return alive or counter
    claims = defaultdict(list)  # beta hash -> [(votes, stable hash)]
    for s, counter in votes.items():
        for t, n in candidates(counter).items():
            claims[t].append((n, s))
    out = {}
    for s, counter in votes.items():
        (t, n), *rest = candidates(counter).most_common(2)
        rival = any(s2 != s and n2 >= n and not keys.get(s2, set()) & keys.get(s, set())
                    for n2, s2 in claims[t])
        out[s] = None if rival or (rest and rest[0][1] == n) else t
    return out


def pair_modules(stable_modules, beta_modules, css):
    """[(stable module, beta module)] paired by class keys, CSS breaking ties.

    Score = (shared keys over all keys, keys whose CSS mapping agrees). A pair
    needs half its keys shared and each side to be the other's unique best.
    """
    by_key = defaultdict(set)
    for j, mod in enumerate(beta_modules):
        for k in mod:
            by_key[k].add(j)
    scores = {}
    for i, smod in enumerate(stable_modules):
        for j in set().union(*(by_key[k] for k in smod)):
            bmod = beta_modules[j]
            shared = smod.keys() & bmod.keys()
            agree = sum(css.get(smod[k]) == bmod[k] for k in shared)
            scores[i, j] = (len(shared) / len(smod.keys() | bmod.keys()), agree)

    def unique_best(pairs):
        ranked = sorted(pairs, key=lambda p: scores[p], reverse=True)
        if len(ranked) > 1 and scores[ranked[0]] == scores[ranked[1]]:
            return None
        return ranked[0]
    for_stable, for_beta = defaultdict(list), defaultdict(list)
    for i, j in scores:
        for_stable[i].append((i, j))
        for_beta[j].append((i, j))
    pairs = []
    for cands in for_stable.values():
        best = unique_best(cands)
        if best and unique_best(for_beta[best[1]]) == best and scores[best][0] >= 0.5:
            pairs.append((stable_modules[best[0]], beta_modules[best[1]]))
    return pairs


Result = namedtuple("Result", "mapping report stats")

# Why a stable hash got no beta hash (report "why").
WHY = {
    "conflict": "keys and CSS point to different beta classes",
    "tie": "CSS votes tied between beta classes (see candidates)",
    "shared": "its beta class also matched a class with another key",
    "key gone": "the paired beta export object lacks this key, and no CSS rule matched",
    "no rule": "module found in the beta CSS, but none of this class's rules",
    "not found": "module not found in the beta CSS or JS",
    "no module": "not in any stable CSS-module export object",
}


def match(stable, beta, translations):
    """Map the current stable hashes of `translations` to beta hashes.

    Returns Result(mapping {stable: beta}, report {stable: {...}}, stats). A
    report entry is {"beta", "via"} when mapped, else {"beta": None, "why"}
    (a WHY key), with "candidates" [[beta hash, votes, used by JS]] for ties.
    """
    current = {vals[-1] for vals in translations.values() if vals}
    keys = defaultdict(set)  # stable value -> class keys (uids are `prefix_Key`)
    for uid, vals in translations.items():
        for v in vals:
            keys[v].add(uid.split("_", 1)[-1])
    for props in stable.objects:  # also knows hashes the translations do not
        for k, v in props.items():
            keys[v].add(k)
    shared = stable.names & beta.names  # unhashed (global) classes such as gpfocus
    stable.index(shared, keep=current.__contains__)
    beta.index(shared)
    live = beta.in_js | beta.keyframes

    votes, located = css_votes(stable, beta)
    css = css_decisions(votes, keys, live)
    pairs = pair_modules(stable.modules, beta.modules, css)
    by_keys, key_gone = {}, set()
    for smod, bmod in pairs:
        for k, h in smod.items():
            if k in bmod:
                by_keys[h] = bmod[k]
            else:
                key_gone.add(h)
    in_modules = {h for mod in stable.modules for h in mod.values()}
    in_css = {h for items in stable.items.values() for it in items for h in it.hashes}

    report = {}
    for h in sorted(current & (in_modules | in_css)):
        k, c = by_keys.get(h), css.get(h)
        if k and c and k != c:
            report[h] = {"beta": None, "why": "conflict", "keys": k, "css": c}
        elif k or c:
            report[h] = {"beta": k or c, "via": "keys+css" if k == c else "keys" if k else "css"}
        elif h in css:
            report[h] = {"beta": None, "why": "tie", "candidates": [
                [t, n, t in live] for t, n in votes[h].most_common(4)]}
        elif h in key_gone:
            report[h] = {"beta": None, "why": "key gone"}
        elif h in located:
            report[h] = {"beta": None, "why": "no rule"}
        elif h in in_modules:
            report[h] = {"beta": None, "why": "not found"}
        else:
            report[h] = {"beta": None, "why": "no module"}
    # one beta hash for classes with different keys: keep none of them
    claimants = defaultdict(list)
    for h, r in report.items():
        if r["beta"]:
            claimants[r["beta"]].append(h)
    for t, hs in claimants.items():
        if len(hs) > 1 and not set.intersection(*(keys[h] for h in hs)):
            for h in hs:
                report[h] = {"beta": None, "why": "shared", "candidates": [[t, 0, t in live]]}
    mapping = {h: r["beta"] for h, r in report.items() if r["beta"]}
    stats = {
        "stable modules": len(stable.modules),
        "beta modules (export objects)": len(beta.modules),
        "module pairs by keys": len(pairs),
        "stable hashes": len(report),
        "mapped": len(mapping),
        "mapped via": dict(Counter(r["via"] for r in report.values() if r["beta"])),
        "unmapped": dict(Counter(r["why"] for r in report.values() if not r["beta"])),
    }
    return Result(mapping, report, stats)


def extend(translations, mapping):
    """The translations with the mapped beta hash appended to each matched list."""
    return {uid: vals + [mapping[vals[-1]]] if vals and vals[-1] in mapping else vals
            for uid, vals in translations.items()}


# ---------------------------------------------------------------- translate

# CSS Loader's own patterns: `.name` tokens anywhere, and [class*|^|~="name"]
# values in double quotes only (single-quoted ones are left alone, which
# dev/build.py relies on for its previous-hash fallbacks).
LOADER_CLASS = re.compile(r"\.([_a-zA-Z]+[_a-zA-Z0-9-]*)")
LOADER_ATTR = re.compile(r'(\[class[*^|~]=")([_a-zA-Z0-9-]*)("\])')


def loader_map(translations):
    """What CSS Loader does with a translations file: every value -> its list's last."""
    out = {}
    for vals in translations.values():
        for v in vals[:-1]:
            out[v] = vals[-1]
    return out


def translate_css(css, mapping):
    """Rewrite `.name` tokens and [class...="name"] values as CSS Loader would."""
    css = LOADER_CLASS.sub(lambda m: "." + mapping.get(m.group(1), m.group(1)), css)
    return LOADER_ATTR.sub(
        lambda m: m.group(1) + mapping.get(m.group(2), m.group(2)) + m.group(3), css)


def translate_dir(src, out, translations):
    """Write a translated copy of every .css file under `src` to `out`."""
    mapping = loader_map(translations)
    n = 0
    for root, _, files in os.walk(src):
        for name in sorted(files):
            if name.endswith(".css"):
                rel = os.path.relpath(os.path.join(root, name), src)
                os.makedirs(os.path.dirname(os.path.join(out, rel)), exist_ok=True)
                with open(os.path.join(out, rel), "w", encoding="utf-8") as fh:
                    fh.write(translate_css(_read(os.path.join(root, name)), mapping))
                n += 1
    return n


# ---------------------------------------------------------------- CLI

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    command = argv.pop(0) if argv and argv[0] in ("map", "translate") else "map"
    ap = argparse.ArgumentParser(prog=f"beta_map {command}")
    ap.add_argument("--translations", required=True, help="DeckThemes-format JSON")
    ap.add_argument("--out", required=True)
    if command == "translate":
        ap.add_argument("--src", required=True, help="built css/ dir")
        args = ap.parse_args(argv)
        with open(args.translations, encoding="utf-8") as fh:
            n = translate_dir(args.src, args.out, json.load(fh))
        print(f"translated {n} css files -> {args.out}")
        return 0
    ap.add_argument("--stable", required=True, help="steamui/ of the build the translations know")
    ap.add_argument("--beta", required=True, help="steamui/ of the new build")
    ap.add_argument("--report", help="write per-hash results (JSON) here")
    args = ap.parse_args(argv)
    with open(args.translations, encoding="utf-8") as fh:
        translations = json.load(fh)
    result = match(Build(args.stable), Build(args.beta), translations)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(extend(translations, result.mapping), fh, indent=1)
    if args.report:
        with open(args.report, "w", encoding="utf-8") as fh:
            json.dump(result.report, fh, indent=1, sort_keys=True)
    for name, value in result.stats.items():
        if name != "unmapped":
            print(f"{name}: {value}")
    print("unmapped:")
    for why, n in sorted(result.stats["unmapped"].items(), key=lambda x: -x[1]):
        print(f"  {n:6}  {why}: {WHY[why]}")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
