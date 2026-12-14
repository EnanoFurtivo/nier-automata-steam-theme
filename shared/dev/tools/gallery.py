"""Regenerates every README gallery image (screenshots/NN-*.jpg) with the same file names.

    python3 -m shared.dev.tools.gallery [--dry-run] [--only NAME[,NAME...]] [--out DIR]

What a run does (against the real Steam, through the CEF debugger):

1. reads the user's current values of every NieR-Automata option (CSS Loader `get_themes`) and
   switches each one to its default from theme.json (`set_patch_of_theme`; config_USER.json is
   never edited by hand);
2. turns on privacy mode (privacy_mode.css in every Steam window, plus a pass that covers the
   text of the user's account name, persona name, friends' names and the local denylist) and,
   before writing each image, checks that no visible avatar or name is left: a capture that
   fails the check is not written;
3. goes to each surface, takes a 4K gamescope screenshot (never a CDP clip with scale < 1) and
   writes a 1920 px JPEG of at most 1 MiB carrying the `nier-privacy` Comment marker;
4. always (try/finally) puts the user's option values back, turns privacy mode off, hides the
   keyboard, closes menus and dialogs and returns to /library/home.

No game is launched (the game page is The Binding of Isaac: Rebirth's, 250900) and no keyboard
key is sent while a game is running: every key checks that first.

NAME for --only is the file stem, its number or its word: `10-toast`, `10`, `toast`."""
import argparse
import contextlib
import dataclasses
import io
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
THEME_JSON = REPO / "bigpicture" / "theme.json"
OUT_DIR = REPO / "screenshots"  # the README gallery, at the repo root
DENYLIST = Path(__file__).with_name("privacy_denylist.local")
FONT = REPO / "shared" / "fonts" / "MPLUS1p-Regular.woff2"

GAME = 250900            # The Binding of Isaac: Rebirth: its page is shown, never launched
# the game page slot: NieR Replicant ver.1.22474487139... (not installed, little playtime, a
# quiet grey hero) on its game-info tab, which shows no friends; never installed or launched
PAGE_GAME = 1113560
PAGE_TAB = "INFORMACIÓN DEL JUEGO"
WIDTH = 1920             # every full-screen image: 1920x1080 (half of the 4K capture)
MAX_BYTES = 1 << 20      # CSS Loader store limit per image
MARKER = b"nier-privacy"  # JPEG Comment that privacy_check requires
INK = (78, 75, 66)       # #4e4b42, the gutter and header of the covers comparison
PAPER_HI = (233, 228, 208)
COVER_MODES = (("Color original", "COLOR ORIGINAL"), ("Sepia", "SEPIA"),
               ("Paleta NieR", "PALETA NIER"))
# covers comparison: per mode, a bottom-aligned crop of the 4K home screen (fractions of the
# capture), shrunk to a 630x930 panel; three panels with 15 px gutters under a 70 px header
# left, top, width, bottom of the unfocused home: the 3rd and 4th capsule slots whole, half a
# neighbour on each side, the shelf below, and nothing of the help strip (it starts at ~94%).
# 630:930 at 1080p, so the panel is a plain resize of the crop, never stretched.
COVER_CROP = (0.6034, 0.064, 0.328125, 0.925)
COVER_PANEL = (630, 930)
COVER_GUTTER = 15
COVER_HEADER = 70


@dataclasses.dataclass(frozen=True)
class Shot:
    file: str        # file name inside screenshots/
    caption: str     # README caption
    steps: tuple     # what the live run does, for --dry-run
    kind: str = "full"  # full | toast (bottom-right 1:1 detail) | covers (three-way comparison)

    @property
    def stem(self):
        return self.file.rsplit(".", 1)[0]

    def matches(self, name):
        name = name.strip().lower()
        num, _, word = self.stem.partition("-")
        return name in (self.stem, self.file, num, str(int(num)), word)


SHOTS = (
    Shot("01-inicio.jpg", "Home", ("navigate /library/home",)),
    Shot("02-biblioteca.jpg", "Library", ("navigate /library",)),
    Shot("03-juego.jpg", "Game page",
         (f"navigate /library/app/{PAGE_GAME} (not installed, not launched)",
          f"select the «{PAGE_TAB.capitalize()}» tab", "wait out Steam's remote-play tip")),
    Shot("04-menu.jpg", "Main menu", ("navigate /library/home", "open main menu")),
    Shot("05-configuracion.jpg", "Settings › Display",
         ("navigate /settings/display", "key right (page list → content)", "key down")),
    Shot("06-acceso-rapido.jpg", "Quick access",
         ("navigate /library/home", "open quick access on Quick settings")),
    Shot("07-menu-contextual.jpg", "Context menu",
         ("navigate /library/home", "key down (first capsule)", "key F9 (context menu)")),
    Shot("08-propiedades.jpg", "Game properties",
         (f"navigate /library/app/{GAME} (not launched)", "open the Manage (gear) menu",
          "move focus to «Propiedades…» and press Enter")),
    Shot("09-teclado.jpg", "On-screen keyboard",
         ("navigate /search", "put back Steam's default glyphs before the keyboard opens",
          "focus the search field", "show the virtual keyboard (with no trackpad cursors)")),
    Shot("10-toast.jpg", "Notification (detail)",
         ("navigate /library/home", f"NotificationStore.TestDownloadComplete({GAME}) (local test)",
          "crop the bottom-right quarter at 1:1"), kind="toast"),
    Shot("11-caratulas.jpg", "Covers: Original colour, Sepia and NieR palette",
         ("navigate /library/home", "for Color original, Sepia, Paleta NieR: set Carátulas, capture",
          "Carátulas back to its default", "compose the three crops side by side"), kind="covers"),
)


# --------------------------------------------------------------------------- pure parts

def select(only):
    """Shots for `--only` (comma-separated names) in gallery order; all when empty."""
    if not only:
        return list(SHOTS)
    wanted = [n for n in only.split(",") if n.strip()]
    unknown = [n for n in wanted if not any(s.matches(n) for s in SHOTS)]
    if unknown:
        raise ValueError(f"captura desconocida: {', '.join(unknown)} "
                         f"(hay: {', '.join(s.stem for s in SHOTS)})")
    return [s for s in SHOTS if any(s.matches(n) for n in wanted)]


def theme_defaults(theme):
    """{option: default value} from a parsed theme.json."""
    return {name: p["default"] for name, p in theme.get("patches", {}).items()}


def current_values(themes, theme_name="NieR-Automata"):
    """{option: value} of `theme_name` from CSS Loader's get_themes reply."""
    for t in themes or []:
        if t.get("name") == theme_name:
            out = {}
            for p in t.get("patches", []):
                if "value" not in p:
                    raise ValueError(f"get_themes no trae el valor de {p.get('name')!r}")
                out[p["name"]] = p["value"]
            return out
    raise ValueError(f"CSS Loader no lista el tema {theme_name}")


def changes(target, current):
    """[(option, value)] needed to go from `current` to `target` (target order; options the
    theme does not know are left alone)."""
    return [(name, value) for name, value in target.items()
            if name in current and current[name] != value]


def plan_lines(shots):
    """Human-readable steps of a run, for --dry-run."""
    lines = ["preparar:",
             "  leer los valores actuales de las opciones (CSS Loader get_themes)",
             "  poner cada opción en su valor por defecto de theme.json (set_patch_of_theme)",
             "  activar el modo privacidad (privacy_mode.css + nombres tapados) en todas las ventanas",
             "  comprobar que no hay juego en curso"]
    for s in shots:
        lines.append(f"{s.file} — {s.caption}:")
        lines += [f"  {step}" for step in s.steps]
        lines.append("  verificar privacidad, captura 4K (gamescopectl), "
                     f"JPEG {'1920x1000' if s.kind == 'covers' else '1920x1080'} ≤ 1 MiB")
    lines += ["restaurar (siempre, aunque algo falle):",
              "  ocultar el teclado, cerrar menús laterales, menús contextuales y diálogos",
              "  devolver cada opción a su valor original",
              "  quitar el modo privacidad",
              "  navegar a /library/home"]
    return lines


def fit_full(im):
    """A full screen at WIDTH px wide (half of a 4K capture), RGB."""
    from PIL import Image
    im = im.convert("RGB")
    if im.width == WIDTH:
        return im
    h = round(im.height * WIDTH / im.width)
    return im.resize((WIDTH, h), Image.LANCZOS)


def crop_toast(im):
    """The bottom-right quarter of the capture (1:1 at 4K), at WIDTH px wide."""
    w, h = im.size
    return fit_full(im.crop((w // 2, h // 2, w, h)))


def compose_covers(images, labels):
    """Three captures side by side: a bottom-aligned crop of each under a labelled header."""
    from PIL import Image, ImageDraw, ImageFont
    pw, ph = COVER_PANEL
    width = pw * len(images) + COVER_GUTTER * (len(images) - 1)
    out = Image.new("RGB", (width, COVER_HEADER + ph), INK)
    draw = ImageDraw.Draw(out)
    try:
        font = ImageFont.truetype(str(FONT), 34)
    except OSError:
        font = ImageFont.load_default()
    for i, (im, label) in enumerate(zip(images, labels)):
        w, h = im.size
        left, top, cw, bottom = COVER_CROP
        box = (round(w * left), round(h * top), round(w * (left + cw)), round(h * bottom))
        panel = im.convert("RGB").crop(box).resize((pw, ph), Image.LANCZOS)
        x = i * (pw + COVER_GUTTER)
        out.paste(panel, (x, COVER_HEADER))
        tw = draw.textlength(label, font=font)
        sq = 22
        tx = x + (pw - (sq + 14 + tw)) / 2
        cy = COVER_HEADER / 2
        draw.rectangle((tx, cy - sq / 2, tx + sq, cy + sq / 2), fill=PAPER_HI)
        draw.text((tx + sq + 14, cy), label, font=font, fill=PAPER_HI, anchor="lm")
    return out


def encode_jpeg(im, limit=MAX_BYTES, qualities=(88, 85, 82, 78, 74, 70, 65, 60, 55, 50)):
    """JPEG bytes (with the nier-privacy Comment) at the highest quality that fits `limit`."""
    im = im.convert("RGB")
    for q in qualities:
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=q, optimize=True, progressive=True, comment=MARKER)
        data = buf.getvalue()
        if len(data) <= limit:
            return data
    raise ValueError(f"no entra en {limit} bytes ni con calidad {qualities[-1]}")


def load_denylist(path=DENYLIST):
    if not Path(path).is_file():
        return []
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(line)
    return out


def private_terms(names, denylist=()):
    """Strings to cover on screen: unique, at least 3 characters, longest first (so a name
    that contains another is matched whole)."""
    seen, out = set(), []
    for n in list(names) + list(denylist):
        n = (n or "").strip()
        if len(n) >= 3 and n.casefold() not in seen:
            seen.add(n.casefold())
            out.append(n)
    return sorted(out, key=len, reverse=True)


def device_terms(names):
    """Terms for the display's name. Steam stores a longer name than the one Settings and
    Quick access show (they show part of it), so besides the whole name every word of it with
    a letter and at least 3 characters is a term: the shown part is then covered whatever Steam
    trims. A bare number ("65") is not, it would cover unrelated text."""
    out = []
    for name in names:
        name = (name or "").strip()
        if not name:
            continue
        out.append(name)
        out += [w for w in name.split() if len(w) >= 3 and any(c.isalpha() for c in w)]
    return out


def mask(text):
    return f"{text[:1]}*** ({len(text)} car.)"


def run_restore(steps):
    """Run every (label, fn) step even if earlier ones fail; return the failures."""
    errors = []
    for label, fn in steps:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - every step must run
            errors.append(f"{label}: {exc!r}"[:300])
    return errors


# --------------------------------------------------------------------------- live parts

# Names on screen that identify the user: own account and persona, friends' personas and
# nicknames, and the display's name (the TV model, shown in Settings › Display and Quick
# access as "Escala de pantalla: …"). Every source is optional (Steam's internals move); the
# run refuses to start if not even the user's own persona name is found, since then nothing
# could be checked.
NAMES_JS = r"""(() => {
  const out = {self: [], friends: [], device: []};
  const add = (k, v) => { if (typeof v === 'string' && v.trim()) out[k].push(v.trim()); };
  const tryit = f => { try { f(); } catch (e) {} };
  tryit(() => { const u = App.m_CurrentUser; add('self', u.strAccountName);
    add('self', u.strPersonaName); add('self', u.strFriendsDisplayName); });
  tryit(() => { const s = g_FriendsUIApp.FriendStore.self;
    add('self', s.persona.m_strPlayerName); add('self', s.display_name); });
  tryit(() => { for (const f of g_FriendsUIApp.FriendStore.allFriends) {
    add('friends', f.persona && f.persona.m_strPlayerName); add('friends', f.nickname);
    add('friends', f.display_name); } });
  tryit(() => { for (const f of friendStore.allFriends) {
    add('friends', f.persona && f.persona.m_strPlayerName); add('friends', f.display_name); } });
  tryit(() => add('device', settingsStore.m_Settings.strDisplayName));
  tryit(() => add('device', settingsStore.m_ClientSettings.display_name));
  return out;
})()"""

# Marks (data-nier-redact) every element whose own visible text holds a private term; the
# privacy <style> paints those as ink blocks. When the terms cover only part of a longer line
# ("Escala de pantalla: <display name>" is one text node), the node is swapped for three, the
# covered part in its own marked <span>, so only the name gets the ink; UNREDACT_JS puts the
# original node back (the same node object, so React's reference to it stays good). Returns
# how many were marked.
# Where a term occurs in a lowercased text, as [start, end] pairs. A term under 5 characters
# counts only as a whole word: a friend called "Medi" is a name on screen, the "medi" inside
# "Multimedia" is not. Longer terms count anywhere (a name glued to other text stays covered).
TERM_HITS_JS = r"""
  const WORD = /[\p{L}\p{N}]/u;
  const hits = (s, x) => { const out = [];
    for (let i = s.indexOf(x); i >= 0; i = s.indexOf(x, i + 1)) {
      const j = i + x.length;
      if (x.length < 5 && ((i > 0 && WORD.test(s[i - 1])) || (j < s.length && WORD.test(s[j])))) continue;
      out.push([i, j]);
    }
    return out; };
"""

REDACT_JS = r"""((terms) => {
  const T = terms.map(t => t.toLowerCase());""" + TERM_HITS_JS + r"""
  const splits = window.__nierSplits || (window.__nierSplits = []);
  let n = 0;
  const nodes = [];
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let t = w.nextNode(); t; t = w.nextNode()) nodes.push(t);
  for (const t of nodes) {
    const raw = t.nodeValue || '', s = raw.toLowerCase();
    if (!s.trim() || !T.some(x => hits(s, x).length)) continue;
    const el = t.parentElement;
    if (!el || el.closest('[data-nier-redact]')) continue;
    let a = Infinity, b = -1;
    for (const x of T)
      for (const [i, j] of hits(s, x)) { a = Math.min(a, i); b = Math.max(b, j); }
    if (b - a >= 0.6 * s.trim().length) { el.setAttribute('data-nier-redact', ''); n++; continue; }
    const mid = document.createElement('span');
    mid.setAttribute('data-nier-redact', '');
    mid.textContent = raw.slice(a, b);
    const parts = [document.createTextNode(raw.slice(0, a)), mid, document.createTextNode(raw.slice(b))];
    t.replaceWith(...parts);
    splits.push({orig: t, parts});
    n++;
  }
  return n;
})(%s)"""

# Undoes REDACT_JS: the split text nodes back first, then the marks.
UNREDACT_JS = r"""(() => {
  for (const r of (window.__nierSplits || []).reverse()) {
    const first = r.parts[0];
    if (first.parentNode) { first.parentNode.insertBefore(r.orig, first); r.parts.forEach(p => p.remove()); }
  }
  delete window.__nierSplits;
  document.getElementById('nier-privacy')?.remove();
  for (const e of document.querySelectorAll('[data-nier-redact]')) e.removeAttribute('data-nier-redact');
  return 1;
})()"""

# What would still leak: visible text with a private term outside a redacted element or still
# painted inside one (a colour that beat the ink rule), and visible avatar images not replaced
# by the ink square.
LEAKS_JS = r"""((terms) => {
  const T = terms.map(t => t.toLowerCase());""" + TERM_HITS_JS + r"""
  const shown = e => { const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && r.bottom > 0 && r.right > 0 && r.top < innerHeight &&
      r.left < innerWidth && e.checkVisibility({opacityProperty: true, visibilityProperty: true}); };
  const out = [];
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let t = w.nextNode(); t; t = w.nextNode()) {
    const s = (t.nodeValue || '').toLowerCase();
    const el = t.parentElement;
    if (!el || !shown(el)) continue;
    const i = T.findIndex(x => hits(s, x).length);
    if (i < 0) continue;
    if (!el.closest('[data-nier-redact]')) { out.push({kind: 'texto', term: i}); continue; }
    const c = getComputedStyle(el), clear = v => /^rgba\(.*,\s*0\)$/.test(v) || v === 'transparent';
    if (!clear(c.webkitTextFillColor) || !clear(c.color)) out.push({kind: 'bajo la tinta', term: i});
  }
  const av = /avatar|\/community_assets\/images\/items\//i;
  for (const img of document.images) {
    if (!av.test(img.currentSrc || img.src || '') || !shown(img)) continue;
    if (!getComputedStyle(img).content.includes('data:image/svg')) out.push({kind: 'avatar', src: (img.src || '').slice(0, 60)});
  }
  for (const v of document.querySelectorAll('video')) {
    if (av.test(v.src + ' ' + (v.poster || '')) && shown(v)) out.push({kind: 'avatar animado'});
  }
  for (const e of document.body.querySelectorAll('*')) {
    const bg = getComputedStyle(e).backgroundImage;
    if (bg && bg !== 'none' && av.test(bg) && shown(e)) out.push({kind: 'avatar de fondo'});
  }
  return out;
})(%s)"""

# Two :not(#id) give the rule the specificity of two ids: a theme rule with `color: …
# !important` and a few classes (a friend's name on the game page's activity) used to win over
# a plain [data-nier-redact] and leave the name legible on the ink.
REDACT_CSS = """
[data-nier-redact]:not(#nier-a):not(#nier-b), [data-nier-redact]:not(#nier-a):not(#nier-b) * {
  color: transparent !important;
  -webkit-text-fill-color: transparent !important;
  text-shadow: none !important;
}
[data-nier-redact]:not(#nier-a):not(#nier-b) { background: #4e4b42 !important; }
"""

RUNNING_JS = "SteamUIStore.RunningApps.map(a => a.appid)"
KBD_JS = "SteamUIStore.ActiveWindowInstance.m_VirtualKeyboardManager.%s()"
MENU_SEL = ".contextMenuItem"
FOCUSED_IMG_JS = "!!document.querySelector('.gpfocus img')"  # a focused capsule
# the game page's tabs (ACTIVIDAD ... INFORMACIÓN DEL JUEGO): click one, read the selected one
TAB_CLICK_JS = ("(() => { const t = [...document.querySelectorAll('[role=tab]')]"
                ".find(e => e.innerText.trim().toUpperCase() === %s); if (t) t.click(); return !!t; })()")
TAB_SELECTED_JS = ("(document.querySelector('[role=tab][aria-selected=true]') || {})"
                   ".innerText?.trim().toUpperCase() || ''")
# a not-installed game another PC can stream shows a "Consejo: Puedes jugar este juego de forma
# remota..." tip for a few seconds, in Steam's blue
REMOTE_TIP_JS = ("[...document.querySelectorAll('*')].some(e => !e.childElementCount"
                 " && /^Consejo:/.test(e.textContent.trim()))")
# the keyboard's trackpad cursors: two blue dots Steam adds when a pad comes or goes while the
# keyboard is open (the keys themselves draw no circles)
KBD_CURSORS_JS = "document.querySelectorAll('.Layout_qwerty svg circle').length"
# finite animations and transitions still running (route changes zoom the page in, and a heavy
# cover filter can slow that down); endless ones (glitch, spinners) do not count
BUSY_JS = r"""document.getAnimations().filter(a => a.playState === 'running'
  && (a.effect?.getComputedTiming?.().iterations ?? 1) !== Infinity).length"""
# any visible text in the notifications window (e.g. "Control desconectado" after the pad)
TOAST_TEXT_JS = r"""[...document.querySelectorAll('body *')].some(e => !e.childElementCount
  && (e.textContent || '').trim() && e.getBoundingClientRect().height > 0)"""
# where the toast's first visible text sits: its slide-in has ended once this holds still
TOAST_BOX_JS = r"""(() => { const e = [...document.querySelectorAll('body *')].find(e =>
  !e.childElementCount && (e.textContent || '').trim() && e.getBoundingClientRect().height > 0);
  if (!e) return null; const r = e.getBoundingClientRect();
  return [r.left, r.top, r.width, r.height].map(v => Math.round(v)); })()"""
QAM_QUICK_SETTINGS = 4   # DFL.Navigation.OpenQuickAccessMenu tab of Quick settings


class GameRunning(RuntimeError):
    pass


class PrivacyLeak(RuntimeError):
    pass


class Gallery:
    SETTLE = 1.2

    def __init__(self, out=OUT_DIR, work=None, log=print):
        from . import steam
        from .cdp import Page
        self.steam = steam
        self.out = Path(out)
        self.work = Path(work or tempfile.mkdtemp(prefix="nier-gallery-"))
        self.log = log
        self.bp = steam.page(steam.BP)
        self.sh = steam.page(steam.SHARED)
        self.qam = steam.page(steam.QAM)
        self.mm = steam.page(steam.MAINMENU)
        self.toasts = Page("^notificationtoasts_uid2$")
        self.original = None
        self.terms = []
        self.privacy_css = (Path(__file__).with_name("privacy_mode.css")
                            .read_text(encoding="utf-8")) + REDACT_CSS
        self.written, self.failed = [], []
        self.keyed = True  # the help strip may still show keyboard glyphs from earlier

    # ---- guards and low level
    def running(self):
        return self.sh.eval(RUNNING_JS) or []

    def key(self, pg, name, wait=0.5):
        """A keyboard key, only when no game is running."""
        if self.running():
            raise GameRunning("hay un juego en curso: no se envían teclas")
        pg.key(name)
        self.keyed = True
        time.sleep(wait)

    def default_glyphs(self):
        """Keys switch the help strip to keyboard glyphs (Mayús + Tab, Entrar, Esc). Plugging
        a virtual pad in and out, with no input, puts back Steam's default ones (STEAM, A, B),
        the ones a TV with a controller shows, without moving the focus."""
        if not self.keyed:
            return
        with self.steam.virtual_gamepad(first_input=None):
            time.sleep(0.5)
        time.sleep(1.0)
        self.wait_no_toast()
        self.keyed = False

    def wait_still(self, pg, timeout=10):
        """Until the page has no finite animation running, on two reads in a row."""
        quiet, end = 0, time.time() + timeout
        while quiet < 2 and time.time() < end:
            quiet = quiet + 1 if not pg.eval(BUSY_JS) else 0
            time.sleep(0.25)

    def toast_shown(self):
        with contextlib.suppress(Exception):
            return bool(self.toasts.eval(TOAST_TEXT_JS))
        return False

    def wait_no_toast(self, appear=10, timeout=30):
        """Steam announces the pad leaving ("Control desconectado") about 6 s later and keeps
        the toast up for a while: wait for it to show, then to go."""
        end = time.time() + appear
        while time.time() < end and not self.toast_shown():
            time.sleep(0.4)
        end = time.time() + timeout
        while time.time() < end and self.toast_shown():
            time.sleep(0.4)

    def wait_toasts_gone(self, timeout=30):
        """Until no toast is up (one left over would land in an ordinary capture)."""
        end = time.time() + timeout
        while self.toast_shown() and time.time() < end:
            time.sleep(0.4)

    def wait_toasts_quiet(self, quiet=8.0, timeout=60):
        """Until no toast has been up for `quiet` seconds. The pad that puts back Steam's glyphs
        announces itself twice: "Control conectado", then "Control desconectado" about 6 s
        after it leaves, so one toast coming and going is not the end of them."""
        end = time.time() + timeout
        last = time.time()
        while True:
            now = time.time()
            if now >= end:
                return
            if self.toast_shown():
                last = now
            elif now - last >= quiet:
                return
            time.sleep(0.4)

    def toast_is_test(self):
        """Whether the toast up names the test notification's game."""
        name = self.sh.eval(f"appStore.GetAppOverviewByAppID({GAME})?.display_name ?? ''") or ""
        text = self.toasts.eval("document.body.innerText") or ""
        return bool(name) and name.casefold() in text.casefold()

    def wait_toast_shown(self, timeout=10):
        end = time.time() + timeout
        while not self.toast_shown() and time.time() < end:
            time.sleep(0.25)

    def wait_toast_settled(self, timeout=3):
        """Until the toast's box reads the same twice (its slide-in has ended). Not wait_still:
        a toast runs a finite animation for as long as it is up, so waiting for no animation
        waits until it is gone."""
        prev, end = None, time.time() + timeout
        while time.time() < end:
            box = self.toasts.eval(TOAST_BOX_JS)
            if box and box == prev:
                return
            prev = box
            time.sleep(0.15)

    def go(self, path, wait=2.0):
        self.steam.close_side_menus()
        time.sleep(0.3)
        self.steam.navigate(path)
        time.sleep(wait)

    def menu_open(self, pg):
        return pg.eval(f"document.querySelectorAll({json.dumps(MENU_SEL)}).length") or 0

    def focus_text(self, pg):
        return pg.eval("(document.querySelector('.gpfocus')?.innerText || '').trim()") or ""

    # ---- options
    def read_values(self):
        return current_values(self.steam.css_loader("get_themes"), self.steam.THEME_NAME)

    def set_values(self, target):
        for name, value in changes(target, self.read_values()):
            self.steam._set_patch(name, value)

    def set_value(self, name, value):
        self.steam._set_patch(name, value)
        time.sleep(0.7)

    # ---- privacy
    def pages(self):
        return [self.bp, self.qam, self.mm, self.toasts]

    def load_terms(self):
        found = self.sh.eval(NAMES_JS) or {}
        if not found.get("self"):
            raise PrivacyLeak("no se pudo leer el nombre de la cuenta: no habría cómo verificar "
                              "que no aparece en las capturas")
        device = device_terms(found.get("device", []))
        self.terms = private_terms(found["self"] + found.get("friends", []) + device,
                                   load_denylist())
        self.log(f"  modo privacidad: {len(self.terms)} nombres a tapar "
                 f"({len(found['self'])} propios, {len(found.get('friends', []))} de amigos, "
                 f"{len(device)} de la pantalla)")

    def privacy_on(self):
        css = json.dumps(self.privacy_css)
        js = ("(() => { let s = document.getElementById('nier-privacy');"
              " if (!s) { s = document.createElement('style'); s.id = 'nier-privacy';"
              " document.head.appendChild(s); }"
              f" s.textContent = {css};"
              f" return {REDACT_JS % json.dumps(self.terms)}; }})()")
        for pg in self.pages():
            with contextlib.suppress(Exception):  # a window may not exist yet (toasts)
                pg.eval(js)

    def privacy_off(self):
        errors = []
        for pg in self.pages():
            try:
                pg.eval(UNREDACT_JS)
            except Exception as exc:  # noqa: BLE001
                if pg is not self.toasts:
                    errors.append(repr(exc))
        if errors:
            raise RuntimeError("; ".join(errors))

    def check_privacy(self, pages):
        """Re-apply privacy mode and fail if anything private is still visible in `pages`."""
        self.privacy_on()
        time.sleep(0.3)
        leaks = []
        for name, pg in pages:
            for leak in pg.eval(LEAKS_JS % json.dumps(self.terms)) or []:
                if leak["kind"] == "texto":
                    leaks.append(f"{name}: nombre visible {mask(self.terms[leak['term']])}")
                elif leak["kind"] == "bajo la tinta":
                    leaks.append(f"{name}: nombre legible bajo la tinta "
                                 f"{mask(self.terms[leak['term']])}")
                else:
                    leaks.append(f"{name}: {leak['kind']}")
        if leaks:
            raise PrivacyLeak("; ".join(leaks))

    # ---- capture
    def capture(self, tag, pages=None, toast=False):
        """Privacy check, then a 4K gamescope screenshot; returns the PIL image. Waits until
        no toast is up, unless `toast` (the notification slot)."""
        from PIL import Image
        self.default_glyphs()
        if not toast:
            self.wait_toasts_gone()
        self.wait_still(self.bp)
        time.sleep(self.SETTLE)
        self.check_privacy(pages or [("Big Picture", self.bp)])
        png = self.work / f"{tag}.png"
        png.unlink(missing_ok=True)
        self.steam.gamescope_shot(png)
        im = Image.open(png)
        im.load()
        return im

    def write(self, shot, im):
        data = encode_jpeg(im)
        self.out.mkdir(parents=True, exist_ok=True)
        tmp = self.out / (shot.file + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, self.out / shot.file)
        self.written.append(shot.file)
        self.log(f"  escrita {shot.file} ({im.width}x{im.height}, {len(data) // 1024} KiB)")

    # ---- surfaces
    def s_inicio(self):
        self.go("/library/home")
        return fit_full(self.capture("inicio"))

    def s_biblioteca(self):
        self.go("/library", 2.5)
        return fit_full(self.capture("biblioteca"))

    def s_juego(self):
        self.go(f"/library/app/{PAGE_GAME}", 3.0)
        if not self.bp.eval(TAB_CLICK_JS % json.dumps(PAGE_TAB)):
            raise RuntimeError(f"no está la pestaña «{PAGE_TAB}» en la página del juego")
        self.steam.wait_for(self.bp, f"({TAB_SELECTED_JS}) === {json.dumps(PAGE_TAB)}", timeout=6)
        end = time.time() + 15
        while self.bp.eval(REMOTE_TIP_JS):
            if time.time() >= end:
                raise RuntimeError("el consejo de juego remoto no se fue de la página del juego")
            time.sleep(0.5)
        return fit_full(self.capture("juego"))

    def s_menu(self):
        self.go("/library/home")
        for attempt in range(3):  # the open can be swallowed while the page is still settling
            self.steam.open_main_menu()
            try:
                self.steam.wait_for(self.mm, "!!document.querySelector('.gpfocus')", timeout=6)
                break
            except TimeoutError:
                if attempt == 2:
                    raise
                self.steam.close_side_menus()
                time.sleep(1.0)
        time.sleep(0.8)
        return fit_full(self.capture("menu", [("Big Picture", self.bp), ("menú principal", self.mm)]))

    def s_configuracion(self):
        self.go("/settings/display", 2.5)
        self.key(self.bp, "right")
        self.key(self.bp, "down")
        return fit_full(self.capture("configuracion"))

    def s_acceso_rapido(self):
        self.go("/library/home")
        self.sh.eval(f"DFL.Navigation.OpenQuickAccessMenu({QAM_QUICK_SETTINGS})")
        time.sleep(1.5)
        if "CONFIGURACIONES RÁPIDAS" not in (self.qam.eval("document.body.innerText") or "").upper():
            # Decky can keep the last tab: walk the rail to the third entry
            self.steam.wait_for(self.qam, "!!document.querySelector('.gpfocus')")
            for _ in range(8):
                self.key(self.qam, "up", 0.2)
            for _ in range(2):
                self.key(self.qam, "down", 0.3)
            time.sleep(0.8)
        return fit_full(self.capture("acceso-rapido", [("Big Picture", self.bp), ("acceso rápido", self.qam)]))

    def s_menu_contextual(self):
        self.go("/library/home")
        # the home opens with nothing focused: Up usually lands on the first capsule, but
        # right after a restart it lands on the header search box, and then Down does
        for k in ("up", "down"):
            if self.bp.eval(FOCUSED_IMG_JS):
                break
            self.key(self.bp, k, 1.0)
        if not self.bp.eval(FOCUSED_IMG_JS):
            raise RuntimeError("no se pudo enfocar una carátula del inicio")
        for _ in range(3):  # F9 can be swallowed while the home is still settling
            self.key(self.bp, "f9", 1.2)
            if self.menu_open(self.bp):
                break
        if not self.menu_open(self.bp):
            raise RuntimeError("el menú contextual no se abrió")
        return fit_full(self.capture("menu-contextual"))

    def s_propiedades(self):
        self.go(f"/library/app/{GAME}", 3.0)
        self.bp.eval("document.querySelector('[aria-label=\"Administrar\"]')?.click()")
        time.sleep(1.0)
        if not self.menu_open(self.bp):
            raise RuntimeError("no se abrió el menú Administrar")
        items = self.bp.eval(f"[...document.querySelectorAll({json.dumps(MENU_SEL)})].length") or 0
        for _ in range(items + 1):
            if self.focus_text(self.bp).startswith("Propiedades"):
                break
            self.key(self.bp, "down", 0.3)
        if not self.focus_text(self.bp).startswith("Propiedades"):
            raise RuntimeError("no se encontró «Propiedades…» en el menú Administrar")
        self.key(self.bp, "enter", 2.5)
        return fit_full(self.capture("propiedades"))

    def s_teclado(self):
        self.go("/search", 2.0)
        # the pad that puts back Steam's glyphs leaves two trackpad cursors on an open keyboard:
        # plug it in and out before the keyboard opens, and type nothing after
        self.default_glyphs()
        self.bp.eval("document.querySelector('input')?.focus()")
        self.sh.eval(KBD_JS % "SetVirtualKeyboardVisible")
        time.sleep(1.5)
        if self.bp.eval(KBD_CURSORS_JS):
            raise RuntimeError("el teclado en pantalla muestra los cursores del trackpad")
        return fit_full(self.capture("teclado"))

    def s_toast(self):
        self.go("/library/home")
        # the pad that puts back Steam's glyphs makes its own toasts ("Control conectado", and
        # "desconectado" ~6 s later): let them all come and go before the test notification
        self.default_glyphs()
        self.wait_toasts_quiet()
        self.sh.eval(f"Promise.resolve(NotificationStore.TestDownloadComplete({GAME})).then(() => 1)",
                     await_promise=True)
        self.wait_toast_shown()
        self.wait_toast_settled()  # its slide-in has ended (it stays up ~6.7 s)
        if not self.toast_is_test():
            raise RuntimeError("el aviso en pantalla no es el de prueba")
        self.privacy_on()  # the toasts window may have just been created
        im = self.capture("toast", [("Big Picture", self.bp), ("notificaciones", self.toasts)],
                          toast=True)
        return crop_toast(im)

    def s_caratulas(self):
        name = "Carátulas"
        default = theme_defaults(json.loads(THEME_JSON.read_text(encoding="utf-8")))[name]
        images = []
        try:
            for value, _ in COVER_MODES:
                self.set_value(name, value)
                self.go("/library", 1.0)  # leave and come back: the home reopens unfocused
                self.go("/library/home", 2.5)
                images.append(self.capture(f"caratulas-{value}"))
        finally:
            self.set_value(name, default)
        return compose_covers(images, [label for _, label in COVER_MODES])

    def surface(self, shot):
        return getattr(self, "s_" + shot.stem.partition("-")[2].replace("-", "_"))

    # ---- run
    def prepare(self):
        if self.running():
            raise GameRunning("hay un juego en curso: cerrarlo antes de regenerar la galería")
        self.original = self.read_values()
        self.log(f"  opciones del usuario guardadas ({len(self.original)})")
        defaults = theme_defaults(json.loads(THEME_JSON.read_text(encoding="utf-8")))
        self.set_values(defaults)
        self.load_terms()
        self.privacy_on()

    def close_ui(self):
        with contextlib.suppress(Exception):
            self.sh.eval(KBD_JS % "SetVirtualKeyboardHidden")
        self.steam.close_side_menus()
        time.sleep(0.4)
        on_properties = "properties" in (self.sh.eval(
            "SteamUIStore.ActiveWindowInstance.m_locationPathname") or "")
        for _ in range(3):
            if not (self.menu_open(self.bp) or on_properties) or self.running():
                break
            self.key(self.bp, "esc", 0.6)
            on_properties = False

    def restore(self):
        steps = [("cerrar teclado, menús y diálogos", self.close_ui)]
        if self.original is not None:
            steps.append(("devolver las opciones del usuario", lambda: self.set_values(self.original)))
        steps += [("quitar el modo privacidad", self.privacy_off),
                  ("ir a /library/home", lambda: self.steam.navigate("/library/home"))]
        errors = run_restore(steps)
        if self.original is not None and not errors:
            left = changes(self.original, self.read_values())
            if left:
                errors.append(f"opciones sin restaurar: {[n for n, _ in left]}")
        return errors

    def run(self, shots):
        restore_errors = []
        try:
            self.log("== preparar")
            self.prepare()
            for shot in shots:
                self.log(f"== {shot.file}")
                try:
                    self.write(shot, self.surface(shot)())
                except GameRunning:
                    raise
                except Exception as exc:  # one broken surface must not stop the rest
                    self.failed.append(f"{shot.file}: {exc!r}"[:300])
                    self.log(f"  FALLÓ {shot.file}: {exc!r}"[:300])
                finally:
                    with contextlib.suppress(Exception):
                        self.close_ui()
        except Exception as exc:  # noqa: BLE001
            self.failed.append(f"preparación: {exc!r}"[:300])
            self.log(f"  FALLÓ: {exc!r}"[:300])
        finally:
            self.log("== restaurar")
            restore_errors = self.restore()
            for e in restore_errors:
                self.log(f"  ERROR al restaurar: {e}")
            shutil.rmtree(self.work, ignore_errors=True)
        self.log(f"escritas {len(self.written)}, fallidas {len(self.failed)}, "
                 f"errores de restauración {len(restore_errors)}")
        return 0 if not self.failed and not restore_errors else 1


def parse_args(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m shared.dev.tools.gallery",
                                 description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="lista los pasos sin tocar Steam")
    ap.add_argument("--only", metavar="NAME[,NAME]", help="solo estas capturas (10-toast, 10 o toast)")
    ap.add_argument("--out", default=str(OUT_DIR), help="carpeta de salida (por defecto screenshots/)")
    return ap.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        shots = select(args.only)
    except ValueError as exc:
        print(f"gallery: {exc}", file=sys.stderr)
        return 2
    if args.dry_run:
        print("\n".join(plan_lines(shots)))
        return 0
    return Gallery(out=args.out).run(shots)


if __name__ == "__main__":
    sys.exit(main())
