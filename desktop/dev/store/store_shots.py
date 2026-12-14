#!/usr/bin/env python3
"""Look at the store pages with the theme on, outside Steam, without hammering Steam.

The store (store.steampowered.com) is a normal web site, so it can be themed and checked in a
throwaway Chromium-family browser (Brave or Chromium, headless) instead of the Steam client,
whose store web view only exists while the main window shows the store.

Steam rate-limits by public IP, and every Steam client, browser and Deck behind that IP shares
the limit. So the store is fetched ONCE per page and then worked on offline:

  fetch    the only command that talks to Steam. One page navigation at a time (a lock file),
           at least 15 s apart and at most 40 an hour (a log shared by every lane of the
           project), with the Steam client's user agent. It loads the page without the theme,
           scrolls it once so lazy parts load, and saves it as MHTML (page, images, styles).
           An "Oops" / HTTP 429 page stops it and blocks every fetch for an hour.
  shot     screenshots of saved pages, opened from disk with the network switched off, the
           theme's CSS injected: one screenful, a stitched scroll, or an element hovered or
           keyboard-focused. Captured at scale 1, shrunk afterwards.
  lint     off-palette paint on a saved page: Steam blue, white, saturated colours, text paler
           than ink-soft, UI images not printed in the palette, and background images the
           theme took away (`lost-image`).
  classes  store class names CSS Loader would rewrite (names that also exist in
           css_translations.json, e.g. `subtitle`): write those as [class~="name"].

The theme's CSS is what theme.json gives the `storepages` tab, in CSS Loader's order (the
inject list, then each patch's default value). --css takes `theme` (default), `none` (Steam's
own look) or a folder laid out like the theme folder (an older build: before/after pairs).

Throwaway browser profiles, never a personal one, each with its own debugger port (never 8080,
which is Steam's); shot and lint run in a third, `offline` (port 9335, `serve` keeps it up),
so they never share a browser with a fetch:
  anon     (default, port 9333) logged out: everything that needs no account;
  session  (port 9334) logged in by the user by hand (`login` opens its window on the login
           page), and kept that way: never log it out or delete it. Only for pages that need an
           account (wishlist, cart, owned / in-library
           states, recommendations). Browse it read-only. Its screenshots blur the account's
           name and avatar, but check and crop them before showing them, and never commit them.
Everything lives in ~/.cache/nier-store-dev/ (mode 700), outside the repo, shared by the
desktop and Big Picture store lanes: profile-<name>/, the fetch log and lock, and the saved
pages, snapshots/web/<page>-<lang>-<YYYYMMDD>.mhtml with a .txt beside each (URL, profile,
viewport, user agent, lane, time); logged-in ones under snapshots/web/session/, as they hold
account data. The web site is the same for both themes, so one copy serves both lanes
(`--theme bigpicture` themes it with the Big Picture CSS; `fetch --ua` if a lane needs the
page as another client asks for it).

Usage (repo root):
  python3 desktop/dev/store/store_shots.py pages
  python3 desktop/dev/store/store_shots.py fetch home app:524220 search
  python3 desktop/dev/store/store_shots.py list
  python3 desktop/dev/store/store_shots.py shot home app:524220 -o OUT [--full] [--css none]
  python3 desktop/dev/store/store_shots.py shot search --hover '.search_result_row' -o OUT
  python3 desktop/dev/store/store_shots.py lint app:524220 [--json report.json]
  python3 desktop/dev/store/store_shots.py classes
  python3 desktop/dev/store/store_shots.py --profile session login
A page is a URL, a name from PAGES (`app:<id>` and the like take an id) or, for shot and lint,
the name of a saved snapshot (see `list`).
"""
import argparse
import base64
import contextlib
import fcntl
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))


def find_repo():
    """The repo this copy lives in (desktop/dev/store/), else NIER_REPO, else the current
    folder: a copy outside the repo works when run from the repo root."""
    for cand in (os.path.abspath(os.path.join(HERE, "..", "..", "..")),
                 os.environ.get("NIER_REPO", ""), os.getcwd()):
        if cand and os.path.exists(os.path.join(cand, "shared", "dev", "tools", "cdp.py")):
            return cand
    raise SystemExit("run it from the repo root (or set NIER_REPO)")


REPO = find_repo()
sys.path.insert(0, REPO)
from shared.dev.tools import cdp  # noqa: E402

THEMES = {"desktop": os.path.join(REPO, "desktop"), "bigpicture": os.path.join(REPO, "bigpicture")}
THEME = THEMES["desktop"]

STORE = "https://store.steampowered.com/"
TAB = "storepages"
CLIENT_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
             "Chrome/126.0.6478.183 Safari/537.36 Valve Steam Client")
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"),
                     "nier-store-dev")
PORTS = {"anon": 9333, "session": 9334, "offline": 9335}

# fetch budget against Steam's hosts, shared with every lane that uses this log
GAP = 15            # seconds between two navigations
PER_HOUR = 40       # navigations in any hour
BACKOFF = 3600      # seconds without fetching after an "Oops" / 429 page

# Named pages: the store's page types.
PAGES = {
    "home": "",
    "app": "app/{id}/",
    "agecheck": "agecheck/app/{id}/",
    "sub": "sub/{id}/",
    "bundle": "bundle/{id}/",
    "search": "search/?term=nier",
    "search-specials": "search/?specials=1",
    "search-filters": "search/?tags=122&category1=998&os=win&maxprice=10",
    "specials": "specials/",
    "category": "category/action/",
    "genre-free": "genre/Free%20to%20Play/",
    "tag": "tags/en/RPG/",
    "new": "explore/new/",
    "charts": "charts/topselling/global",
    "vr": "vr/",
    "steamdeck": "steamdeck/",
    "greatondeck": "greatondeck/",
    "points": "points/shop/",
    "news": "news/",
    "curators": "curators/",
    "labs": "labs/",
    "about": "about/",
    "cart": "cart/",
    "wishlist": "wishlist/",
    "login": "login/",
    "recommended": "recommended/",
    "explore": "explore/",
    "giftcards": "digitalgiftcards/",
}

# a visitor who already passed the age gate, in Spanish (Latin America)
def cookies(lang, age=True):
    out = [("Steam_Language", lang)]
    if age:
        out += [("birthtime", "631152001"), ("lastagecheckage", "1-0-1990"),
                ("wants_mature_content", "1"), ("mature_content", "1")]
    return out


# account bits blurred on screenshots of the session profile: avatars, persona names, friends,
# the account menu and the wishlist's title (it carries the owner's name). Done in script, by
# content as well as by class, because most of these are hashed React classes.
MASK_JS = r"""
(() => {
  const blur = e => e.style.setProperty('filter', 'blur(10px)', 'important');
  document.querySelectorAll('img, [style*="background-image"]').forEach(e => {
    const u = e.currentSrc || e.src || e.getAttribute('style') || '';
    if (/avatar/i.test(u)) blur(e);
  });
  document.querySelectorAll('[class*="avatar" i], [class*="persona" i], [class*="friend" i],' +
    ' [class*="AccountName" i], [class*="username" i], #account_pulldown, #global_actions,' +
    ' #header_wallet_balance, [class*="Wallet" i]').forEach(blur);
  document.querySelectorAll('h1, h2, title').forEach(h => {
    if (/deseados|wishlist/i.test(h.textContent)) blur(h);
  });
  return true;
})()
"""


def private_dir(*parts):
    path = os.path.join(CACHE, *parts)
    os.makedirs(path, mode=0o700, exist_ok=True)
    for p in [CACHE] + [os.path.join(CACHE, *parts[:i + 1]) for i in range(len(parts))]:
        os.chmod(p, 0o700)
    return path


def page_url(spec):
    if re.match(r"https?://", spec):
        return spec
    name, _, arg = spec.partition(":")
    if name not in PAGES:
        raise SystemExit(f"unknown page {spec!r}: see `pages`")
    path = PAGES[name]
    if "{id}" in path:
        if not arg:
            raise SystemExit(f"{name} needs an id: {name}:<id>")
        path = path.format(id=arg)
    return STORE + path


def slug(spec):
    if re.match(r"https?://", spec):
        spec = spec.replace(STORE, "")
    return re.sub(r"[^A-Za-z0-9]+", "-", spec).strip("-") or "home"


def snapshot_dir(profile):
    """Saved pages of the web site, shared by every lane: snapshots/web/ (logged out) and
    snapshots/web/session/ (logged in: account data, never copied anywhere else)."""
    return private_dir("snapshots", "web", *(["session"] if profile == "session" else []))


def new_snapshot_path(profile, spec, lang):
    return os.path.join(snapshot_dir(profile),
                        f"{slug(spec)}-{lang}-{time.strftime('%Y%m%d')}.mhtml")


def find_snapshot(profile, spec, lang=None):
    """The newest saved copy of a page: `spec` is a page (home, app:524220, a URL) or a
    snapshot's file name without .mhtml."""
    root = snapshot_dir(profile)
    exact = os.path.join(root, spec + ".mhtml")
    if os.path.exists(exact):
        return exact
    rx = re.compile(re.escape(slug(spec)) + r"-(?P<lang>[a-z]+)-\d{8}\.mhtml$")
    found = sorted((f for f in os.listdir(root) if (m := rx.match(f))
                    and (lang is None or m.group("lang") == lang)),
                   key=lambda f: os.path.getmtime(os.path.join(root, f)))
    return os.path.join(root, found[-1]) if found else None


# --- CSS: what theme.json injects into the storepages tab --------------------------------
def theme_css(root=THEME):
    """[(relative path, text)] in CSS Loader's order: the inject map, then the patches'
    default values. `root` is the theme folder (or a copy laid out like it)."""
    manifest = os.path.join(root, "theme.json")
    with open(manifest, encoding="utf-8") as fh:
        theme = json.load(fh)
    groups = {g for g, tabs in theme.get("tabs", {}).items() if TAB in tabs}
    groups.add(TAB)
    files = [f for f, g in theme.get("inject", {}).items() if groups & set(g)]
    for patch in theme.get("patches", {}).values():
        for f, g in patch.get("values", {}).get(patch.get("default"), {}).items():
            if groups & set(g):
                files.append(f)
    out = []
    for f in files:
        path = os.path.join(root, f)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                out.append((f, fh.read()))
        else:
            print(f"warning: {f} missing under {root}", file=sys.stderr)
    return out


def css_bundle(which, theme="desktop"):
    if which == "none":
        return []
    return theme_css(THEMES[theme] if which == "theme" else os.path.abspath(which))


# --- the browser -------------------------------------------------------------------------
def alive(port):
    try:
        cdp.targets("127.0.0.1", port)
        return True
    except OSError:
        return False


def browser_binary():
    for name in filter(None, (os.environ.get("NIER_BROWSER"), "brave", "brave-browser",
                              "chromium", "chromium-browser")):
        path = shutil.which(name)
        if path:
            return path
    raise SystemExit("no Brave or Chromium found: set NIER_BROWSER")


def launch(profile, width, height, headless=True, url="about:blank"):
    port = PORTS[profile]
    args = [browser_binary(), f"--remote-debugging-port={port}",
            f"--user-data-dir={private_dir('profile-' + profile)}",
            f"--window-size={width},{height}", "--force-device-scale-factor=1",
            "--no-first-run", "--no-default-browser-check", "--disable-sync", "--mute-audio",
            # cookies readable by the headless and the windowed browser alike
            "--password-store=basic", "--lang=es-419"]
    if headless:
        args += ["--headless=new", f"--user-agent={CLIENT_UA}"]
    proc = subprocess.Popen(args + [url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=not headless)
    for _ in range(150):
        if alive(port):
            return proc
        time.sleep(0.1)
    proc.kill()
    raise SystemExit("the browser did not open its debugger")


class Browser:
    """The profile's browser if it is running, otherwise a headless one for this call."""

    def __init__(self, profile, width, height):
        self.port = PORTS[profile]
        self.proc = None if alive(self.port) else launch(profile, width, height)

    def close(self):
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def tab(self):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/json/new?about:blank",
                                     method="PUT")
        with urllib.request.urlopen(req, timeout=10) as r:
            return Tab(self, json.load(r))


class Tab:
    def __init__(self, browser, target):
        self.browser = browser
        self.id = target["id"]
        self.ws = cdp._WebSocket(cdp.ws_url(target["webSocketDebuggerUrl"], "127.0.0.1",
                                            browser.port))

    def call(self, method, **params):
        return self.ws.call(method, **params)

    def eval(self, js, await_promise=False):
        r = self.call("Runtime.evaluate", expression=js, returnByValue=True,
                      awaitPromise=await_promise)
        if "exceptionDetails" in r:
            d = r["exceptionDetails"]
            raise cdp.CDPError(d.get("exception", {}).get("description") or d.get("text"))
        return r.get("result", {}).get("value")

    def close(self):
        self.ws.close()
        with contextlib.suppress(OSError):
            urllib.request.urlopen(f"http://127.0.0.1:{self.browser.port}/json/close/{self.id}",
                                   timeout=5).read()

    def wait_loaded(self, timeout=30):
        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(0.3)
            with contextlib.suppress(cdp.CDPError):
                if self.eval("document.readyState") == "complete":
                    return True
        return False

    def setup(self, width, height):
        self.call("Emulation.setDeviceMetricsOverride", width=width, height=height,
                  deviceScaleFactor=1, mobile=False)
        self.call("Network.enable")
        self.call("Page.enable")
        # a headless tab never has window focus, so :focus-visible and :focus-within would
        # never match: pretend it has
        with contextlib.suppress(cdp.CDPError):
            self.call("Emulation.setFocusEmulationEnabled", enabled=True)

    def offline(self):
        """Nothing leaves this tab: the network is off. (No URL blocking on top: it would also
        stop the page's styles and images, which come out of the saved archive.)"""
        self.call("Network.emulateNetworkConditions", offline=True, latency=0,
                  downloadThroughput=-1, uploadThroughput=-1)

    def inject(self, css):
        text = "\n".join(f"/* {name} */\n{t}" for name, t in css)
        self.eval("(() => { let s = document.getElementById('nier-theme');"
                  " if (!s) { s = document.createElement('style'); s.id = 'nier-theme'; }"
                  f" s.textContent = {json.dumps(text)};"
                  " (document.head || document.documentElement).appendChild(s); })()")
        self.settle_transitions()

    def settle_transitions(self):
        """Jump Steam's colour transitions (set off by the theme arriving) to their end, so a
        capture or a lint sees the themed page, not a frame between Steam's look and it."""
        self.eval("document.getAnimations().forEach(a => { try { a.finish(); } catch (e) {} })")

    def capture(self):
        r = self.call("Page.captureScreenshot", format="png")
        from PIL import Image
        return Image.open(io.BytesIO(base64.b64decode(r["data"]))).convert("RGB")

    def point_at(self, selector, index=0, mode="hover"):
        """Scroll the element to the middle of the screen; hover it (mouse) or focus it
        (keyboard focus, :focus-visible). Returns its rect or None."""
        sel = json.dumps(selector)
        rect = self.eval(
            f"(() => {{ const e = document.querySelectorAll({sel})[{index}];"
            " if (!e) return null; e.scrollIntoView({block: 'center'});"
            " const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })()")
        if not rect:
            return None
        x, y = rect[0] + min(rect[2] / 2, 40), rect[1] + rect[3] / 2
        if mode == "hover":
            self.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
        else:
            self.eval(f"(() => {{ const e = document.querySelectorAll({sel})[{index}];"
                      " if (!e.matches('a[href], button, input, select, textarea, [tabindex]'))"
                      " e.setAttribute('tabindex', '0'); e.focus({focusVisible: true}); })()")
        time.sleep(0.45)   # past the glitch (160 ms)
        return rect


# --- fetch: the one way to Steam ----------------------------------------------------------
@contextlib.contextmanager
def fetch_lock():
    with open(os.path.join(private_dir(), "steam-fetch.lock"), "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def fetch_log():
    path = os.path.join(private_dir(), "steam-fetch-log.jsonl")
    entries = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                with contextlib.suppress(ValueError):
                    entries.append(json.loads(line))
    return path, entries


def backoff_until():
    path = os.path.join(private_dir(), "steam-backoff-until")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            with contextlib.suppress(ValueError):
                return float(fh.read().strip())
    return 0.0


def wait_turn(lane):
    """Block until a navigation is allowed; refuse (exit) when the hour's budget is spent or a
    back-off is running. Records the navigation in the shared log."""
    until = backoff_until()
    if time.time() < until:
        raise SystemExit(f"Steam back-off until {time.strftime('%H:%M', time.localtime(until))}:"
                         " no fetches")
    path, entries = fetch_log()
    now = time.time()
    hour = [e for e in entries if now - e["t"] < 3600]
    if len(hour) >= PER_HOUR:
        nxt = min(e["t"] for e in hour) + 3600
        raise SystemExit(f"{PER_HOUR} navigations in the last hour: next one at "
                         f"{time.strftime('%H:%M', time.localtime(nxt))}")
    last = max((e["t"] for e in entries), default=0)
    if now - last < GAP:
        time.sleep(GAP - (now - last))
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"t": time.time(), "lane": lane}) + "\n")


BLOCKED_JS = r"""
(() => {
  const nav = performance.getEntriesByType('navigation')[0];
  const status = nav && nav.responseStatus || 0;
  const text = (document.body && document.body.innerText || '').slice(0, 4000);
  return {status, blocked: status === 429 ||
    /too many requests|demasiadas (solicitudes|peticiones)|made too many/i.test(text) ||
    (/^\s*Oops/i.test(text) && text.length < 1500)};
})()
"""


def cmd_fetch(args):
    out = []
    br = Browser(args.profile, args.width, args.height)
    try:
        for spec in args.pages:
            url = page_url(spec)
            have = find_snapshot(args.profile, spec, args.lang)
            if have and not args.refresh:
                print(f"{spec}: already saved ({os.path.basename(have)}); --refresh to fetch it again")
                continue
            dest = new_snapshot_path(args.profile, spec, args.lang)
            with fetch_lock():
                wait_turn(args.lane)
                tab = br.tab()
                try:
                    tab.setup(args.width, args.height)
                    tab.call("Network.setUserAgentOverride", userAgent=args.ua,
                             acceptLanguage="es-419,es")
                    gate = spec.startswith("agecheck")
                    if gate:
                        # the profile keeps the age cookies of earlier pages: drop them so the
                        # gate shows
                        for name, _ in cookies(args.lang, True)[1:]:
                            tab.call("Network.deleteCookies", name=name,
                                     domain="store.steampowered.com", path="/")
                    for name, value in cookies(args.lang, not gate):
                        tab.call("Network.setCookie", name=name, value=value,
                                 domain="store.steampowered.com", path="/", secure=True)
                    tab.call("Page.navigate", url=url)
                    tab.wait_loaded()
                    state = tab.eval(BLOCKED_JS) or {}
                    if state.get("blocked"):
                        with open(os.path.join(private_dir(), "steam-backoff-until"), "w") as fh:
                            fh.write(str(time.time() + BACKOFF))
                        raise SystemExit(f"{spec}: Steam says too many requests (HTTP "
                                         f"{state.get('status')}): no fetches for an hour")
                    # one slow pass down the page so lazy parts load, capped
                    tab.eval("(async () => { const H = document.documentElement.scrollHeight;"
                             " for (let y = 0, i = 0; y < H && i < 14; y += innerHeight * 0.9, i++)"
                             " { scrollTo(0, y); await new Promise(r => setTimeout(r, 450)); }"
                             " scrollTo(0, 0); })()", await_promise=True)
                    time.sleep(args.settle)
                    mhtml = tab.call("Page.captureSnapshot", format="mhtml")["data"]
                    with open(dest, "w", encoding="utf-8") as fh:
                        fh.write(mhtml)
                    os.chmod(dest, 0o600)
                    final = tab.eval("location.href")
                    with open(dest[:-6] + ".txt", "w", encoding="utf-8") as fh:
                        fh.write(f"url: {url}\nlanded: {final}\nprofile: {args.profile}\n"
                                 f"lang: {args.lang}\nviewport: {args.width}x{args.height}\n"
                                 f"ua: {args.ua}\nlane: {args.lane}\n"
                                 f"time: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
                    os.chmod(dest[:-6] + ".txt", 0o600)
                    # (a logged-in page may land on an address with the account's id: not printed)
                    moved = final.rstrip('/') != url.rstrip('/') and args.profile == "anon"
                    print(f"{spec}: saved {len(mhtml) // 1024} KB -> {os.path.basename(dest)}"
                          + (f" (landed on {final})" if moved else ""))
                    out.append(dest)
                    if args.stop_after and len(out) >= args.stop_after:
                        return
                finally:
                    tab.close()
    finally:
        br.close()


def cmd_list(args):
    root = snapshot_dir(args.profile)
    for f in sorted(os.listdir(root)):
        if f.endswith(".mhtml"):
            st = os.stat(os.path.join(root, f))
            print(f"{f[:-6]:40s} {st.st_size // 1024:6d} KB  "
                  f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(st.st_mtime))}")


# --- offline: open a snapshot, theme it ---------------------------------------------------
STRIP_THEME_JS = r"""(() => { let n = 0;
  for (const s of document.styleSheets) {
    if (!(s.href || '').startsWith('cid:')) continue;
    let text = '';
    try { text = [...s.cssRules].map(r => r.cssText).join(' '); } catch (e) { continue; }
    if (/--nier|NieR MPlus/.test(text)) { s.disabled = true; n++; }
  }
  return n; })()"""


def open_snapshot(br, args, spec, css):
    path = find_snapshot(args.profile, spec)
    if not path:
        raise SystemExit(f"{spec}: no snapshot in {snapshot_dir(args.profile)}; see `list`")
    tab = br.tab()
    tab.setup(args.width, args.height)
    tab.offline()
    tab.call("Page.navigate", url="file://" + path)
    tab.wait_loaded()
    # captures from the Steam client already carry the theme CSS Loader had injected then
    # (saved as cid: sheets): switch those off, so only the theme under test applies
    tab.eval(STRIP_THEME_JS)
    if css:
        tab.inject(css)
    # the theme's fonts are data URLs with font-display: block: shoot once they are in
    with contextlib.suppress(cdp.CDPError):
        tab.eval("Promise.race([document.fonts.ready.then(() => true),"
                 " new Promise(r => setTimeout(r, 5000))])", await_promise=True)
    if args.profile == "session":
        tab.eval(MASK_JS)
    time.sleep(args.settle)
    return tab


def save(img, path, scale):
    if scale != 1:
        from PIL import Image
        img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    img.save(path, optimize=True)
    print(path)


def cmd_shot(args):
    os.makedirs(args.out, exist_ok=True)
    css = css_bundle(args.css, args.theme)
    br = Browser("offline", args.width, args.height)
    try:
        for spec in args.pages:
            tab = open_snapshot(br, args, spec, css)
            try:
                name = args.name or slug(spec)
                if args.scroll:
                    tab.eval(f"scrollTo(0, {args.scroll})")
                    time.sleep(0.3)
                if args.hover or args.focus:
                    mode = "hover" if args.hover else "focus"
                    sel = args.hover or args.focus
                    if not tab.point_at(sel, args.index, mode):
                        print(f"{spec}: nothing matches {sel!r}", file=sys.stderr)
                        continue
                    save(tab.capture(), os.path.join(args.out, f"{name}-{mode}.png"), args.scale)
                elif args.full:
                    from PIL import Image
                    H = tab.eval("document.documentElement.scrollHeight")
                    shots, y = [], 0
                    while y < H and len(shots) < args.full:
                        tab.eval(f"scrollTo(0, {y})")
                        time.sleep(0.3)
                        real = tab.eval("scrollY")
                        shots.append((real, tab.capture()))
                        if real + args.height >= H:
                            break
                        y += args.height
                    sheet = Image.new("RGB", (args.width, min(shots[-1][0] + args.height, H)))
                    for real, img in shots:
                        sheet.paste(img, (0, real))
                    save(sheet, os.path.join(args.out, f"{name}-full.png"), args.scale)
                else:
                    save(tab.capture(), os.path.join(args.out, f"{name}.png"), args.scale)
            finally:
                tab.close()
    finally:
        br.close()


# --- lint: colours and images off the palette ----------------------------------------------
PALETTE = {
    "paper": "#d2ccb5", "paper-hi": "#ece6d2", "paper-lt": "#e0dac1", "panel": "#cec8b0",
    "panel-deep": "#bcb59e", "ink": "#4a4740", "ink-soft": "#55524a", "ink-mute": "#858170",
    "title": "#5d5b4e", "active": "#6e6a5c", "salmon": "#bb9a7e", "yellow": "#e5dba8",
    "mint": "#6fb39a", "red": "#b0483a", "bars": "#b1aa97", "strip": "#80776a",
    "strip-hi": "#6e6958", "grid": "#282620",
}

LINT_JS = r"""
(() => {
  const pal = %PALETTE%;
  const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const P = Object.entries(pal).map(([k, v]) => [k, hex(v)]);
  const parse = s => { const m = s.match(/rgba?\(([^)]+)\)/); if (!m) return null;
    const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number);
    return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const near = c => { let best = ['', 1e9];
    for (const [k, v] of P) { const d = Math.hypot(c[0] - v[0], c[1] - v[1], c[2] - v[2]);
      if (d < best[1]) best = [k, d]; } return best; };
  const lum = c => { const f = x => { x /= 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const contrast = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const paper = hex(pal.paper);
  const name = e => { let s = e.tagName.toLowerCase(); if (e.id) s += '#' + e.id;
    const c = (e.getAttribute('class') || '').trim().split(/\s+/).filter(Boolean).slice(0, 3);
    if (c.length) s += '.' + c.join('.'); return s; };
  const path = e => { const out = []; for (let n = e; n && n.nodeType === 1 && out.length < 3; n = n.parentElement) out.unshift(name(n)); return out.join(' > '); };
  const blueish = c => c[2] > c[0] + 18 && c[2] > c[1] - 4;
  const sat = c => { const mx = Math.max(c[0], c[1], c[2]), mn = Math.min(c[0], c[1], c[2]); return mx ? (mx - mn) / mx : 0; };
  const issues = {};
  const add = (kind, val, e, extra) => { const k = kind + ' ' + val + ' @ ' + path(e);
    (issues[k] = issues[k] || {kind, value: val, where: path(e), count: 0, extra}).count++; };
  const all = document.querySelectorAll('body *');
  // images the theme took away: background images Steam paints that are gone with the theme on
  const sheet = document.getElementById('nier-theme');
  if (sheet) {
    sheet.disabled = true;
    const before = new Map();
    for (const e of all) { const b = getComputedStyle(e).backgroundImage;
      if (b && b !== 'none' && /url\(/.test(b)) before.set(e, b); }
    sheet.disabled = false;
    document.getAnimations().forEach(a => { try { a.finish(); } catch (e) {} });
    for (const [e, b] of before) {
      const r = e.getBoundingClientRect();
      if (r.width < 4 || r.height < 4) continue;
      const now = getComputedStyle(e).backgroundImage;
      if (!now || now === 'none' || !/url\(/.test(now)) {
        const u = (b.match(/url\("?([^")]+)"?\)/) || [, b])[1].replace(/^https?:\/\/[^/]+/, '').slice(0, 90);
        add('lost-image', u, e, Math.round(r.width) + 'x' + Math.round(r.height));
      }
    }
  }
  for (const e of all) {
    if (e.closest('#nier-theme')) continue;
    const r = e.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) continue;
    const cs = getComputedStyle(e);
    if (cs.visibility === 'hidden' || cs.display === 'none' || +cs.opacity === 0) continue;
    const ownText = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (ownText) {
      const c = parse(cs.color);
      if (c && c[3] > 0.3) {
        const [k, d] = near(c);
        if (blueish(c) || (sat(c) > 0.3 && d > 30)) add('text-colour', cs.color, e, k);
        else if (contrast(c, paper) < 4.5 && contrast(c, hex(pal.ink)) < 4.5 && !['paper-hi', 'paper-lt', 'paper', 'yellow'].includes(k)) add('text-pale', cs.color + ' ' + contrast(c, paper).toFixed(2) + ':1', e, k);
      }
    }
    const bg = parse(cs.backgroundColor);
    if (bg && bg[3] > 0.08) { const [k, d] = near(bg);
      if (blueish(bg) || d > 40) add('background', cs.backgroundColor, e, k + ' ' + Math.round(d)); }
    const bi = cs.backgroundImage;
    if (bi && bi !== 'none') {
      if (/gradient/.test(bi)) { for (const m of bi.matchAll(/rgba?\([^)]+\)/g)) { const c = parse(m[0]);
          if (c && c[3] > 0.08 && (blueish(c) || near(c)[1] > 40)) { add('gradient', m[0], e, bi.slice(0, 80)); break; } } }
      for (const m of bi.matchAll(/url\("?([^")]+)"?\)/g)) {
        const u = m[1];
        if (/^data:/.test(u)) continue;
        if (/\/steam\/apps\/|store_item_assets|\/clan|\/ugc\/|avatars|\/images\/apps\//.test(u)) continue;
        if (cs.filter === 'none') add('ui-image', u.replace(/^https?:\/\/[^/]+/, ''), e, '');
      }
    }
    if (e.tagName === 'IMG' && cs.filter === 'none') {
      const u = e.currentSrc || e.src || '';
      if (!/\/steam\/apps\/|store_item_assets|\/clan|\/ugc\/|avatars|\/images\/apps\//.test(u))
        add('ui-img', u.replace(/^https?:\/\/[^/]+/, '').slice(0, 90), e, '');
    }
    for (const side of ['Top', 'Left']) {
      if (parseFloat(cs['border' + side + 'Width']) > 0 && cs['border' + side + 'Style'] !== 'none') {
        const c = parse(cs['border' + side + 'Color']);
        if (c && c[3] > 0.15 && (blueish(c) || near(c)[1] > 45)) add('border', cs['border' + side + 'Color'], e, side);
      }
    }
    if (e.tagName === 'svg' || e.tagName === 'path') {
      const f = parse(cs.fill);
      if (f && f[3] > 0.2 && (blueish(f) || near(f)[1] > 45)) add('svg-fill', cs.fill, e, '');
    }
    const sh = cs.boxShadow;
    if (sh && sh !== 'none') for (const m of sh.matchAll(/rgba?\([^)]+\)/g)) { const c = parse(m[0]);
      if (c && c[3] > 0.1 && (blueish(c) || near(c)[1] > 45)) { add('shadow', m[0], e, ''); break; } }
  }
  return Object.values(issues).sort((a, b) => b.count - a.count);
})()
"""


def cmd_lint(args):
    css = css_bundle(args.css, args.theme)
    br = Browser("offline", args.width, args.height)
    report = {}
    try:
        for spec in args.pages:
            tab = open_snapshot(br, args, spec, css)
            try:
                issues = tab.eval(LINT_JS.replace("%PALETTE%", json.dumps(PALETTE))) or []
                report[spec] = issues
                print(f"== {spec}: {len(issues)} kinds of off-palette paint")
                for i in issues[: args.top]:
                    print(f"  {i['count']:4d}  {i['kind']:12s} {i['value'][:60]:60s} {i['where'][:150]}")
            finally:
                tab.close()
    finally:
        br.close()
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=1)


GUARDS = ("html:where(:not(.GamepadMode))", ":root:where(:not(.GamepadMode))",
          ":where(html:not(.GamepadMode))")


def style_selectors(css):
    """Every selector of css's style rules (inside @media / @supports too; comments already
    removed), whitespace collapsed."""
    out, i, n = [], 0, len(css)
    while i < n:
        j = i
        while j < n and css[j] not in "{;":
            j = css.index(css[j], j + 1) + 1 if css[j] in "\"'" else j + 1
        if j >= n:
            break
        head = css[i:j].strip()
        if css[j] == ";":
            i = j + 1
            continue
        depth, k = 0, j
        while True:
            if css[k] in "\"'":
                k = css.index(css[k], k + 1)
            elif css[k] == "{":
                depth += 1
            elif css[k] == "}":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        if head.startswith("@"):
            if head.split(None, 1)[0].lower() in ("@media", "@supports", "@layer", "@container"):
                out += style_selectors(css[j + 1:k])
        else:
            depth, cur, parts = 0, "", []
            for c in head:
                depth += (c in "([") - (c in ")]")
                if c == "," and depth == 0:
                    parts.append(cur)
                    cur = ""
                else:
                    cur += c
            parts.append(cur)
            out += [" ".join(p.split()) for p in parts if p.strip()]
        i = k + 1
    return out


# after the prefix guard (a descendant of <html>), a selector that could stand for <html> itself
# (a bare pseudo-element such as the page's ::-webkit-scrollbar, *, an attribute) or that starts
# with a class the store puts on <html> would lose it: those attach the guard to html instead
ROOT_REACHING = re.compile(r"(::|\*|\[|\.(responsive|client|DesktopUI|touch|GamepadMode)(?![\w-]))")


def guard_problems(css):
    """Desktop store selectors without the GamepadMode guard, or with the prefix form where it
    cannot work."""
    out = []
    for sel in style_selectors(css):
        if not sel.startswith(GUARDS):
            out.append(f"no GamepadMode guard: {sel[:70]}")
        elif sel.startswith(GUARDS[2]) and ROOT_REACHING.match(sel[len(GUARDS[2]):].lstrip()):
            out.append(f"may stand for <html>: write html:where(:not(.GamepadMode))...: {sel[:70]}")
    return out


def cmd_classes(args):
    """What CSS Loader's injection (css_inject.py) would break in the store CSS:
    - `.Name` anywhere outside comments, Name a client class name: rewritten to a client hash
      (in a selector it stops matching; in a url() it breaks the address);
    - `[class~="Name"]` (any of ~= *= ^= |=) in DOUBLE quotes: rewritten the same way when Name is a
      client name; single quotes are left alone, so every class attribute selector uses them;
    - any backslash: doubled on the way in, so CSS escapes (content: "\\25B8") break: write the
      character itself.
    And for the desktop theme, whose store tab is also Big Picture's store (<html class="GamepadMode">):
    - a selector without the guard (store.css's header): it would theme Big Picture's store."""
    path = os.environ.get("NIER_TRANSLATIONS",
                          os.path.expanduser("~/homebrew/themes/css_translations.json"))
    with open(path, encoding="utf-8") as fh:
        tr = json.load(fh)
    names = set(tr)
    for v in tr.values():
        names.update(v if isinstance(v, list) else [v])
    bad = 0

    def report(msg):
        nonlocal bad
        bad += 1
        print(msg)

    for name, text in theme_css(THEMES[args.theme]):
        if "store" not in name:
            continue
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        for c in sorted(set(re.findall(r"\.([_a-zA-Z][\w-]*)", text))):
            if c in names:
                report(f"{name}: .{c} is a CSS Loader name: write [class~='{c}']")
        for c in sorted(set(re.findall(r'\[class[*^|~]?="([^"\]]*)"\]', text))):
            report(f"{name}: [class...=\"{c}\"] in double quotes: use single quotes")
        for n, line in enumerate(text.splitlines(), 1):
            if "\\" in line:
                report(f"{name}: a backslash (CSS Loader doubles it): {line.strip()[:70]}")
        if args.theme == "desktop":
            for problem in guard_problems(text):
                report(f"{name}: {problem}")
    print("no clashes" if not bad else f"{bad} problems")
    return 1 if bad else 0


def cmd_serve(args):
    """Keep the offline browser running, so many shot / lint calls (in parallel too) reuse it."""
    if alive(PORTS["offline"]):
        print("already running on port", PORTS["offline"])
        return
    proc = launch("offline", args.width, args.height)
    print(f"offline browser on port {PORTS['offline']} (pid {proc.pid}); Ctrl+C stops it")
    try:
        proc.wait()
    except KeyboardInterrupt:
        proc.terminate()


def cmd_login(args):
    """Open the session profile in a window on the store's login page: the user logs in by
    hand (password or QR code). This is one navigation, so it waits its turn like fetch."""
    if args.profile != "session":
        raise SystemExit("login is for --profile session")
    if alive(PORTS["session"]):
        raise SystemExit("the session browser is already running")
    with fetch_lock():
        wait_turn("desktop-login")
        launch("session", args.width, args.height, headless=False, url=STORE + "login/")
    print("session browser open on the login page: log in there, then close the window")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--profile", choices=["anon", "session"], default="anon")
    ap.add_argument("--theme", choices=sorted(THEMES), default="desktop",
                    help="whose storepages CSS shot/lint/classes inject (default desktop)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, settle):
        p.add_argument("pages", nargs="+")
        p.add_argument("--width", type=int, default=1440)
        p.add_argument("--height", type=int, default=900)
        p.add_argument("--settle", type=float, default=settle)

    p = sub.add_parser("fetch", help="save pages from Steam (throttled)")
    common(p, 2.0)
    p.add_argument("--lang", default="latam", help="Steam_Language cookie (english, latam...)")
    p.add_argument("--refresh", action="store_true")
    p.add_argument("--ua", default=CLIENT_UA, help="user agent (default: the desktop client's)")
    p.add_argument("--lane", default="store-desktop", help="name written in the fetch log")
    p.add_argument("--stop-after", type=int, default=0, help="save at most N pages")
    p.set_defaults(fn=cmd_fetch)

    p = sub.add_parser("shot", help="screenshots of saved pages (offline)")
    common(p, 0.6)
    p.add_argument("--css", default="theme")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--name")
    p.add_argument("--scale", type=float, default=1)
    p.add_argument("--full", type=int, nargs="?", const=8, default=0,
                   help="stitch up to N screenfuls (default 8)")
    p.add_argument("--scroll", type=int, default=0)
    p.add_argument("--hover")
    p.add_argument("--focus")
    p.add_argument("--index", type=int, default=0)
    p.set_defaults(fn=cmd_shot)

    p = sub.add_parser("lint", help="off-palette paint on saved pages (offline)")
    common(p, 0.6)
    p.add_argument("--css", default="theme")
    p.add_argument("--json")
    p.add_argument("--top", type=int, default=40)
    p.set_defaults(fn=cmd_lint)

    p = sub.add_parser("list", help="saved snapshots")
    p.set_defaults(fn=cmd_list)

    p = sub.add_parser("classes", help="store class names CSS Loader would rewrite")
    p.set_defaults(fn=cmd_classes)

    p = sub.add_parser("serve", help="keep the offline browser running (port 9335)")
    p.add_argument("--width", type=int, default=1440)
    p.add_argument("--height", type=int, default=900)
    p.set_defaults(fn=cmd_serve)

    p = sub.add_parser("login", help="session profile: log in by hand in a window")
    p.add_argument("--width", type=int, default=1280)
    p.add_argument("--height", type=int, default=900)
    p.set_defaults(fn=cmd_login)

    p = sub.add_parser("pages", help="the named pages")
    p.set_defaults(fn=lambda a: print("\n".join(f"{k:16s} {STORE}{v}" for k, v in PAGES.items())))

    args = ap.parse_args()
    sys.exit(args.fn(args) or 0)


if __name__ == "__main__":
    main()
