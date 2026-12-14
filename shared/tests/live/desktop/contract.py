"""The desktop theme's contract, checked on any window, and the base class of the desktop live
suite (tests/live/test_theme_*.py). Modelled on the Big Picture suite's contract.

It reuses the Big Picture suite's pieces (shared/tests/live/base.py's pixel statistics,
contract.py's grid probe and file names) and extends its contract for a mouse-driven client.

`DesktopCase.check_surface(page, name, ...)` takes a scale-1 CDP screenshot of the window into
the artifacts folder (.shots/live/<date>/desktop/, gitignored; avatars become ink squares) and
asserts, on what is visible:

- no element painted Steam blue or navy (background, text, border, box-shadow, SVG fill or
  stroke), outside images and CSS filters (the theme tints glyphs and art that way), and no
  native control left with Chromium's blue accent;
- the screenshot itself has (almost) no blue pixels outside images (catches gradients and SVG
  backgrounds the computed styles do not show) and enough paper;
- every text uses the theme's typeface;
- no text is lost on its background (WCAG 2.2:1 floor), and secondary text is at least as
  readable as the ink-soft token on the same background (ink-mute is for disabled items and
  decoration only);
- no text or icon is left in Steam's cool greys or white: icons are styled in the palette;
- no outline other than the palette's ink (Chromium's focus ring, Steam's white/blue rings);
- no label cut vertically (a taller face in a box Steam sized for Motiva Sans);
- the window carries the Cuadrícula grid (when the option is on).

Interaction checks (hover / keyboard):
- `assertBar(page, sel)`: a hovered or selected row is the ink bar with cream text;
- `assertGlitchOnChild(page, sel)`: the glitch runs on a child of the row, never on the row
  that holds :hover (its clip-path would move the hit area and make :hover flicker);
- `glitch_rule_problems(page)`: the same rule read from the stylesheets Steam loaded, plus
  "every glitch on :hover also runs on keyboard selection".
"""
import datetime
import json
import os
import re
import time
import unittest
from pathlib import Path

from shared.tests.helpers import REPO, SHARED
from shared.tests.live.base import pixel_stats
from shared.tests.live.contract import GRID_JS, slug  # noqa: F401  (re-exported)
from shared.tests.live.desktop import driver as desktop
from shared.tests.live.desktop import glitch_rules

INK = "#4a4740"
INK_SOFT = "#55524a"
PAPER = "#d2ccb5"
PAPER_HI = "#ece6d2"
GLITCH_OPTION = "Glitch al enfocar"
GRID_OPTION = "Cuadrícula"

OUT = Path(os.environ.get("NIER_LIVE_OUT") or
           REPO / ".shots" / "live" / datetime.datetime.now().strftime("%Y-%m-%d") / "desktop")

PRIVACY_CSS = SHARED / "dev" / "tools" / "privacy_mode.css"

CONTRACT_JS = r"""(() => {
  const root = getComputedStyle(document.documentElement);
  const out = {blue: [], grey: [], font: [], clipV: [], faint: [], soft: [], outline: [],
               images: [], nierFont: '', texts: 0, icons: 0};
  const tok = n => root.getPropertyValue('--nier-' + n).trim();
  out.nierFont = tok('font').replace(/["']/g, '');
  // rgb()/rgba(), and color(srgb r g b / a), which colours made with color-mix() compute to
  const rgba = s => { let m = (s || '').match(/rgba?\(([\d.]+),? ([\d.]+),? ([\d.]+)(?:,? \/?\s*([\d.]+))?\)/);
    if (m) return [+m[1], +m[2], +m[3], m[4] === undefined ? 1 : +m[4]];
    m = (s || '').match(/color\(srgb ([-\d.e]+) ([-\d.e]+) ([-\d.e]+)(?: \/ ([\d.]+))?\)/);
    return m ? [m[1] * 255, m[2] * 255, m[3] * 255, m[4] === undefined ? 1 : +m[4]] : null; };
  const hex = h => /^#[0-9a-f]{6}$/i.test(h) ? [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)) : null;
  const hue = c => { const [r, g, b] = c, mx = Math.max(r, g, b), mn = Math.min(r, g, b);
    if (mx === mn) return 0; let h;
    if (mx === r) h = ((g - b) / (mx - mn)) % 6; else if (mx === g) h = (b - r) / (mx - mn) + 2;
    else h = (r - g) / (mx - mn) + 4; return (h * 60 + 360) % 360; };
  const chroma = c => Math.max(c[0], c[1], c[2]) - Math.min(c[0], c[1], c[2]);
  // Steam blue / navy: any clearly blue hue
  const isBlue = c => c && c[3] >= 0.25 && chroma(c) >= 10 && Math.max(c[0], c[1], c[2]) >= 8 &&
                      hue(c) >= 185 && hue(c) <= 255;
  const blue = s => isBlue(rgba(s));
  // Steam's greys: neutral (white, #dcdedf, black) or cool (#8b929a, #67707b, #3d4450);
  // the palette is warm (ink, paper, cream all hue ~40-50) and the accents are saturated
  const isGrey = c => c && c[3] >= 0.25 && !isBlue(c) && chroma(c) < 40 &&
                      (chroma(c) <= 4 || (hue(c) >= 150 && hue(c) <= 300));
  const paletteRing = c => ['ink', 'ink-soft', 'paper-hi'].some(n => { const t = hex(tok(n));
    return t && c && t.every((v, i) => Math.abs(v - c[i]) <= 8); });
  const filterMemo = new Map();
  const filtered = e => { if (!e || e === document.documentElement) return false;
    if (filterMemo.has(e)) return filterMemo.get(e);
    const v = getComputedStyle(e).filter !== 'none' || filtered(e.parentElement);
    filterMemo.set(e, v); return v; };
  // WCAG contrast against the first opaque background up the tree (the paper when there is
  // none), translucent backgrounds on the way blended over it as the screen shows them
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const paper = hex(tok('paper')) || [210, 204, 181];
  // a bar an element paints with ::before/::after under its text (the menus' focus bar, the
  // open sub menu's parent): opaque and covering the element's box, it is that text's background
  const bar = x => { const r = x.getBoundingClientRect();
    for (const p of ['::before', '::after']) { const s = getComputedStyle(x, p);
      if (s.content === 'none' || s.content === 'normal' || s.display === 'none') continue;
      const c = rgba(s.backgroundColor);
      if (c && c[3] >= 0.9 && parseFloat(s.width) >= r.width * 0.8 && parseFloat(s.height) >= r.height * 0.6) return c; }
    return null; };
  const under = e => { const stack = []; let base = paper;
    for (let x = e; x && x !== document.documentElement; x = x.parentElement) {
      const b = bar(x);
      if (b) { base = b; break; }
      const c = rgba(getComputedStyle(x).backgroundColor);
      if (!c || c[3] === 0) continue;
      if (c[3] >= 0.9) { base = c; break; }
      stack.push(c); }
    for (const c of stack.reverse()) base = base.map((v, i) => v * (1 - c[3]) + c[i] * c[3]);
    return base; };
  // text drawn over art (a hero image, a capsule): its real background is the picture, which
  // the computed styles do not know; such text is not measured
  const isArt = x => { const t = x.tagName.toLowerCase(), b = getComputedStyle(x).backgroundImage;
    return ['img', 'video', 'canvas', 'iframe'].includes(t) ||
           (b.includes('url(') && !b.includes('themes_custom') && !b.includes('data:image/svg')); };
  const overArt = (e, r) => { const cx = Math.min(Math.max((r.left + r.right) / 2, 0), W - 1),
                                     cy = Math.min(Math.max((r.top + r.bottom) / 2, 0), H - 1);
    for (const x of document.elementsFromPoint(cx, cy)) {
      if (x === e || e.contains(x)) continue;
      if (isArt(x)) return true;
      const c = rgba(getComputedStyle(x).backgroundColor);
      if (c && c[3] >= 0.9) return false; }
    return false; };
  const contrast = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const inkSoft = hex(tok('ink-soft')) || [85, 82, 74], cream = hex(tok('paper-hi')) || [236, 230, 210];
  const disabled = e => !!e.closest(':disabled, [aria-disabled="true"], [disabled], [class*="Disabled"], [class*="disabled"]');
  const cls = e => (typeof e.className === 'string' ? e.className : e.className?.baseVal) || '';
  // an icon is named by its svg's classes and the element that holds it
  const name = e => {
    if (!(e instanceof SVGElement)) return (cls(e) || e.tagName).slice(0, 70);
    const svg = e.ownerSVGElement || e, host = svg.parentElement?.closest('[class]');
    return (`svg ${cls(svg)}`.trim() + (host ? ` en ${cls(host)}` : '')).slice(0, 110);
  };
  const W = innerWidth, H = innerHeight;
  // on top at some point of its visible box (not covered by a modal or another layer)
  const shown = (e, r) => { const x0 = Math.max(r.left, 0), x1 = Math.min(r.right, W),
                                   y0 = Math.max(r.top, 0), y1 = Math.min(r.bottom, H);
    for (const [fx, fy] of [[0.5, 0.5], [0.2, 0.5], [0.8, 0.5], [0.5, 0.2], [0.5, 0.8]]) {
      const hit = document.elementFromPoint(x0 + (x1 - x0) * fx, y0 + (y1 - y0) * fy);
      if (hit && (hit === e || e.contains(hit) || hit.contains(e) ||
                  (e.ownerSVGElement && hit.contains(e.ownerSVGElement)))) return true; }
    return false; };
  for (const e of document.body.querySelectorAll('*')) {
    const tag = e.tagName.toLowerCase();
    if (e.closest('svg') && tag !== 'svg') continue;
    const r = e.getBoundingClientRect();
    if (r.width < 2 || r.height < 2 || r.bottom <= 0 || r.right <= 0 || r.top >= H || r.left >= W) continue;
    if (!e.checkVisibility({opacityProperty: true, visibilityProperty: true})) continue;
    const cs = getComputedStyle(e);
    const box = [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)];
    const bgUrl = cs.backgroundImage.includes('url(') && !cs.backgroundImage.includes('themes_custom') &&
                  !cs.backgroundImage.includes('data:image/svg');
    if (['img', 'video', 'canvas', 'iframe', 'object', 'embed'].includes(tag) || bgUrl) { out.images.push(box); continue; }
    if (tag === 'input' && /^(radio|checkbox|range)$/.test(e.type) && cs.appearance !== 'none' &&
        cs.accentColor === 'auto' && shown(e, r))
      out.blue.push(`control nativo con el acento azul de Chromium ${name(e)}`);
    const where = `${name(e)} ${Math.round(r.width)}x${Math.round(r.height)}`;
    // outlines: Chromium's focus ring and Steam's rings; the palette's ink is allowed
    if (cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) >= 1) {
      const c = rgba(cs.outlineColor);
      if (c && c[3] > 0.1 && !paletteRing(c) && shown(e, r))
        out.outline.push(`${cs.outlineStyle} ${cs.outlineWidth} ${cs.outlineColor} ${where}`);
    }
    if (filtered(e)) continue;
    const field = (tag === 'input' && /^(text|search|)$/.test(e.type) && e.value.trim()) ||
                  (tag === 'textarea' && e.value.trim());
    const ownText = field || [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (blue(cs.backgroundColor) && shown(e, r)) out.blue.push(`fondo ${cs.backgroundColor} ${where}`);
    if (ownText && blue(cs.color) && shown(e, r)) out.blue.push(`texto ${cs.color} ${where}`);
    for (const s of ['Top', 'Right', 'Bottom', 'Left'])
      if (cs['border' + s + 'Style'] !== 'none' && parseFloat(cs['border' + s + 'Width']) >= 1 &&
          blue(cs['border' + s + 'Color']) && shown(e, r)) { out.blue.push(`borde ${cs['border' + s + 'Color']} ${where}`); break; }
    if (cs.boxShadow !== 'none' && (cs.boxShadow.match(/rgba?\([^)]+\)/g) || []).some(blue) && shown(e, r))
      out.blue.push(`sombra ${cs.boxShadow.slice(0, 60)} ${where}`);
    // icons drawn with a mask take their colour from the background
    if ((cs.maskImage || cs.webkitMaskImage || 'none') !== 'none' && isGrey(rgba(cs.backgroundColor)) && shown(e, r))
      out.grey.push(`icono (máscara) ${cs.backgroundColor} ${where}`);
    if (tag === 'svg') {  // what is painted is the shapes' fill and stroke, not the svg element's
      out.icons++;
      const shapes = [...e.querySelectorAll('path, circle, rect, polygon, polyline, ellipse, line, text, use')]
        .filter(p => p.checkVisibility({opacityProperty: true, visibilityProperty: true}));
      const paints = shapes.flatMap(p => { const ps = getComputedStyle(p);
        return [ps.fill, ps.stroke !== 'none' && parseFloat(ps.strokeWidth) > 0 ? ps.stroke : null]; })
        .filter(Boolean);
      const b = paints.find(blue), g = paints.find(p => isGrey(rgba(p)));
      if (b && shown(e, r)) out.blue.push(`relleno ${b} ${where}`);
      else if (g && shown(e, r)) out.grey.push(`icono ${g} ${where}`);
    }
    if (!ownText) continue;
    out.texts++;
    const text = (field ? e.value : [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('')).trim().slice(0, 30);
    const first = cs.fontFamily.split(',')[0].trim().replace(/["']/g, '');
    if (first !== out.nierFont && shown(e, r)) out.font.push(`${first} «${text}» ${name(e)}`);
    const fg = rgba(cs.color);
    if (fg && fg[3] > 0.05 && parseFloat(cs.opacity) > 0.5 && shown(e, r)) {
      if (isGrey(fg)) out.grey.push(`texto «${text}» ${cs.color} ${name(e)}`);
      if (overArt(e, r)) { out.overArt = (out.overArt || 0) + 1; continue; }
      // translucent text (Steam's white at 32%...) is measured as the screen blends it
      const bg = under(e), ink = fg[3] >= 1 ? fg : bg.map((v, i) => v * (1 - fg[3]) + fg[i] * fg[3]);
      const k = contrast(ink, bg);
      if (k < 2.2) out.faint.push(`«${text}» ${cs.color} ${k.toFixed(2)}:1 ${name(e)}`);
      else if (!disabled(e)) {
        // as readable as ink-soft on this background (cream on a dark one); big titles get
        // some slack, like WCAG's large text
        const ref = contrast(lum(bg) > 0.2 ? inkSoft : cream, bg);
        const size = parseFloat(cs.fontSize), large = size >= 24 || (size >= 18.6 && +cs.fontWeight >= 600);
        const need = Math.min(4.5, ref * (large ? 0.75 : 0.85));
        if (k < need) out.soft.push(`«${text}» ${cs.color} ${k.toFixed(2)}:1 < ${need.toFixed(2)} ${name(e)}`);
      }
    }
    if (cs.overflowY !== 'visible' && e.clientHeight > 0 && e.scrollHeight > e.clientHeight + 2 &&
        parseFloat(cs.lineHeight || 0) > e.clientHeight - 1)
      out.clipV.push(`«${text}» ${e.scrollHeight}>${e.clientHeight} ${name(e)}`);
  }
  return out;
})()"""

# State of the `index`-th visible element matching a selector (the same filter as the driver's
# RECT_JS, so `hover()` and `state()` pick the same element): its colours, the colour of its
# first text, and which of it, its descendants and its ::before/::after run the glitch. No text
# content is returned: rows can carry account or friend names.
STATE_JS = r"""((sel, i) => {
  const els = [...document.querySelectorAll(sel)].filter(e => { const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth &&
           e.checkVisibility({opacityProperty: true, visibilityProperty: true}); });
  const e = els[i]; if (!e) return null;
  const cs = getComputedStyle(e), r = e.getBoundingClientRect();
  const names = (x, p) => getComputedStyle(x, p).animationName.split(',').map(s => s.trim());
  // `self`: the tear only (the colour split moves nothing, the row may run it)
  const tear = (x, p) => names(x, p).filter(n => n === 'nier-glitch');
  const glitch = (x, p) => names(x, p).filter(n => n.startsWith('nier-glitch'));
  const label = k => (typeof k.className === 'string' && k.className ? k.className : k.tagName).slice(0, 50);
  const kids = [...e.querySelectorAll('*')].map(k => [k, glitch(k)]).filter(([, g]) => g.length)
                 .map(([k, g]) => `${label(k)}: ${g.join('+')}`);
  for (const p of ['::before', '::after']) { const g = glitch(e, p); if (g.length) kids.push(`${p}: ${g.join('+')}`); }
  const first = [e, ...e.querySelectorAll('*')].find(x => [...x.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()));
  // a focus bar painted by ::before/::after under the text (menus): its colour, when it covers the box
  const under = ['::before', '::after'].map(p => { const s = getComputedStyle(e, p);
    if (s.content === 'none' || s.content === 'normal' || s.display === 'none') return null;
    return parseFloat(s.width) >= r.width * 0.8 && parseFloat(s.height) >= r.height * 0.6 ? s.backgroundColor : null;
  }).filter(Boolean);
  return {bg: cs.backgroundColor, under, color: cs.color, textColor: first ? getComputedStyle(first).color : cs.color,
          hover: e.matches(':hover'), focus: e.matches(':focus-visible, .gpfocus') || e.contains(document.activeElement),
          self: tear(e), kids: kids.slice(0, 8), outline: `${cs.outlineStyle} ${cs.outlineWidth} ${cs.outlineColor}`,
          rect: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)]};
})(%s, %d)"""

# selector lists of every style rule of the loaded stylesheets that runs the glitch
# (analysed by tests/glitch_rules.py, the same check the offline suite runs on desktop/css)
GLITCH_RULES_JS = r"""(() => {
  const out = [];
  const walk = rules => { for (const r of rules) {
    if (r.cssRules && !(r instanceof CSSStyleRule)) { walk(r.cssRules); continue; }
    if (!(r instanceof CSSStyleRule)) continue;
    const anim = (r.style.animation || '') + ' ' + (r.style.animationName || '');
    if (/nier-glitch/.test(anim)) out.push([r.selectorText, /nier-glitch(?![-\w])/.test(anim)]);
  } };
  for (const ss of document.styleSheets) { let rules; try { rules = ss.cssRules; } catch (e) { continue; } walk(rules); }
  return out;
})()"""

BLUE_ALLOW = ()     # (substring of the offender line, reason): none so far
GREY_ALLOW = ()


COLOR_RX = re.compile(r"rgba?\([^)]*\)|color\(srgb [^)]*\)")


def _rgb(s):
    """(r, g, b, a) of a computed colour: rgb()/rgba(), or color(srgb r g b / a), which
    colours made with color-mix() compute to."""
    m = re.match(r"rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:[,\s/]+([\d.]+))?", s or "")
    if m:
        return tuple(float(g) for g in m.groups(default="1"))
    m = re.match(r"color\(srgb ([-\d.e]+) ([-\d.e]+) ([-\d.e]+)(?: / ([\d.]+))?\)", s or "")
    if m:
        r, g, b, a = m.groups(default="1")
        return float(r) * 255, float(g) * 255, float(b) * 255, float(a)
    return None


def colors_in(css):
    """Every colour in a computed value such as a box-shadow."""
    return COLOR_RX.findall(css or "")


def close_to(rgb_str, hex_color, tol=10):
    c = _rgb(rgb_str)
    if not c:
        return False
    h = hex_color.lstrip("#")
    return all(abs(c[k] - int(h[2 * k:2 * k + 2], 16)) <= tol for k in range(3))


# ------------------------------------------------------------------ pixels
def thumb(png, width=1280):
    """Downscaled JPEG copy of a scale-1 capture, for reviews and messages (`<name>.small.jpg`)."""
    from PIL import Image
    im = Image.open(png).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    out = Path(png).with_suffix(".small.jpg")
    im.save(out, quality=85)
    return out


# ------------------------------------------------------------------ privacy
_privacy_pages = set()


def inject_privacy(page):
    """Avatars become ink squares in this window's screenshots (removed in tearDownClass)."""
    css = PRIVACY_CSS.read_text(encoding="utf-8")
    js = ("(() => { let s = document.getElementById('nier-privacy');"
          " if (!s) { s = document.createElement('style'); s.id = 'nier-privacy';"
          " document.head.appendChild(s); }"
          f" s.textContent = {json.dumps(css)}; return 1; }})()")
    try:
        page.eval(js)
        _privacy_pages.add(page)
    except Exception:
        pass


def remove_privacy():
    for page in list(_privacy_pages):
        try:
            page.eval("document.getElementById('nier-privacy')?.remove(); 1")
        except Exception:
            pass
    _privacy_pages.clear()


# ------------------------------------------------------------------ the contract
def blue_pixels(png, images, css_size):
    """Fraction of Steam-blue pixels outside the image boxes (CSS px), at full resolution.
    The desktop client draws text with subpixel antialiasing: every ink glyph on paper has a
    blue fringe one or two device pixels wide. A blue pixel counts only inside a 3x3 block of
    blue, which a fringe never fills and a blue fill, icon or gradient always does."""
    import numpy as np
    from PIL import Image, ImageFilter
    im = Image.open(png).convert("RGB")
    rgb = np.asarray(im).astype(np.int16)
    chroma = rgb.max(axis=2) - rgb.min(axis=2)
    hue = np.asarray(im.convert("HSV"))[..., 0].astype(np.float32) * (360 / 255)
    mask = ((hue >= 185) & (hue <= 255) & (chroma >= 24)).astype(np.uint8) * 255
    solid = np.asarray(Image.fromarray(mask).filter(ImageFilter.MinFilter(3))) > 0
    keep = np.ones(solid.shape, bool)
    sx = im.width / css_size[0]
    for l, t, r, b in images:
        keep[max(0, int(t * sx) - 1):int(b * sx) + 2, max(0, int(l * sx) - 1):int(r * sx) + 2] = False
    return float((solid & keep).sum() / max(int(keep.sum()), 1))


def inspect(page, shot_name, *, grid=None, paper=0.25, fonts=True, clip=True, soft=True,
            grey=True, outlines=True, settle=0.6, extra_images=()):
    """Scale-1 screenshot of `page` into OUT and the contract checked on it. `grid=None` asks for
    the grid when the Cuadrícula option is on. Returns the collected data with `problems`
    (empty when the window keeps the contract)."""
    if grid is None:
        grid = desktop.get_patch(GRID_OPTION) != "No"
    OUT.mkdir(parents=True, exist_ok=True)
    time.sleep(settle)
    data = page.eval(CONTRACT_JS)
    size = page.eval("[innerWidth, innerHeight]")
    png = OUT / f"{shot_name}.png"
    inject_privacy(page)
    time.sleep(0.1)
    page.screenshot(str(png))
    stats = pixel_stats(png, data["images"] + list(extra_images), size)
    stats["blue"] = blue_pixels(png, data["images"] + list(extra_images), size)
    data["pixels"] = stats
    data["shot"] = str(png)
    for key in ("blue", "grey", "font", "faint", "soft", "outline", "clipV"):
        data[key] = [readable(x) for x in data[key]]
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
    if soft and data["soft"]:
        problems.append(f"texto secundario más claro que ink-soft: {data['soft'][:6]}")
    greys = [g for g in data["grey"] if not any(a in g for a, _ in GREY_ALLOW)]
    if grey and greys:
        problems.append(f"gris o blanco de Steam sin estilo (texto o íconos): {greys[:8]}")
    if outlines and data["outline"]:
        problems.append(f"contornos no deseados: {data['outline'][:6]}")
    if clip and data["clipV"]:
        problems.append(f"texto cortado en vertical: {data['clipV'][:6]}")
    if grid and not page.eval(GRID_JS):
        problems.append("la ventana no lleva la cuadrícula")
    data["problems"] = problems
    return data


_HASH_RX = re.compile(r"(?<![\w-])(-?[_a-zA-Z][_a-zA-Z0-9-]{12,})")


def readable(text):
    """Steam's hashed class names in a message turned into their readable names."""
    return _HASH_RX.sub(lambda m: desktop.readable(m.group(1)), text)


def glitch_rule_problems(page):
    """Glitch rules in the stylesheets `page` loaded that animate the element holding :hover,
    or run on :hover only (no keyboard state); and how many glitch rules there are."""
    rules = [tuple(r) for r in page.eval(GLITCH_RULES_JS) or []]
    return glitch_rules.problems(rules, unhash=desktop.readable), len(rules)


class DesktopCase(unittest.TestCase):
    """A live test of the desktop theme. Skipped unless NIER_LIVE=1, Steam's debugger answers and
    the desktop client runs with the theme installed (a Big Picture-only Steam skips the whole
    desktop suite); fails if the theme is installed but off. After every test (even one whose
    setUp failed) menus are closed, the mouse leaves the main window and the main window goes
    back to the route it showed at the start."""

    @classmethod
    def setUpClass(cls):
        if os.environ.get("NIER_LIVE") != "1":
            raise unittest.SkipTest("tests vivos: definir NIER_LIVE=1")
        if not desktop.reachable():
            raise unittest.SkipTest("el depurador de Steam no responde")
        if not desktop.has_main():
            raise unittest.SkipTest("no hay cliente de escritorio (solo Big Picture)")
        info = desktop.theme_info()
        if info is None:
            raise unittest.SkipTest(f"el tema {desktop.THEME_NAME} no está instalado")
        if not info.get("enabled", info.get("active", False)):
            raise AssertionError(f"el tema {desktop.THEME_NAME} no está activo")
        cls.main = desktop.main()

    @classmethod
    def tearDownClass(cls):
        remove_privacy()

    def setUp(self):
        self._route = desktop.route()
        self.addCleanup(self._restore)

    def tearDown(self):
        """Subclasses close what they opened here; the shared restore runs as a cleanup."""

    def _restore(self):
        errors = []
        for label, step in (("menús", self.close_menus),
                            ("mouse", lambda: desktop.park_mouse(self.main)),
                            ("ruta", self.restore_route)):
            try:
                step()
            except Exception as exc:
                errors.append(f"{label}: {exc!r}")
        if errors:
            raise RuntimeError("falló la limpieza del tearDown: " + "; ".join(errors))

    def restore_route(self):
        if self._route and desktop.route() != self._route:
            desktop.navigate(self._route, wait=1.0)

    def close_menus(self):
        """Hide every menu window that is shown (Escape in it): the title-bar and Supernav menus,
        and unnamed ones such as a game's context menu (an html.contextmenu_ContextMenuPopup)."""
        for title in desktop.MENU_TITLES + desktop.SUPERNAV_TITLES:
            pg = desktop.by_title(title)
            try:
                if pg.exists() and desktop.visible(pg):
                    desktop.press(pg, "esc")
            except Exception:
                pass
        try:
            sel = json.dumps(desktop.selector(".contextmenu_ContextMenuPopup"))
        except KeyError:
            return
        probe = f"document.visibilityState === 'visible' && document.documentElement.matches({sel})"
        known = set(desktop.MENU_TITLES + desktop.SUPERNAV_TITLES)
        for t in desktop.targets():
            if t.get("title") in known or t.get("title") == desktop.SHARED or not t.get("url", "").startswith("about:blank"):
                continue
            pg = desktop.Target(lambda x, tid=t["id"]: x.get("id") == tid, "menú")
            try:
                if pg.eval(probe):
                    desktop.press(pg, "esc")
            except Exception:
                pass
            finally:
                pg.close()

    # ---------------------------------------------------------------- the contract
    def check_surface(self, page, name, **kw):
        """Screenshot + contract (see `inspect`); fails with every problem found."""
        data = inspect(page, f"{slug(type(self).__name__)}--{slug(name)}", **kw)
        if data["problems"]:
            self.fail(f"{name} ({Path(data['shot']).name}):\n  " + "\n  ".join(data["problems"]))
        return data

    def state(self, page, friendly, index=0):
        desktop.settle(page)
        st = page.eval(STATE_JS % (json.dumps(desktop.selector(friendly)), index))
        if st:
            st["kids"] = [readable(k) for k in st["kids"]]
        return st

    def assertBar(self, page, friendly, index=0, bg=INK, color=PAPER_HI, what=""):
        """The `index`-th visible match is the focus bar: ink background (its own, or a ::before /
        ::after covering it under the text), cream text (its own colour or its first text's, for
        rows that keep the text in children)."""
        st = self.state(page, friendly, index)
        self.assertIsNotNone(st, f"{what or friendly}: no hay un elemento visible")
        bar = close_to(st["bg"], bg) or any(close_to(u, bg) for u in st.get("under") or ())
        self.assertTrue(bar and (close_to(st["color"], color) or close_to(st["textColor"], color)),
                        f"{what or friendly}: sin barra de tinta y texto crema: {st}")
        return st

    def assertGlitchOnChild(self, page, friendly, index=0, what=""):
        """The row runs no tear itself (it holds :hover) and a child of it, or its ::before or
        ::after, does."""
        st = self.state(page, friendly, index)
        self.assertIsNotNone(st, f"{what or friendly}: no hay un elemento visible")
        self.assertEqual(st["self"], [], f"{what or friendly}: el glitch corre sobre la fila que tiene :hover: {st}")
        self.assertTrue(st["kids"], f"{what or friendly}: ningún hijo corre el glitch: {st}")
        return st

    def assertNoOutline(self, page, friendly, index=0, what=""):
        st = self.state(page, friendly, index)
        self.assertIsNotNone(st, f"{what or friendly}: no hay un elemento visible")
        style, width, color = st["outline"].split(" ", 2)
        if style != "none" and float(width.rstrip("px") or 0) >= 1:
            ok = any(close_to(color, c, 8) for c in (INK, INK_SOFT, PAPER_HI)) or (_rgb(color) or (0, 0, 0, 1))[3] <= 0.1
            self.assertTrue(ok, f"{what or friendly}: contorno no deseado {st['outline']}")
        return st

    def hover_check(self, page, friendly, index=0, what="", bar=True, glitch=True):
        """Mouse over a row: the ink bar (optional) and the glitch on a child."""
        r = desktop.hover(page, friendly, index, settle=0.1)
        if not r:
            self.fail(f"{what or friendly}: no hay un elemento visible para pasar el mouse")
        try:
            if bar:
                self.assertBar(page, friendly, index, what=f"{what} (mouse)")
            if glitch:
                self.assertGlitchOnChild(page, friendly, index, what=f"{what} (mouse)")
            self.assertNoOutline(page, friendly, index, what=f"{what} (mouse)")
        finally:
            desktop.park_mouse(page)

    def require_glitch(self):
        if desktop.get_patch(GLITCH_OPTION) != "Yes":
            self.skipTest(f"la opción «{GLITCH_OPTION}» está apagada")

    def assertGlitchRules(self, page, what):
        problems, count = glitch_rule_problems(page)
        self.assertGreater(count, 0, f"{what}: Steam no cargó ninguna regla de glitch")
        self.assertEqual(problems, [], f"{what}:\n  " + "\n  ".join(problems))
