"""The theme's contract, checked on any surface, and the shared navigation of the whole-theme
live suite (shared/tests/live/test_theme_*.py).

One call, `ThemeCase.check_surface(page, name, ...)`, takes a scale-1 CDP screenshot of the
window into the artifacts folder (.shots/live/<fecha>/, gitignored, privacy mode on) and asserts:

- no visible element painted Steam blue or navy (background, text, border), outside images
  and CSS filters (the theme tints glyphs and art that way);
- the screenshot itself has (almost) no blue pixels outside images (catches gradients and
  SVG backgrounds the computed styles do not show) and enough paper;
- every visible text uses the theme's typeface;
- no label is cut vertically (a taller face in a box Steam sized for Motiva Sans);
- optionally: the page carries the Cuadrícula grid, the focus is the ink bar with cream text.

Navigation helpers never press keys while a game runs: in game the input goes through the
virtual pad (shared/dev/tools/gamepad.py) or Steam's own APIs."""
import datetime
import json
import os
import re
import time
import unittest
from pathlib import Path

from shared.dev.tools import names, steam
from shared.tests.helpers import REPO, SHARED
from shared.tests.live.base import pixel_stats  # noqa: F401  (re-exported)
from shared.tests.live.test_screens import ScreenCase

ISAAC = 250900          # The Binding of Isaac: Rebirth, the game the in-game tests launch
INK = "#4a4740"
PAPER_HI = "#ece6d2"

OUT = Path(os.environ.get("NIER_LIVE_OUT") or
           REPO / ".shots" / "live" / datetime.datetime.now().strftime("%Y-%m-%d"))

# windows the privacy style goes into (avatars become ink squares)
PRIVACY_PAGES = (steam.BP, steam.QAM, steam.MAINMENU, "notificationtoasts_uid2")

CONTRACT_JS = r"""(() => {
  const root = getComputedStyle(document.documentElement);
  const out = {blue: [], font: [], clipV: [], clipH: [], faint: [], images: [], nierFont: '', texts: 0};
  const paper = root.getPropertyValue('--nier-paper').trim();
  out.nierFont = root.getPropertyValue('--nier-font').trim().replace(/["']/g, '');
  const rgba = s => { const m = (s || '').match(/rgba?\(([\d.]+),? ([\d.]+),? ([\d.]+)(?:,? \/?\s*([\d.]+))?\)/);
    return m ? [+m[1], +m[2], +m[3], m[4] === undefined ? 1 : +m[4]] : null; };
  const blue = s => { const c = rgba(s); if (!c || c[3] < 0.25) return false;
    const [r, g, b] = c, mx = Math.max(r, g, b), mn = Math.min(r, g, b);
    if (mx - mn < 10 || mx < 8) return false;
    let h; if (mx === r) h = ((g - b) / (mx - mn)) % 6; else if (mx === g) h = (b - r) / (mx - mn) + 2;
    else h = (r - g) / (mx - mn) + 4; h = (h * 60 + 360) % 360;
    return h >= 185 && h <= 255; };
  const filterMemo = new Map();
  const filtered = e => { if (!e || e === document.body) return false;
    if (filterMemo.has(e)) return filterMemo.get(e);
    const v = getComputedStyle(e).filter !== 'none' || filtered(e.parentElement);
    filterMemo.set(e, v); return v; };
  // WCAG contrast of the text against the first opaque background up the tree (the page's
  // paper when there is none): pale Steam text left on the paper reads as nothing on a TV
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  // (translucent backgrounds on the way are blended over it, as the screen shows them)
  const under = e => { const stack = [];
    let base = /^#[0-9a-f]{6}$/i.test(paper) ? hex(paper) : [210, 204, 181];
    for (let x = e; x && x !== document.documentElement; x = x.parentElement) {
      const c = rgba(getComputedStyle(x).backgroundColor);
      if (!c || c[3] === 0) continue;
      if (c[3] >= 0.9) { base = c; break; }
      stack.push(c); }
    for (const c of stack.reverse()) base = base.map((v, i) => v * (1 - c[3]) + c[i] * c[3]);
    return base; };
  const contrast = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const name = e => (typeof e.className === 'string' && e.className ? e.className : e.tagName).slice(0, 70);
  const W = innerWidth, H = innerHeight;
  // on top at some point of its visible box (not hidden under the guards, the help strip
  // or a modal): the only offenders that count
  const shown = (e, r) => { const x0 = Math.max(r.left, 0), x1 = Math.min(r.right, W),
                                   y0 = Math.max(r.top, 0), y1 = Math.min(r.bottom, H);
    for (const [fx, fy] of [[0.5, 0.5], [0.2, 0.5], [0.8, 0.5], [0.5, 0.2], [0.5, 0.8]]) {
      const hit = document.elementFromPoint(x0 + (x1 - x0) * fx, y0 + (y1 - y0) * fy);
      if (hit && (hit === e || e.contains(hit) || hit.contains(e))) return true; }
    return false; };
  for (const e of document.body.querySelectorAll('*')) {
    if (e.closest('svg') && e.tagName.toLowerCase() !== 'svg') continue;
    const r = e.getBoundingClientRect();
    if (r.width < 2 || r.height < 2 || r.bottom <= 0 || r.right <= 0 || r.top >= H || r.left >= W) continue;
    if (!e.checkVisibility({opacityProperty: true, visibilityProperty: true})) continue;
    const cs = getComputedStyle(e);
    const tag = e.tagName.toLowerCase();
    const box = [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)];
    const bgUrl = cs.backgroundImage.includes('url(') && !cs.backgroundImage.includes('themes_custom') &&
                  !cs.backgroundImage.includes('data:image/svg');
    if (['img', 'video', 'canvas', 'iframe'].includes(tag) || bgUrl) { out.images.push(box); continue; }
    if (tag === 'input' && /^(radio|checkbox|range)$/.test(e.type) && cs.appearance !== 'none' &&
        cs.accentColor === 'auto' && shown(e, r))
      out.blue.push(`control nativo con el acento azul de Chromium ${name(e)}`);
    if (filtered(e)) continue;
    const field = tag === 'input' && /^(text|search|)$/.test(e.type) && e.value.trim();
    const ownText = field || [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    const where = `${name(e)} ${Math.round(r.width)}x${Math.round(r.height)}`;
    if (blue(cs.backgroundColor)) shown(e, r) && out.blue.push(`fondo ${cs.backgroundColor} ${where}`);
    if (ownText && blue(cs.color) && shown(e, r)) out.blue.push(`texto ${cs.color} ${where}`);
    for (const s of ['Top', 'Right', 'Bottom', 'Left'])
      if (cs['border' + s + 'Style'] !== 'none' && parseFloat(cs['border' + s + 'Width']) >= 1 &&
          blue(cs['border' + s + 'Color']) && shown(e, r)) { out.blue.push(`borde ${cs['border' + s + 'Color']} ${where}`); break; }
    if (tag === 'svg') {  // what is painted is the shapes' fill, not the svg element's
      const shape = [...e.querySelectorAll('path, circle, rect, polygon, ellipse')]
        .find(p => blue(getComputedStyle(p).fill));
      if (shape && shown(e, r)) out.blue.push(`relleno ${getComputedStyle(shape).fill} ${where}`);
    }
    if (!ownText) continue;
    out.texts++;
    const text = (field ? e.value : [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('')).trim().slice(0, 30);
    const first = cs.fontFamily.split(',')[0].trim().replace(/["']/g, '');
    if (first !== out.nierFont && shown(e, r)) out.font.push(`${first} «${text}» ${name(e)}`);
    const fg = rgba(cs.color);
    if (fg && fg[3] > 0.5 && parseFloat(cs.opacity) > 0.5) {
      const k = contrast(fg, under(e));
      if (k < 2.2 && shown(e, r)) out.faint.push(`«${text}» ${cs.color} ${k.toFixed(2)}:1 ${name(e)}`);
    }
    if (cs.overflowY !== 'visible' && e.clientHeight > 0 && e.scrollHeight > e.clientHeight + 2 &&
        parseFloat(cs.lineHeight || 0) > e.clientHeight - 1)
      out.clipV.push(`«${text}» ${e.scrollHeight}>${e.clientHeight} ${name(e)}`);
    if (cs.overflowX !== 'visible' && e.scrollWidth > e.clientWidth + 2 && cs.textOverflow !== 'ellipsis')
      out.clipH.push(`«${text}» ${e.scrollWidth}>${e.clientWidth} ${name(e)}`);
  }
  return out;
})()"""

# Is the Cuadrícula grid painted on the page? Any element (or pseudo-element) whose
# background has both grid layers, as wide as a third of the window.
GRID_JS = r"""(() => {
  const big = e => { const r = e.getBoundingClientRect(); return r.width >= innerWidth / 3 && r.height >= 40; };
  // Chromium drops the default 180deg from the computed rows layer
  const has = s => s.includes('repeating-linear-gradient(90deg') &&
                   /repeating-linear-gradient\((rgba|transparent|180deg)/.test(s);
  for (const e of document.querySelectorAll('*'))
    for (const p of [null, '::before', '::after'])
      if (has(getComputedStyle(e, p).backgroundImage) && big(e))
        return (typeof e.className === 'string' ? e.className : e.tagName).slice(0, 60) + (p || '');
  return null;
})()"""

FOCUS_JS = r"""((rowSel) => {
  const f = document.querySelector('.gpfocus');
  if (!f) return null;
  const row = (rowSel && f.closest(rowSel)) || f;
  const cs = getComputedStyle(row), r = row.getBoundingClientRect();
  return {bg: cs.backgroundColor, color: cs.color, text: (row.innerText || '').trim().slice(0, 40),
          visible: r.width > 0 && r.height > 0 && row.checkVisibility()};
})(%s)"""

BLUE_ALLOW = ()     # (substring of the offender line, reason): none so far


def slug(text):
    t = re.sub(r"[^a-z0-9áéíóúñü]+", "-", text.lower()).strip("-")
    return t[:60] or "x"


def _close(rgb_str, hex_color, tol):
    m = re.match(r"rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)", rgb_str or "")
    if not m:
        return False
    h = hex_color.lstrip("#")
    return all(abs(int(a) - int(h[i:i + 2], 16)) <= tol for a, i in zip(m.groups(), (0, 2, 4)))


def inject_privacy():
    css = (SHARED / "dev" / "tools" / "privacy_mode.css").read_text(encoding="utf-8")
    js = ("(() => { let s = document.getElementById('nier-privacy');"
          " if (!s) { s = document.createElement('style'); s.id = 'nier-privacy';"
          " document.head.appendChild(s); }"
          f" s.textContent = {json.dumps(css)}; return 1; }})()")
    for title in PRIVACY_PAGES:
        try:
            steam.page(title).eval(js)
        except Exception:
            pass


def inspect(page, shot_name, *, focus=None, focus_row=None, grid=True, paper=0.25,
            fonts=True, clip=True, settle=0.8, extra_images=()):
    """Scale-1 screenshot of `page` into OUT and the contract checked on it. `focus`: None
    (not checked), 'bar' (ink bar, cream text) or 'any' (something visible holds the focus).
    Returns the collected data with `problems` (empty when the surface keeps the contract)."""
    OUT.mkdir(parents=True, exist_ok=True)
    time.sleep(settle)
    data = page.eval(CONTRACT_JS)
    size = page.eval("[innerWidth, innerHeight]")
    png = OUT / f"{shot_name}.png"
    page.screenshot(str(png))
    stats = pixel_stats(png, data["images"] + list(extra_images), size)
    data["pixels"] = stats
    data["shot"] = str(png)
    problems = []
    blue = [b for b in data["blue"] if not any(a in b for a, _ in BLUE_ALLOW)]
    if blue:
        problems.append(f"azul de Steam visible: {blue[:8]}")
    if stats["blue"] > 0.004:
        problems.append(f"píxeles azules fuera de imágenes: {stats['blue']:.2%}")
    if paper and stats["paper"] < paper:
        problems.append(f"poco papel en pantalla: {stats['paper']:.1%} < {paper:.0%}")
    if fonts and data["font"]:
        problems.append(f"texto fuera de la tipografía del tema ({data['nierFont']}): {data['font'][:6]}")
    if data["faint"]:
        problems.append(f"texto sin contraste con su fondo: {data['faint'][:6]}")
    if clip and data["clipV"]:
        problems.append(f"texto cortado en vertical: {data['clipV'][:6]}")
    if grid and not page.eval(GRID_JS):
        problems.append("la página no lleva la cuadrícula")
    if focus:
        sel = json.dumps(names.selector(focus_row)) if focus_row else "null"
        f = page.eval(FOCUS_JS % sel)
        if not f or not f["visible"]:
            problems.append("ningún elemento visible con el foco")
        elif focus == "bar" and not (_close(f["bg"], INK, 10) and _close(f["color"], PAPER_HI, 10)):
            problems.append(f"foco sin barra de tinta y texto crema: {f}")
    data["problems"] = problems
    return data


class ThemeCase(ScreenCase):
    """A whole-theme surface test: privacy style on, state restored after every test."""

    @classmethod
    def tearDownClass(cls):
        for title in PRIVACY_PAGES:
            try:
                steam.page(title).eval("document.getElementById('nier-privacy')?.remove(); 1")
            except Exception:
                pass

    def privacy(self):
        inject_privacy()

    # ---------------------------------------------------------------- the contract
    def check_surface(self, page, name, **kw):
        """Screenshot + contract (see `inspect`); fails with every problem found."""
        self.privacy()
        data = inspect(page, f"{slug(type(self).__name__)}--{slug(name)}", **kw)
        if data["problems"]:
            self.fail(f"{name} ({Path(data['shot']).name}):\n  " + "\n  ".join(data["problems"]))
        return data

    # ---------------------------------------------------------------- navigation
    @property
    def shared(self):
        return steam.page(steam.SHARED)

    def go(self, path, wait=2.0):
        steam.navigate(path)
        time.sleep(wait)

    def route(self):
        return self.bp.eval("location.pathname + location.hash") or ""

    def running(self):
        return self.shared.eval("SteamUIStore.RunningApps.map(a => a.appid)") or []

    def open_qam_tab(self, tab):
        """Quick access menu on one of Steam's tab ids (2 notifications, 3 friends, 4 quick
        settings, 5 performance, 6 help, 7 soundtracks, 999 Decky)."""
        self.shared.eval(f"DFL.Navigation.OpenQuickAccessMenu({tab})")
        qam = steam.page(steam.QAM)
        time.sleep(1.4)
        return qam

    def open_main_menu(self):
        steam.open_main_menu()
        mm = steam.page(steam.MAINMENU)
        steam.wait_for(mm, "!!document.querySelector('.gpfocus')")
        time.sleep(0.8)
        return mm

    def exists(self, page, friendly):
        return page.eval(f"!!document.querySelector({json.dumps(names.selector(friendly))})")

    def wait_sel(self, page, friendly, timeout=6):
        sel = json.dumps(names.selector(friendly))
        return steam.wait_for(page, f"!!document.querySelector({sel})", timeout=timeout)


def require_installed(appid):
    ids = steam.page(steam.SHARED).eval("collectionStore.localGamesCollection.allApps.map(a => a.appid)") or []
    if appid not in ids:
        raise unittest.SkipTest(f"el juego {appid} no está instalado")
