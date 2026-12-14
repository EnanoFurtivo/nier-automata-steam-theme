"""Helpers to drive Steam (Big Picture, menus, CSS Loader) through the CEF debugger."""
import contextlib
import json
import subprocess
import time
from pathlib import Path

from .cdp import CDPError, Page

# Big Picture's window title is translated ("Modo Big Picture de Steam", "Steam Big Picture
# Mode"...): matched as a pattern (page() anchors it), whatever Steam's language
BP = ".*Big Picture.*"
SHARED = "SharedJSContext"
QAM = "QuickAccess_uid2"
MAINMENU = "MainMenu_uid2"
THEME_NAME = "NieR-Automata"
REPO = Path(__file__).resolve().parents[3]
THEME_DIR = REPO / "bigpicture"  # the Big Picture theme folder (theme.json, config_USER.json)

_pages = {}


def page(title):
    """Cached Page for an exact target title."""
    if title not in _pages:
        _pages[title] = Page("^" + title + "$")
    return _pages[title]


def _shared(js, await_promise=False):
    return page(SHARED).eval(js, await_promise=await_promise)


def navigate(path):
    _shared(f"DFL.Navigation.Navigate({json.dumps(path)})")


def open_main_menu():
    _shared("DFL.Navigation.OpenMainMenu()")


def open_qam():
    _shared("DFL.Navigation.OpenQuickAccessMenu()")


def close_side_menus():
    _shared("DFL.Navigation.CloseSideMenus()")


def css_loader(method, **args):
    """Call a CSS Loader backend method and return its `result`."""
    js = ("DeckyBackend.call('loader/call_legacy_plugin_method', 'CSS Loader', "
          f"{json.dumps(method)}, {json.dumps(args)})")
    reply = _shared(js, await_promise=True)
    if not reply.get("success", True):
        raise CDPError(f"CSS Loader {method} falló: {reply}")
    return reply.get("result")


def reload_theme():
    css_loader("reset")
    time.sleep(1.5)


def theme_active():
    for t in css_loader("get_themes"):
        if t.get("name") == THEME_NAME:
            return bool(t.get("enabled", t.get("active", False)))
    return False


def _config():
    path = THEME_DIR / "config_USER.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def get_patch(name):
    """Current value of a theme option (falls back to its default in theme.json)."""
    cfg = _config()
    if name in cfg:
        return cfg[name]
    theme = json.loads((THEME_DIR / "theme.json").read_text(encoding="utf-8"))
    return theme["patches"][name]["default"]


def _set_patch(name, value):
    css_loader("set_patch_of_theme", themeName=THEME_NAME, patchName=name, value=value)
    time.sleep(0.8)


@contextlib.contextmanager
def patch(name, value):
    """Set a theme option for the block and restore the previous value on exit."""
    previous = get_patch(name)
    _set_patch(name, value)
    try:
        yield
    finally:
        _set_patch(name, previous)


def wait_for(pg, js, timeout=5):
    """Poll `js` in `pg` until it is truthy; return it or raise TimeoutError."""
    end = time.time() + timeout
    while True:
        value = pg.eval(js)
        if value:
            return value
        if time.time() >= end:
            raise TimeoutError(f"no se cumplió en {timeout}s: {js[:80]}")
        time.sleep(0.15)


def gamescope_shot(path):
    """4K composited screenshot of everything on screen."""
    subprocess.run(["gamescopectl", "screenshot", str(Path(path).resolve())], check=True)
    wait_for_file(path)


def wait_for_file(path, timeout=5):
    p = Path(path)
    end = time.time() + timeout
    while not (p.is_file() and p.stat().st_size > 0):
        if time.time() >= end:
            raise TimeoutError(f"{path} no apareció")
        time.sleep(0.2)
    time.sleep(0.3)


def focused(pg):
    """Class, text and rect of the element holding `.gpfocus` (None if no focus)."""
    return pg.eval("""(() => {
      const el = document.querySelector('.gpfocus');
      if (!el) return null;
      const r = el.getBoundingClientRect();
      return {class: typeof el.className === 'string' ? el.className : '',
              text: (el.innerText || '').trim().slice(0, 120),
              rect: {x: r.x, y: r.y, width: r.width, height: r.height}};
    })()""")


_PAD_COUNT_JS = ("ControllerStore.GetControllers().filter(c => [0x028e, 0x09cc]"
                 ".includes(c.unProductID) && [0x045e, 0x054c].includes(c.unVendorID)).length")


@contextlib.contextmanager
def virtual_gamepad(timeout=8, first_input="dpad:up", profile="xbox360"):
    """Virtual Xbox 360 pad for the block (see gamepad.py), destroyed on exit.

    Waits until Steam lists it; `first_input` ('dpad:up', 'button:lb'..., or None) is sent
    once so Steam switches its help strip to controller glyphs. On exit waits until Steam
    drops the pad (back to its default glyphs)."""
    from .gamepad import Gamepad
    shared = page(SHARED)
    before = shared.eval(_PAD_COUNT_JS) or 0
    pad = Gamepad(settle=0.3, profile=profile).open()
    try:
        wait_for(shared, f"({_PAD_COUNT_JS}) > {before}", timeout=timeout)
        if first_input:
            kind, _, arg = first_input.partition(":")
            (pad.dpad if kind == "dpad" else pad.press)(arg)
        yield pad
    finally:
        pad.close()
        with contextlib.suppress(TimeoutError, CDPError):
            wait_for(shared, f"({_PAD_COUNT_JS}) <= {before}", timeout=timeout)
