"""Translate CSS Loader friendly class names to the hashes Steam really uses."""
import functools
import re
import sys
from pathlib import Path

_DEV = str(Path(__file__).resolve().parents[1])
if _DEV not in sys.path:
    sys.path.insert(0, _DEV)

from build import CLASS_TOKEN, DEFAULT_TRANSLATIONS, load_lists, previous_hash


@functools.lru_cache(maxsize=None)
def _lists(path=DEFAULT_TRANSLATIONS):
    return load_lists(path)


def hashes_for(friendly):
    """[latest hash, previous hash] for a friendly name (previous only if usable)."""
    vals = _lists().get(friendly)
    if not vals:
        raise KeyError(friendly)
    out = [vals[-1]]
    prev = previous_hash(vals)
    if prev:
        out.append(prev)
    return out


def selector(friendly_css):
    """`.module_Class` -> `:is(.latest,.previous)`, usable with querySelector."""
    def rep(m):
        vals = _lists().get(m.group(1))
        if not vals:
            if re.match(r"^_?[A-Za-z0-9]+_[A-Z]", m.group(1)):
                raise KeyError(f"nombre de clase de Steam desconocido: {m.group(1)}")
            return m.group(0)  # plain class such as .gpfocus
        return ":is(" + ",".join("." + h for h in hashes_for(m.group(1))) + ")"
    return CLASS_TOKEN.sub(rep, friendly_css)
