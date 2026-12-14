"""Drive the desktop Steam client through its CEF debugger (127.0.0.1:8080 by default; override
with NIER_CDP=host:port): find its windows, navigate the main window, move a
synthetic mouse, press keys, and read or set the theme's options through CSS Loader's API.

Windows are found by what they are, never by their (translated) title alone:
- the main window is the popup Steam names `SP Desktop_*`;
- the friends list is `friendslist_*`; chats are found by their chat DOM;
- the title-bar menus and the Supernav are popups with fixed English titles
  (`Steam Root Menu`, `Store Supernav`...), whatever Steam's language;
- Settings and Properties are found by their paged-settings DOM;
- the store web view is the target whose URL is on store.steampowered.com.

Nothing here types into a chat, sends anything or edits a file: options change only through
CSS Loader's API, and `patch()` restores the previous value."""
import contextlib
import json
import re
import time

import shared.tests.helpers  # noqa: F401  (puts shared/dev/ on sys.path)
from shared.dev.tools import cdp

import build as shared_build  # noqa: E402  (shared/dev/build.py: translation lists)

THEME_NAME = "NieR-Automata Desktop"
SHARED = "SharedJSContext"
STORE_URL = "https://store.steampowered.com/"
# true once CSS Loader has injected the theme in a window (it does so a few seconds after the
# window opens)
THEMED_JS = "!!getComputedStyle(document.documentElement).getPropertyValue('--nier-ink').trim()"

# title-bar menus and Supernav popups: fixed English titles in every language
MENU_TITLES = ("Steam Root Menu", "View Root Menu", "Friends Root Menu", "Games Root Menu",
               "Help Root Menu", "Notifications Menu", "Account Menu")
SUPERNAV_TITLES = ("Store Supernav", "Library Supernav", "Community Supernav", "Profile Supernav")

# name -> (key, code, windowsVirtualKeyCode)
KEYS = dict(cdp.KEYS, **{
    "home": ("Home", "Home", 36), "end": ("End", "End", 35),
    "pagedown": ("PageDown", "PageDown", 34), "pageup": ("PageUp", "PageUp", 33),
    "space": (" ", "Space", 32),
})


# ------------------------------------------------------------------ targets
def targets():
    return [t for t in cdp.targets() if t.get("type") == "page"]


def reachable():
    try:
        cdp.targets()
        return True
    except OSError:
        return False


class Target(cdp.Page):
    """A debugger target chosen by a predicate on its /json entry (dict with title, url...)."""

    def __init__(self, match, label):
        super().__init__(label)
        self.match = match
        self.label = label

    def _connect(self):
        for t in targets():
            if self.match(t):
                return cdp._WebSocket(cdp.ws_url(t["webSocketDebuggerUrl"], self.host, self.port))
        raise cdp.CDPError(f"no hay una ventana de Steam: {self.label}")

    def exists(self):
        return any(self.match(t) for t in targets())

    def __repr__(self):
        return f"<Target {self.label}>"


_cache = {}


def by_title(title):
    """Target with exactly this title (cached)."""
    key = ("title", title)
    if key not in _cache:
        _cache[key] = Target(lambda t, title=title: t.get("title") == title, repr(title))
    return _cache[key]


def by_url(prefix):
    key = ("url", prefix)
    if key not in _cache:
        _cache[key] = Target(lambda t, p=prefix: t.get("url", "").startswith(p), prefix)
    return _cache[key]


def shared():
    return by_title(SHARED)


def popups():
    """[{name, title}] of every popup window Steam tracks (main window, menus, dialogs...)."""
    return shared().eval("[...g_PopupManager.GetPopups()].map(p => ({name: p.m_strName, title: p.m_strTitle}))") or []


def popup_target(name_rx):
    """Target of the first popup whose internal name matches `name_rx` (JS regex source)."""
    title = shared().eval(f"""(() => {{ const rx = new RegExp({json.dumps(name_rx)});
      const p = [...g_PopupManager.GetPopups()].find(p => rx.test(p.m_strName));
      return p ? p.m_strTitle : null; }})()""")
    if title is None:
        raise cdp.CDPError(f"Steam no tiene una ventana {name_rx}")
    return by_title(title)


def main():
    """The main window (library, game pages, store browser)."""
    return popup_target("^SP Desktop")


def friends():
    """The friends list window (open it with `open_friends()`)."""
    return popup_target("^friendslist")


def has_main():
    """Is there a desktop main window (not in gaming mode, where only Big Picture runs)?"""
    try:
        return bool(shared().eval("[...g_PopupManager.GetPopups()].some(p => /^SP Desktop/.test(p.m_strName))"))
    except cdp.CDPError:
        return False


def open_friends(timeout=5):
    """Show the friends list window (steam://open/friends) and return it."""
    steam_url("steam://open/friends")
    end = time.time() + timeout
    while True:
        try:
            pg = friends()
            if pg.exists():
                return pg
        except cdp.CDPError:
            pass
        if time.time() >= end:
            raise TimeoutError("no se abrió la lista de amigos")
        time.sleep(0.2)


def chat_page():
    """Target of an open chat popup (Steam names it `chat_ChatWindow_<n>_uid0`; its window title
    is the friend's name), found by its DOM; None when no chat window is open."""
    return find_by_probe("document.documentElement.classList.contains('ChatPopup') && "
                         "!!document.querySelector('.chatWindow')")


def store():
    """The store web view shown inside the main window."""
    return by_url(STORE_URL)


def find_by_probe(js, exclude=()):
    """First page target (other than SharedJSContext and `exclude` titles) where `js` is truthy."""
    for t in targets():
        if t.get("title") in (SHARED, *exclude) or not t.get("webSocketDebuggerUrl"):
            continue
        pg = Target(lambda x, tid=t["id"]: x.get("id") == tid, t.get("title", "?"))
        try:
            if pg.eval(js):
                return pg
        except cdp.CDPError:
            pass
        finally:
            pg.close()
    return None


def target_ids():
    return {t["id"] for t in targets()}


def new_target(before, timeout=4):
    """A page target that appeared since `before` (a set of target ids)."""
    end = time.time() + timeout
    while time.time() < end:
        for t in targets():
            if t["id"] not in before:
                return Target(lambda x, tid=t["id"]: x.get("id") == tid, t.get("title", "?"))
        time.sleep(0.15)
    return None


# ------------------------------------------------------------------ waiting
def wait_for(pg, js, timeout=5):
    """Poll `js` in `pg` until it is truthy; return it or raise TimeoutError."""
    end = time.time() + timeout
    while True:
        try:
            value = pg.eval(js)
        except cdp.CDPError:
            value = None
        if value:
            return value
        if time.time() >= end:
            raise TimeoutError(f"no se cumplió en {timeout}s: {js[:80]}")
        time.sleep(0.15)


def visible(pg):
    """Is the window shown (popups such as the menus stay alive while hidden)?"""
    return pg.eval("document.visibilityState === 'visible' && innerWidth > 0 && innerHeight > 0")


# ------------------------------------------------------------------ main window navigation
_WIN = "SteamUIStore.WindowStore.SteamUIWindows.find(w => w.m_history) || SteamUIStore.WindowStore.SteamUIWindows[0]"


def route():
    """Path the main window shows (`/library/home`, `/library/app/570`, `/browser/`...)."""
    return shared().eval(f"({_WIN}).m_history.location.pathname")


def navigate(path, wait=1.5):
    """Main window to a route (`/library/home`, `/library/app/<appid>`...)."""
    shared().eval(f"({_WIN}).m_history.push({json.dumps(path)})")
    time.sleep(wait)


def open_game(appid, wait=2.5):
    navigate(f"/library/app/{appid}", wait)


def open_store(url=STORE_URL, wait=4):
    """The store web view in the main window."""
    shared().eval(f"MainWindowBrowserManager.ShowURL({json.dumps(url)})")
    time.sleep(wait)


def steam_url(url):
    shared().eval(f"SteamClient.URL.ExecuteSteamURL({json.dumps(url)})")


def installed_apps():
    return shared().eval("collectionStore.localGamesCollection.allApps.map(a => a.appid)") or []


def first_owned_app(prefer_installed=True):
    js = ("(collectionStore.localGamesCollection.allApps[0] || collectionStore.allAppsCollection.allApps[0])?.appid ?? null"
          if prefer_installed else "collectionStore.allAppsCollection.allApps[0]?.appid ?? null")
    return shared().eval(js)


# ------------------------------------------------------------------ input
def press(pg, name, modifiers=0):
    """A key in `pg` (names in KEYS; modifiers: 8 shift, 2 ctrl, 1 alt)."""
    key, code, vk = KEYS[name]
    base = dict(key=key, code=code, windowsVirtualKeyCode=vk, nativeVirtualKeyCode=vk, modifiers=modifiers)
    pg.call("Input.dispatchKeyEvent", type="rawKeyDown", **base)
    if name == "space":
        pg.call("Input.dispatchKeyEvent", type="char", text=" ", **base)
    pg.call("Input.dispatchKeyEvent", type="keyUp", **base)


def mouse_move(pg, x, y):
    pg.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="none")


def click(pg, x, y, button="left"):
    mouse_move(pg, x, y)
    for kind in ("mousePressed", "mouseReleased"):
        pg.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button=button, clickCount=1)


def double_click(pg, x, y):
    mouse_move(pg, x, y)
    for count in (1, 2):
        for kind in ("mousePressed", "mouseReleased"):
            pg.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=count)


def park_mouse(pg):
    """Pointer off every element of the window, so nothing keeps :hover."""
    pg.call("Input.dispatchMouseEvent", type="mouseMoved", x=-50, y=-50, button="none")


@contextlib.contextmanager
def focused_window(pg):
    """The window believes it has the OS focus for the block. Chromium matches :focus and
    :focus-visible only in a focused window, and under the debugger Steam's windows rarely are
    the focused one. The focus is dropped and the emulation turned off afterwards."""
    pg.call("Emulation.setFocusEmulationEnabled", enabled=True)
    try:
        yield
    finally:
        for step in (lambda: pg.eval("document.activeElement?.blur?.(); 1"),
                     lambda: pg.call("Emulation.setFocusEmulationEnabled", enabled=False)):
            try:
                step()
            except (cdp.CDPError, OSError):
                pass


RECT_JS = """((sel, i) => {
  const els = [...document.querySelectorAll(sel)].filter(e => { const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth &&
           e.checkVisibility({opacityProperty: true, visibilityProperty: true}); });
  const e = els[i]; if (!e) return null;
  const r = e.getBoundingClientRect();
  return {x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height, n: els.length,
          text: (e.innerText || '').trim().slice(0, 40)};
})(%s, %d)"""


def rect(pg, friendly, index=0):
    """Centre and size of the `index`-th visible element matching a friendly selector (or None)."""
    return pg.eval(RECT_JS % (json.dumps(selector(friendly)), index))


HELD_JS = RECT_JS.replace("const e = els[i]; if (!e) return null;",
                          "const e = els[i]; return !!e && e.matches(':hover');")
assert HELD_JS != RECT_JS


def hover(pg, friendly, index=0, settle=0.05):
    """Mouse over the `index`-th visible match; returns its rect (None if there is none). A
    window covered by another one may miss a synthetic move: the pointer is moved again (one
    pixel aside) while the element does not hold :hover."""
    r = rect(pg, friendly, index)
    if r:
        mouse_move(pg, r["x"], r["y"])
        time.sleep(settle)
        sel = json.dumps(selector(friendly))
        for dx in (1, -1):
            if pg.eval(HELD_JS % (sel, index)):
                break
            mouse_move(pg, r["x"] + dx, r["y"])
            time.sleep(max(settle, 0.25))
    return r


SETTLE_JS = """Promise.race([
  Promise.all(document.getAnimations().filter(a => a instanceof CSSTransition)
                                      .map(a => a.finished.catch(() => 0))),
  new Promise(r => setTimeout(r, %d))]).then(() => 1)"""


def settle(pg, timeout=1.0):
    """Wait (at most `timeout` s) for the CSS transitions running in the window to end: a
    colour read while the theme fades a hover in is halfway between two states."""
    pg.eval(SETTLE_JS % int(timeout * 1000), await_promise=True)


def click_el(pg, friendly, index=0, button="left"):
    r = rect(pg, friendly, index)
    if r:
        click(pg, r["x"], r["y"], button)
    return r


# ------------------------------------------------------------------ class names
_lists = None


def _load():
    global _lists
    if _lists is None:
        _lists = shared_build.load_lists(str(shared_build.DEFAULT_TRANSLATIONS))
    return _lists


def selector(friendly_css, raw=False):
    """`.module_Class` -> `:is(.latest,.previous)` with Steam's hashes, usable with
    querySelector; plain classes (`.friend`, `.DialogButton`, the store's `.tab_item`) stay as
    they are. `raw=True` returns the selector untouched (web pages such as the store)."""
    if raw:
        return friendly_css
    _load()

    def rep(m):
        vals = _lists.get(m.group(1))
        if not vals:
            # a typo in a module's class (`gamelistentry_Selectd`) fails loudly; Steam's global
            # classes (`DialogInput_Wrapper`, `Shared_Radio_Group`) stay as they are
            if m.group(1).split("_")[0] in _modules():
                raise KeyError(f"nombre de clase de Steam desconocido: {m.group(1)}")
            return m.group(0)
        out = [vals[-1]]
        prev = shared_build.previous_hash(vals)
        if prev:
            out.append(prev)
        return ":is(" + ",".join("." + h for h in out) + ")"
    return shared_build.CLASS_TOKEN.sub(rep, friendly_css)


_module_names = None


def _modules():
    """Module prefixes of the hashed classes (`gamelistentry` of `gamelistentry_Selected`)."""
    global _module_names
    if _module_names is None:
        _module_names = {k.split("_")[0] for k in _load() if shared_build.FRIENDLY_RX.match(k)}
    return _module_names


def readable(token):
    """Readable name of a hashed Steam class (`_3x...` -> `gamelistentry_Selected`); other
    tokens come back as they are. In each translation list the readable name is the one that
    also appears with a trailing `_` (`module_Class` next to `module_Class_`)."""
    vals = _load().get(token) or ()
    for v in vals:
        if v + "_" in vals:
            return v
    return next((v for v in vals if shared_build.FRIENDLY_RX.match(v)), token)


# ------------------------------------------------------------------ CSS Loader
def css_loader(method, **args):
    """Call a CSS Loader backend method (in SharedJSContext) and return its `result`."""
    js = ("DeckyBackend.call('loader/call_legacy_plugin_method', 'CSS Loader', "
          f"{json.dumps(method)}, {json.dumps(args)})")
    reply = shared().eval(js, await_promise=True)
    if not reply.get("success", True):
        raise cdp.CDPError(f"CSS Loader {method} falló: {reply}")
    return reply.get("result")


def theme_info():
    for t in css_loader("get_themes") or []:
        if t.get("name") == THEME_NAME:
            return t
    return None


def theme_active():
    t = theme_info()
    return bool(t and t.get("enabled", t.get("active", False)))


def get_patch(name):
    """Current value of a theme option, as CSS Loader reports it."""
    for p in (theme_info() or {}).get("patches", []):
        if p.get("name") == name:
            return p.get("value", p.get("default"))
    raise KeyError(name)


def set_patch(name, value):
    css_loader("set_patch_of_theme", themeName=THEME_NAME, patchName=name, value=value)
    time.sleep(1.0)


@contextlib.contextmanager
def patch(name, value):
    """Set a theme option for the block and restore the previous value on exit."""
    previous = get_patch(name)
    if previous == value:
        yield
        return
    set_patch(name, value)
    try:
        yield
    finally:
        set_patch(name, previous)
