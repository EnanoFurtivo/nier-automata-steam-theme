"""Translate CSS Loader friendly class names to the hashes Steam really uses."""
import functools
import re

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
            return m.group(0)
        return ":is(" + ",".join("." + h for h in hashes_for(m.group(1))) + ")"
    return CLASS_TOKEN.sub(rep, friendly_css)
