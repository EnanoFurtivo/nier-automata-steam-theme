"""Audit Big Picture snapshots for the Deck's 7-inch screen: text size, touch targets, fit.

Each snapshot is rendered as render.py does (the current build in place of its theme, see
--rebuild there) and measured in the page:

- text: every visible run of text, with its font size and the height of a lowercase x in the
  panel's own pixels. On the Deck a CSS px is 1.5 panel pixels, 0.18 mm. Valve's Deck Verified
  legibility check asks for a lowercase x at least 9 panel pixels tall: that bar is SMALL_XH.
- targets: every element the user can tap (Steam's .Focusable, buttons, links, inputs, ARIA
  widgets). Under 28 CSS px (5 mm) is hard to hit with a finger, under 40 (7 mm) uncomfortable.
  Each one is compared with the same element without the theme (Steam's own size), so what the
  theme shrank stands apart from what Steam draws small.
- fit: text cut by its own box (an ellipsis or a hidden overflow), and the page wider than its
  window.

Class names come back readable (module_Class, as the theme's sources write them).

Usage:
    python3 bigpicture/dev/deck/audit.py SNAP.mhtml WINDOW [--size 854x534] [--screen 853x533]
        [--png OUT.png] [--json OUT.json] [--no-stock]
WINDOW is the theme window the snapshot comes from (bigpicture, QuickAccess, MainMenu, toasts).
"""
import argparse
import json
import re
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render  # noqa: E402

SMALL_XH = 9          # panel px: lowercase x, Valve's Deck Verified legibility bar
HARD_TARGET = 28      # CSS px (5 mm on the Deck): hard to tap
SMALL_TARGET = 40     # CSS px (7 mm on the Deck): uncomfortable to tap

TARGETS = ('.Focusable, button, a[href], input, select, textarea, [role="button"], [role="tab"],'
           ' [role="link"], [role="checkbox"], [role="switch"], [role="slider"],'
           ' [role="menuitem"], [role="option"], [tabindex]:not([tabindex="-1"])')

AUDIT_JS = r"""
(() => {
  const vw = innerWidth, vh = innerHeight, dpr = devicePixelRatio;
  const ctx = document.createElement('canvas').getContext('2d');
  const xcache = new Map();
  const xRatio = (s) => {
    const f = `${s.fontStyle} ${s.fontWeight} 100px ${s.fontFamily}`;
    if (!xcache.has(f)) { ctx.font = f; xcache.set(f, ctx.measureText('x').actualBoundingBoxAscent / 100); }
    return xcache.get(f);
  };
  // per element: hidden (display, opacity), clip rect of its overflow ancestors, zoom
  const memo = new Map();
  const state = (el) => {
    if (!el || el.nodeType !== 1) return { gone: false, op: 1, clip: [0, 0, vw, vh], zoom: 1 };
    let v = memo.get(el);
    if (v) return v;
    const p = state(el.parentElement || (el.getRootNode && el.getRootNode().host));
    const s = getComputedStyle(el);
    const op = p.op * (parseFloat(s.opacity) || 0);
    let clip = s.position === 'fixed' ? [0, 0, vw, vh] : p.clip;
    // html's and body's overflow belong to the viewport, which clips already
    if ((s.overflowX !== 'visible' || s.overflowY !== 'visible')
        && el !== document.documentElement && el !== document.body) {
      const r = el.getBoundingClientRect();
      clip = [s.overflowX !== 'visible' ? Math.max(clip[0], r.left) : clip[0],
              s.overflowY !== 'visible' ? Math.max(clip[1], r.top) : clip[1],
              s.overflowX !== 'visible' ? Math.min(clip[2], r.right) : clip[2],
              s.overflowY !== 'visible' ? Math.min(clip[3], r.bottom) : clip[3]];
    }
    v = { gone: p.gone || s.display === 'none' || op < 0.05, op, clip,
          zoom: p.zoom * (parseFloat(s.zoom) || 1), vis: s.visibility };
    memo.set(el, v);
    return v;
  };
  const shown = (r, clip) => {
    const w = Math.min(r.right, clip[2]) - Math.max(r.left, clip[0]);
    const h = Math.min(r.bottom, clip[3]) - Math.max(r.top, clip[1]);
    return (w > 0 && h > 0 && r.width > 0 && r.height > 0) ? (w * h) / (r.width * r.height) : 0;
  };
  const cls = (el) => (typeof el.className === 'string' ? el.className : '').trim().split(/\s+/).slice(0, 4).join(' ');
  const R = (n) => Math.round(n * 10) / 10;

  // text: elements with their own text
  const byEl = new Map();
  const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = tw.nextNode(); n; n = tw.nextNode()) {
    if (!n.nodeValue.trim() || !n.parentElement) continue;
    const el = n.parentElement;
    if (['SCRIPT', 'STYLE', 'NOSCRIPT'].includes(el.tagName)) continue;
    (byEl.get(el) || byEl.set(el, []).get(el)).push(n);
  }
  const order = new Map(); document.querySelectorAll('*').forEach((e, k) => order.set(e, k));
  const text = [];
  for (const [el, nodes] of byEl) {
    const st = state(el);
    if (st.gone || st.vis === 'hidden') continue;
    let L = 1e9, T = 1e9, Rr = -1e9, B = -1e9; const tops = new Set();
    for (const n of nodes) {
      const rg = document.createRange(); rg.selectNodeContents(n);
      for (const q of rg.getClientRects()) {
        if (q.width < 0.5) continue;
        L = Math.min(L, q.left); T = Math.min(T, q.top); Rr = Math.max(Rr, q.right); B = Math.max(B, q.bottom);
        tops.add(Math.round(q.top));
      }
    }
    if (Rr <= L) continue;
    const rect = { left: L, top: T, right: Rr, bottom: B, width: Rr - L, height: B - T };
    const vis = shown(rect, st.clip);
    if (vis <= 0) continue;
    const s = getComputedStyle(el);
    const fs = parseFloat(s.fontSize) * st.zoom;
    const cut = (s.overflowX !== 'visible' || s.textOverflow === 'ellipsis') && el.scrollWidth > el.clientWidth + 1;
    text.push({ i: order.get(el), t: nodes.map(n => n.nodeValue).join('').trim().slice(0, 40), fs: R(fs),
                xh: R(xRatio(s) * fs * dpr), w: R(rect.width), x: R(L), y: R(T), h: R(rect.height),
                lines: tops.size, vis: R(vis), cut, ls: s.letterSpacing, cls: cls(el) });
  }

  // targets
  const targets = [];
  const all = document.querySelectorAll(TARGETS_SELECTOR);
  all.forEach((el, i) => {
    const st = state(el);
    if (st.gone || st.vis === 'hidden') return;
    const r = el.getBoundingClientRect();
    const vis = shown(r, st.clip);
    if (vis < 0.5) return;
    const label = (el.getAttribute('aria-label') || el.innerText || el.value || '').trim().replace(/\s+/g, ' ').slice(0, 30);
    targets.push({ i, w: R(r.width), h: R(r.height), x: R(r.left), y: R(r.top), vis: R(vis),
                   t: label, tag: el.tagName, cls: cls(el) });
  });

  const se = document.scrollingElement || document.documentElement;
  return { vw, vh, dpr, sw: screen.width, sh: screen.height, n_targets_all: all.length,
           docOverflowX: se.scrollWidth - se.clientWidth, text, targets };
})()
""".replace("TARGETS_SELECTOR", json.dumps(TARGETS))


READABLE = re.compile(r"^[a-z][a-z0-9]*_[A-Za-z][A-Za-z0-9_]*[A-Za-z0-9]$")


def readable_names(translations):
    """hash -> module_Class. Each list of the translations file holds a class's readable
    names (module_Class, module_Class_, module_Class_1BbM8) and its hashes, old and new."""
    with open(translations, encoding="utf-8") as fh:
        table = json.load(fh)
    out = {}
    for vals in table.values():
        names = [v for v in vals if READABLE.match(v)]
        if not names:
            continue
        name = min(names, key=len)
        for v in vals:
            if v not in names:
                out.setdefault(v, name)
    return out


def rename(cls, names):
    return " ".join(names.get(c, c) for c in cls.split())


def scroll_js(scroll):
    """JS that puts the page's scrollers back where the capture had them: an MHTML keeps no
    scroll offsets. `scroll`: [(class, top)], the class as the capture lists it."""
    return "".join("document.querySelectorAll(%s).forEach(e => e.scrollTop = %d);"
                   % (json.dumps("." + cls.split()[0]), top) for cls, top in scroll)


def audit(snapshot, window, size, screen, png=None, stock=True, translations=None, css=(),
          scroll=()):
    translations = translations or render.default_translations()
    js = "(() => { %s return %s; })()" % (scroll_js(scroll), AUDIT_JS.strip())
    b = render.Browser()
    try:
        themed = render.render(snapshot, png, size, 1.5, js=js, browser=b,
                               translations=translations, screen=screen,
                               options=True, css=css, rebuild=window)
        plain = None
        if stock:
            plain = render.render(snapshot, None, size, 1.5, strip_theme=True, js=js,
                                  browser=b, translations=translations, screen=screen)
    finally:
        b.close()
    names = readable_names(translations)
    for part in (themed, plain):
        if part:
            for item in part["text"] + part["targets"]:
                item["cls"] = rename(item["cls"], names)
    if plain:
        before = {t["i"]: t for t in plain["targets"]}
        for t in themed["targets"]:
            s = before.get(t["i"])
            if s:
                t["stock"] = [s["w"], s["h"]]
        before = {t["i"]: t for t in plain["text"]}
        for t in themed["text"]:
            s = before.get(t["i"])
            if s:
                t["stock_fs"] = s["fs"]
    return themed


def summary(res):
    text, targets = res["text"], res["targets"]
    small = [t for t in text if t["xh"] < SMALL_XH]
    cut = [t for t in text if t["cut"]]
    hard = [t for t in targets if min(t["w"], t["h"]) < HARD_TARGET]
    uncomfortable = [t for t in targets if HARD_TARGET <= min(t["w"], t["h"]) < SMALL_TARGET]
    smaller = [t for t in text if t.get("stock_fs") and t["fs"] < t["stock_fs"] - 0.5
               and t["xh"] < SMALL_XH + 3]
    shrunk = [t for t in targets if "stock" in t
              and min(t["w"], t["h"]) < SMALL_TARGET
              and min(t["w"], t["h"]) < 0.9 * min(t["stock"])]
    return {
        "window": [res["vw"], res["vh"]], "docOverflowX": res["docOverflowX"],
        "text_runs": len(text), "min_fs": min((t["fs"] for t in text), default=None),
        "min_xh": min((t["xh"] for t in text), default=None),
        "small_text": sorted(small, key=lambda t: t["xh"]),
        "cut_text": cut, "text_smaller_than_stock": smaller,
        "targets": len(targets), "hard_targets": hard, "small_targets": uncomfortable,
        "shrunk_by_theme": shrunk,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("snapshot")
    ap.add_argument("window", help="bigpicture, QuickAccess, MainMenu or toasts")
    ap.add_argument("--size", default="854x534")
    ap.add_argument("--screen", default="853x533")
    ap.add_argument("--png")
    ap.add_argument("--json", help="write the full measurements here")
    ap.add_argument("--no-stock", action="store_true", help="skip the render without the theme")
    ap.add_argument("--translations")
    ap.add_argument("--scroll", action="append", default=[], metavar="CLASS:TOP",
                    help="scroll the elements of this class to TOP first (repeatable)")
    ap.add_argument("--css", action="append", default=[],
                    help="extra stylesheet (an option file the snapshot did not have yet)")
    a = ap.parse_args(argv)
    size = tuple(int(v) for v in a.size.lower().split("x"))
    screen = tuple(int(v) for v in a.screen.lower().split("x"))
    scroll = [(c, int(t)) for c, t in (x.rsplit(":", 1) for x in a.scroll)]
    res = audit(a.snapshot, a.window, size, screen, a.png, not a.no_stock, a.translations,
                a.css, scroll)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=1, ensure_ascii=False)
    print(json.dumps(summary(res), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
