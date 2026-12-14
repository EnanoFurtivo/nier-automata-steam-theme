"""Render a Big Picture MHTML snapshot offline at a given viewport, optionally with other CSS.

Deck work is checked on snapshots (CDP Page.captureSnapshot, format "mhtml") taken once on
the Deck or the TV, so the live devices are needed only for the final check. The snapshot is
opened in a headless Brave/Chromium with every network lookup failing (the archive's own parts
still load), at the device's CSS viewport and pixel ratio: the Deck's Big Picture window is
854x534 CSS px at devicePixelRatio 1.5.

The theme in the snapshot is the CSS Loader <style> elements Steam had when it was captured.
--strip-theme removes them, --css adds files (each as a <style> at the end of <head>) and
--replace puts a file in place of one of them, so a new build can be compared with the old one
on the same DOM. Class names in the snapshot are the client's hashes, as CSS Loader wrote them:
the files given are translated the same way first, with --translations (default: CSS Loader's
css_translations.json; a beta client needs the beta_map output).

What a snapshot cannot show: Chromium opens it with forms sandboxed (every button matches
:disabled; the rules are rewritten to ask for the attribute, as on the device), and Steam's
newer pages (the achievements page) style themselves with sheets the snapshot does not keep,
so their colours and some ties between Steam's rules and the theme's are the live page's
alone: check those on the device's own screenshots.

Usage:
    python3 bigpicture/dev/deck/render.py SNAP.mhtml OUT.png [--size 854x534] [--dpr 1.5]
        [--strip-theme] [--css FILE ...] [--replace INDEX:FILE ...] [--eval JS] [--screen WxH]
        [--translations JSON] [--width-out 1280]
"""
import argparse
import base64
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, ROOT)
from shared.dev.tools import beta_map, cdp  # noqa: E402

THEME = os.path.join(ROOT, "bigpicture")
FONT_URL = re.compile(r'url\("/themes_custom/[^/"]+/fonts/([^"]+)"\)')

# CSS Loader marks every style it injects with this id prefix.
THEME_STYLE_SELECTOR = 'style[id^="css-loader-"], style.css-loader-style'


def browser_binary():
    for name in filter(None, (os.environ.get("NIER_BROWSER"), "brave", "brave-browser",
                              "chromium", "chromium-browser")):
        path = shutil.which(name)
        if path:
            return path
    raise SystemExit("no Brave or Chromium found: set NIER_BROWSER")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Browser:
    """A throwaway headless browser that cannot reach the network."""

    def __init__(self):
        self.port = free_port()
        self.profile = tempfile.mkdtemp(prefix="nier-deck-render-")
        self.proc = subprocess.Popen([
            browser_binary(), "--headless=new", f"--remote-debugging-port={self.port}",
            f"--user-data-dir={self.profile}", "--no-first-run", "--no-default-browser-check",
            "--disable-sync", "--disable-extensions", "--mute-audio",
            "--force-device-scale-factor=1",
            # no lookups, no proxyless fallback: only the archive's parts load
            "--host-resolver-rules=MAP * ~NOTFOUND", "--proxy-server=127.0.0.1:9",
            "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(150):
            try:
                self.page = next(t for t in cdp.targets("127.0.0.1", self.port)
                                 if t.get("type") == "page")
                break
            except (OSError, StopIteration):
                time.sleep(0.1)
        else:
            self.close()
            raise SystemExit("the browser did not open its debugger")
        self.ws = cdp._WebSocket(cdp.ws_url(self.page["webSocketDebuggerUrl"],
                                            "127.0.0.1", self.port))

    def eval(self, js, await_promise=False):
        r = self.ws.call("Runtime.evaluate", expression=js, returnByValue=True,
                         awaitPromise=await_promise)
        if "exceptionDetails" in r:
            raise cdp.CDPError(json.dumps(r["exceptionDetails"])[:500])
        return r.get("result", {}).get("value")

    def close(self):
        try:
            self.proc.terminate()
            self.proc.wait(10)
        except Exception:
            self.proc.kill()
        shutil.rmtree(self.profile, ignore_errors=True)


def default_translations():
    sys.path.insert(0, os.path.join(ROOT, "shared", "dev"))
    import build  # noqa: E402  (shared/dev/build.py)
    return build.DEFAULT_TRANSLATIONS


_MAPS = {}


def theme_fonts_css():
    """The theme's @font-face rules with the fonts inlined. CSS Loader serves them from its
    own server, which the snapshot does not hold: without them every label is measured in a
    fallback face (Backspace's label looked clear of its glyph offline and was not)."""
    with open(os.path.join(THEME, "css", "base.css"), encoding="utf-8") as fh:
        rules = re.findall(r"@font-face\s*\{[^}]*\}", fh.read())

    def inline(m):
        path = os.path.join(THEME, "fonts", m.group(1))
        if not os.path.exists(path):
            return m.group(0)
        with open(path, "rb") as fh:
            return 'url("data:font/woff2;base64,%s")' % base64.b64encode(fh.read()).decode()
    return "\n".join(FONT_URL.sub(inline, r) for r in rules)


def loader_text(path, translations):
    """The file's CSS with class names rewritten as CSS Loader rewrites them on injection."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if translations not in _MAPS:
        with open(translations, encoding="utf-8") as fh:
            _MAPS[translations] = beta_map.loader_map(json.load(fh))
    return beta_map.translate_css(text, _MAPS[translations])


def theme_files(window):
    """The theme's own files CSS Loader injects in `window` (bigpicture, QuickAccess, MainMenu
    or toasts), in theme.json's order: the first sheets of a snapshot of that window, before
    the options' files. The snapshot must come from a theme with the same file list."""
    with open(os.path.join(THEME, "theme.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    tabs = manifest.get("tabs", {})
    files = []
    for path, where in manifest["inject"].items():
        targets = set()
        for w in where:
            targets.update(tabs.get(w, [w]))
        if window in targets or (window == "toasts" and "notificationtoasts_.*" in targets):
            files.append(os.path.join(THEME, path))
    return files


UNSANDBOX_FORMS_JS = """(() => { let n = 0;
  const walk = (rules) => { for (const r of rules) {
    if (r.selectorText && /:(disabled|enabled)/.test(r.selectorText)) {
      r.selectorText = r.selectorText.replace(/:disabled/g, '[disabled]')
                                     .replace(/:enabled/g, ':not([disabled])'); n++; }
    else if (r.cssRules) walk(r.cssRules); } };
  for (const s of document.styleSheets) { try { walk(s.cssRules); } catch (e) {} }
  return n; })()"""


def option_files():
    """The files the theme's options inject (theme.json patches), any window."""
    with open(os.path.join(THEME, "theme.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    files = []
    for patch in manifest.get("patches", {}).values():
        for value in patch.get("values", {}).values():
            for path in value:
                full = os.path.join(THEME, path)
                if full not in files and os.path.exists(full):
                    files.append(full)
    return files


# "selector|property" for every declaration of a sheet, @media and @supports included (an
# option is often a single :root rule: its variables tell it apart)
SELECTORS_JS = """((sheet) => { const out = [];
  const walk = (rules) => { for (const r of rules) {
    if (r.selectorText) { for (let k = 0; k < r.style.length; k++) out.push(r.selectorText + '|' + r.style[k]); }
    else if (r.cssRules) walk(r.cssRules); } };
  try { walk(sheet.cssRules); } catch (e) {} return out; })"""


def rebuild_options(b, translations, first):
    """Put the current option files in place of the snapshot's, from sheet `first` on. A
    snapshot's option sheets follow the theme's own files, in the order the options were
    switched on: each theme sheet is matched with the option file whose selectors it shares
    most (their text is the build of their day). Returns [(index, file)]."""
    sheets = [set(v) for v in
              b.eval("[...document.styleSheets].map(s => %s(s))" % SELECTORS_JS)]
    files = {}
    for path in option_files():
        text = loader_text(path, translations)
        files[path] = set(b.eval("(() => { const s = document.createElement('style');"
                                 " s.media = 'not all'; s.textContent = %s;"
                                 " document.head.appendChild(s); const v = %s(s.sheet);"
                                 " s.remove(); return v; })()" % (json.dumps(text), SELECTORS_JS)))
    # each sheet takes the file it shares most declarations with, if clearly that one
    done = []
    for i in range(first, len(sheets)):
        have = sheets[i]
        if not have:
            continue
        scores = sorted(((len(v & have) / len(v | have), p) for p, v in files.items() if v),
                        reverse=True)
        if scores and scores[0][0] >= 0.5 and (len(scores) < 2 or scores[1][0] < scores[0][0]):
            if scores[0][1] not in (d[1] for d in done):
                done.append((i, scores[0][1]))
    for index, path in done:
        text = loader_text(path, translations)
        b.eval("(() => { const old = document.styleSheets[%d].ownerNode;"
               " const s = document.createElement('style');"
               " s.dataset.nierDeck = %s; s.textContent = %s;"
               " old.replaceWith(s); })()"
               % (index, json.dumps(os.path.relpath(path, THEME)), json.dumps(text)))
    return done


def render(snapshot, out, size=(854, 534), dpr=1.5, strip_theme=False, css=(), js=None,
           width_out=None, settle=0.5, browser=None, replace=(), translations=None,
           fonts=True, screen=None, options=False, rebuild=None):
    """Render `snapshot` to `out` (PNG); returns the value of `js` if given. `screen` (CSS px,
    WxH) is what the device-* media features read: the screen the window sits on. It defaults
    to the window's size (Big Picture fills the screen); give it for the side windows (Deck
    853x533, TV 1500x843: screen.width/height as measured)."""
    translations = translations or default_translations()
    own = browser is None
    b = browser or Browser()
    try:
        screen = screen or size
        b.ws.call("Emulation.setDeviceMetricsOverride", width=size[0], height=size[1],
                  deviceScaleFactor=dpr, mobile=False,
                  screenWidth=screen[0], screenHeight=screen[1])
        b.ws.call("Page.enable")
        b.ws.call("Page.navigate", url="file://" + os.path.abspath(snapshot))
        for _ in range(200):
            if b.eval("document.readyState") == "complete":
                break
            time.sleep(0.05)
        if fonts:
            b.eval("(() => { const s = document.createElement('style');"
                   f" s.textContent = {json.dumps(theme_fonts_css())};"
                   " document.head.appendChild(s); })()")
            b.eval("Promise.allSettled(['300 16px', '400 16px', '500 16px'].flatMap(f =>"
                   " [document.fonts.load(f + ' \"NieR MPlus\"'),"
                   " document.fonts.load(f + ' \"NieR Zen\"')])).then(() => true)",
                   await_promise=True)
        if strip_theme:
            # a snapshot keeps the theme's <style>s as <link>s to parts of the archive: they
            # are found by their text (every file of the theme uses its --nier-* variables)
            b.eval(f"document.querySelectorAll({json.dumps(THEME_STYLE_SELECTOR)})"
                   ".forEach(s => s.remove());"
                   " [...document.styleSheets].forEach(s => { try {"
                   " if ([...s.cssRules].some(r => /--nier-|NieR/.test(r.cssText)))"
                   " s.disabled = true; } catch (e) {} })")
        if rebuild:
            # the snapshot keeps every <style> as a <link> to a part of the archive, in the
            # document's order: CSS Loader's files in theme.json's injection order, after any
            # sheet injected before them (a tester's privacy CSS): the first that uses the
            # theme's variables is base.css
            first = b.eval("[...document.styleSheets].findIndex(s => { try { return [...s.cssRules]"
                           ".some(r => /--nier-|NieR/.test(r.cssText)); } catch (e) { return false; } })")
            replace = [(max(first, 0) + i, f) for i, f in enumerate(theme_files(rebuild))] \
                + list(replace)
        for index, path in replace:
            text = loader_text(path, translations)
            b.eval("(() => { const old = document.styleSheets[%d].ownerNode;"
                   " const s = document.createElement('style');"
                   " s.dataset.nierDeck = %s; s.textContent = %s;"
                   " old.replaceWith(s); })()"
                   % (index, json.dumps(os.path.basename(path)), json.dumps(text)))
        if options:
            # replaced sheets become <style>s at the same index: the options follow them
            rebuild_options(b, translations, max((i for i, _ in replace), default=-1) + 1)
        for path in css:
            text = loader_text(path, translations)
            b.eval("(() => { const s = document.createElement('style');"
                   f" s.dataset.nierDeck = {json.dumps(os.path.basename(path))};"
                   f" s.textContent = {json.dumps(text)};"
                   " document.head.appendChild(s); })()")
        # Chromium opens an MHTML archive with forms sandboxed: every button and input then
        # matches :disabled (and none :enabled) while its `disabled` is false, and the theme's
        # disabled look (half opacity) lands on every Settings button and dropdown. On the
        # device only the attribute disables them: the rules ask for the attribute instead
        b.eval(UNSANDBOX_FORMS_JS)
        b.eval("document.fonts.ready.then(() => true)", await_promise=True)
        time.sleep(settle)
        value = b.eval(js, await_promise=True) if js else None
        if out:
            r = b.ws.call("Page.captureScreenshot", format="png")
            with open(out, "wb") as fh:
                fh.write(base64.b64decode(r["data"]))
            if width_out:
                from PIL import Image
                im = Image.open(out)
                if im.width != width_out:
                    h = round(im.height * width_out / im.width)
                    im.resize((width_out, h), Image.LANCZOS).save(out)
        return value
    finally:
        if own:
            b.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("snapshot")
    ap.add_argument("out", nargs="?", help="PNG to write (omit with --eval for values only)")
    ap.add_argument("--size", default="854x534", help="CSS viewport, WxH")
    ap.add_argument("--dpr", type=float, default=1.5)
    ap.add_argument("--screen", help="screen size in CSS px, WxH, for the device-* media "
                                     "features (default: --size)")
    ap.add_argument("--strip-theme", action="store_true", help="drop CSS Loader's styles")
    ap.add_argument("--rebuild", metavar="WINDOW",
                    help="put the current build (bigpicture/css) in place of the theme's own "
                         "sheets of WINDOW (bigpicture, QuickAccess, MainMenu, toasts) and of "
                         "the options' sheets")
    ap.add_argument("--css", action="append", default=[], help="extra stylesheet (repeatable)")
    ap.add_argument("--replace", action="append", default=[], metavar="INDEX:FILE",
                    help="put FILE in place of document.styleSheets[INDEX] (repeatable); "
                         "css/deck/deck.css is sheet 2 in the bigpicture, QuickAccess and "
                         "MainMenu windows (after base.css and controls.css)")
    ap.add_argument("--eval", dest="js", help="JS to evaluate after styling; prints the value")
    ap.add_argument("--width-out", type=int, help="downscale the PNG to this width")
    ap.add_argument("--translations", help="translations JSON for the files given "
                                           "(default: CSS Loader's css_translations.json)")
    a = ap.parse_args(argv)
    w, h = (int(v) for v in a.size.lower().split("x"))
    replace = [(int(i), f) for i, f in (r.split(":", 1) for r in a.replace)]
    screen = tuple(int(v) for v in a.screen.lower().split("x")) if a.screen else None
    value = render(a.snapshot, a.out, (w, h), a.dpr, a.strip_theme, a.css, a.js, a.width_out,
                   replace=replace, translations=a.translations, screen=screen,
                   options=bool(a.rebuild), rebuild=a.rebuild)
    if a.js:
        print(json.dumps(value, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
