"""Surfaces after the art direction and the review batches (Task 14):
- palette coherence (goal 3 of the review): on the key screens every opaque visible background
  is a palette token (tolerance 8), read from dev/src/base.css so the test follows the palette;
- the guards never cover content: the last Settings row ends above the bottom guard, the first
  starts below the top guard;
- quick access panel titles fit in at most two lines, with one ruled square before them (like the main menu) and a right margin;
- the notification toasts window has the theme injected;
- the friends list is paper/panel, without Steam's navy gradient."""
import json
import re
import time

from shared.dev.tools import cdp, crawl, names, steam
from shared.tests.helpers import THEME
from shared.tests.live.base import token
from shared.tests.live.test_screens import SURFACES, ScreenCase, open_game_page

TOL = 8
GUARD = 24          # height of the guard under the top bar / over the help strip
FOOTER_GAP = 4      # the bottom guard sits this far above the help strip

# Opaque backgrounds that may be off-palette, with the reason (images and covers are skipped
# by construction: <img>, <video>, <canvas> and anything with a url() background).
ALLOWLIST = {}


def palette():
    """Hex values of every --nier-* colour token in base.css's :root."""
    src = (THEME / "dev" / "src" / "base.css").read_text(encoding="utf-8")
    start = src.index(":root {")
    root = src[start:src.index("\n}", start)]
    return sorted(set(re.findall(r"--nier-[\w-]+:\s*(#[0-9a-fA-F]{6})", root)))


def layers(css_list):
    """Top-level comma-separated items of a CSS list value."""
    out, depth, start = [], 0, 0
    for i, ch in enumerate(css_list):
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0:
            out.append(css_list[start:i].strip())
            start = i + 1
    out.append(css_list[start:].strip())
    return out


OFF_PALETTE_JS = """((pal, tol) => {
  const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const P = pal.map(hex);
  const out = [];
  let checked = 0;
  for (const e of document.body.querySelectorAll('*')) {
    if (e.matches('img, video, canvas, svg, svg *')) continue;
    const r = e.getBoundingClientRect();
    if (r.width < 4 || r.height < 4 || r.bottom < 0 || r.right < 0 ||
        r.top > innerHeight || r.left > innerWidth) continue;
    if (!e.checkVisibility({opacityProperty: true, visibilityProperty: true})) continue;
    const cs = getComputedStyle(e);
    if (cs.backgroundImage.includes('url(')) continue;
    const m = cs.backgroundColor.match(/rgba?\\((\\d+), (\\d+), (\\d+)(?:, ([\\d.]+))?\\)/);
    if (!m || (m[4] !== undefined && parseFloat(m[4]) < 0.99)) continue;
    checked++;
    const c = [+m[1], +m[2], +m[3]];
    if (P.some(p => p.every((v, i) => Math.abs(v - c[i]) <= tol))) continue;
    out.push({cls: typeof e.className === 'string' ? e.className : e.tagName,
              id: e.id, bg: cs.backgroundColor, size: `${Math.round(r.width)}x${Math.round(r.height)}`});
  }
  return {checked, out};
})(%s, %d)"""


class PaletteCoherenceTest(ScreenCase):
    def offenders(self, page):
        res = page.eval(OFF_PALETTE_JS % (json.dumps(palette()), TOL))
        allowed = [names.hashes_for(n)[0] for n in ALLOWLIST]
        bad = [o for o in res["out"] if not any(h in o["cls"] for h in allowed)]
        return res["checked"], bad

    def check(self, name, page):
        checked, bad = self.offenders(page)
        self.assertGreater(checked, 0, f"{name}: ningún fondo opaco revisado")
        self.assertEqual([f"{o['cls'][:60]} {o['bg']} {o['size']}" for o in bad], [],
                         f"{name}: fondos opacos fuera de la paleta")

    def test_detector_catches_an_off_palette_block(self):
        steam.navigate("/library/home")
        time.sleep(1.5)
        self.bp.eval("""(() => { const d = document.createElement('div'); d.id = 'nier-test-offpal';
          d.style.cssText = 'position: fixed; top: 200px; left: 200px; width: 40px; height: 40px;' +
                            'background: rgb(14, 20, 27); z-index: 99999';
          document.body.appendChild(d); })()""")
        try:
            _, bad = self.offenders(self.bp)
        finally:
            self.bp.eval("document.getElementById('nier-test-offpal')?.remove()")
        self.assertIn("nier-test-offpal", [o["id"] for o in bad])

    def test_big_picture_screens(self):
        for name, go in (("inicio", lambda: steam.navigate("/library/home")),
                         ("biblioteca", lambda: steam.navigate("/library")),
                         ("configuración", lambda: steam.navigate("/settings/display")),
                         ("juego", open_game_page)):
            go()
            time.sleep(2.5)
            self.check(name, self.bp)

    def test_side_menus(self):
        steam.open_main_menu()
        mm = steam.page(steam.MAINMENU)
        steam.wait_for(mm, "!!document.querySelector('.gpfocus')")
        time.sleep(0.8)
        self.check("menú principal", mm)
        steam.close_side_menus()
        time.sleep(0.6)
        for name, tab in (("acceso rápido", 4), ("amigos", 3)):
            steam.page(steam.SHARED).eval(f"DFL.Navigation.OpenQuickAccessMenu({tab})")
            time.sleep(1.5)
            self.check(name, steam.page(steam.QAM))
            steam.close_side_menus()
            time.sleep(0.6)


class GuardsTest(ScreenCase):
    """Rows of a long Settings page: the first starts below the top guard, and with the focus
    walked down to the last one, that row still ends above the bottom guard (Steam scrolls the
    focused row into view; the theme's reserved space has to keep it clear of the guard)."""
    ROWS_JS = """(() => {
      const field = %s;
      const rows = [...document.querySelectorAll(field)].filter(e => e.checkVisibility())
        .map(e => e.getBoundingClientRect()).filter(r => r.height > 0);
      const head = document.querySelector(%s).getBoundingClientRect();
      const foot = document.querySelector(%s).getBoundingClientRect();
      const f = document.querySelector('.gpfocus');
      const row = f && (f.closest(field) || f).getBoundingClientRect();
      let s = f; while (s && !(s.scrollHeight > s.clientHeight + 2 && getComputedStyle(s).overflowY !== 'visible'))
        s = s.parentElement;
      const inView = rows.filter(r => r.bottom > head.bottom && r.top < foot.top);
      return {top: head.bottom + %d, bottom: foot.top - %d - %d,
              first: Math.min(...inView.map(r => r.top)), focusedBottom: row && row.bottom,
              atEnd: !!s && s.scrollTop + s.clientHeight >= s.scrollHeight - 8};
    })()""" % (json.dumps(names.selector(".gamepaddialog_Field")),
               json.dumps(names.selector(".header_Header")),
               json.dumps(names.selector(".footer_BasicFooter")), GUARD, FOOTER_GAP, GUARD)

    def test_settings_rows_clear_both_guards(self):
        steam.navigate("/settings/display")
        time.sleep(2)
        state0 = self.bp.eval(crawl.STATE_JS)
        self.bp_press("right", wait=0.6)
        g = self.bp.eval(self.ROWS_JS)
        self.assertGreaterEqual(g["first"], g["top"] - 0.5, f"la primera fila entra bajo la guarda: {g}")
        for _ in range(40):  # Down only moves the focus; it never changes a value
            self.bp.key("down")
            time.sleep(0.12)
        time.sleep(1)
        g = self.bp.eval(self.ROWS_JS)
        self.assertTrue(g["atEnd"], f"no se llegó al final de la página: {g}")
        self.assertLessEqual(g["focusedBottom"], g["bottom"] + 0.5, f"la última fila queda bajo la guarda: {g}")
        self.assertEqual(self.bp.eval(crawl.STATE_JS), state0, "cambió algún valor")


class QuickAccessTitleTest(ScreenCase):
    TITLE_JS = """(() => [...document.querySelectorAll(%s)].filter(t => t.getBoundingClientRect().height > 0)
      .filter(t => !t.parentElement.closest(%s))
      .map(t => {
        // text only: plugin titles carry icon buttons (Decky: store, settings) beside the name
        const rects = [];
        const walk = document.createTreeWalker(t, NodeFilter.SHOW_TEXT);
        for (let n; (n = walk.nextNode());) {
          if (!n.textContent.trim()) continue;
          const range = document.createRange(); range.selectNodeContents(n);
          rects.push(...[...range.getClientRects()].filter(r => r.width > 0));
        }
        const lines = new Set(rects.map(r => Math.round(r.top))).size;
        const cs = getComputedStyle(t), box = t.getBoundingClientRect();
        const pseudo = p => { const c = getComputedStyle(t, p);
          return {content: c.content, w: parseFloat(c.width) || 0, bg: c.backgroundColor}; };
        return {text: t.innerText.trim(), lines, textRight: Math.max(...rects.map(r => r.right)),
                right: box.right - parseFloat(cs.paddingRight), sizes: cs.backgroundSize,
                images: cs.backgroundImage, before: pseudo('::before'), after: pseudo('::after')};
      }))()""" % (json.dumps(names.selector(".quickaccessmenu_Title")),
                  json.dumps(names.selector(".quickaccessmenu_Title")))

    def test_titles_fit_one_square(self):
        seen = []
        # Steam's tab ids: notifications, quick settings, performance, help, soundtracks, Decky
        for tab in (2, 4, 5, 6, 7, 999):
            steam.page(steam.SHARED).eval(f"DFL.Navigation.OpenQuickAccessMenu({tab})")
            time.sleep(1.3)
            for t in steam.page(steam.QAM).eval(self.TITLE_JS):
                seen.append(t["text"])
                # the ruled title may take two lines (white-space: normal since the QAM rework,
                # like the main menu's), never more
                self.assertLessEqual(t["lines"], 2, f"{t['text']!r} ocupa {t['lines']} líneas")
                self.assertLessEqual(t["textRight"], t["right"] + 0.5, f"{t['text']!r} sin margen derecho")
                for p in ("before", "after"):
                    shown = t[p]["content"] not in ("none", "normal") and t[p]["w"] > 0
                    self.assertFalse(shown, f"{t['text']!r}: ::{p} dibuja algo ({t[p]})")
                # since the QAM rework (p3v7) the title is ruled like the main menu's MENÚ: one
                # solid square (the first layer, 13px) before the text, and nothing else solid
                solid = [size.strip() for image, size in zip(layers(t["images"]), t["sizes"].split(","))
                         if image.startswith("linear-gradient(")]
                self.assertEqual(solid, ["13px 13px"], f"{t['text']!r}: capas sólidas {solid}")
            steam.close_side_menus()
            time.sleep(0.6)
        self.assertGreaterEqual(len(seen), 5, f"pocos títulos revisados: {seen}")


class ToastsWindowTest(ScreenCase):
    def test_theme_injected_in_toasts_window(self):
        try:
            toasts = cdp.Page("^notificationtoasts_uid2$")
            paper = toasts.eval("getComputedStyle(document.documentElement).getPropertyValue('--nier-paper')")
        except Exception as exc:  # no such window: CDPError, OSError or a lookup error
            self.skipTest(f"no está la ventana de notificaciones: {exc!r}")
        self.assertEqual(paper.strip().lower(), token("paper"), "base.css no está en la ventana de toasts")
        plate = names.hashes_for("shorttemplates_ShortTemplate")[0]
        injected = toasts.eval("""((h) => [...document.querySelectorAll('style')]
          .some(s => s.textContent.includes('Generated from bigpicture/dev/src/toasts.css') && s.textContent.includes(h)))(%s)"""
                               % json.dumps(plate))
        self.assertTrue(injected, "toasts.css no está inyectado en la ventana de toasts")


class FriendsListTest(ScreenCase):
    NAVY_JS = """(() => {
      const root = document.querySelector('.FriendsListAndChatsSteamDeck');
      if (!root) return null;
      const blue = s => [...s.matchAll(/rgba?\\((\\d+), (\\d+), (\\d+)(?:, ([\\d.]+))?\\)/g)]
        .some(m => (m[4] === undefined || +m[4] > 0.3) && +m[3] - +m[1] > 20 && +m[3] >= +m[2]);
      const bad = [];
      for (const e of [root, ...root.querySelectorAll('*')]) {
        if (!e.checkVisibility() || e.matches('img, svg, svg *')) continue;
        const cs = getComputedStyle(e);
        if (blue(cs.backgroundColor) || blue(cs.backgroundImage))
          bad.push(`${String(e.className).slice(0, 50)} ${cs.backgroundColor} ${cs.backgroundImage.slice(0, 60)}`);
      }
      const list = root.querySelector('.friendlist');
      return {bad, list: list && getComputedStyle(list).backgroundColor};
    })()"""

    def test_friends_list_not_navy(self):
        steam.page(steam.SHARED).eval("DFL.Navigation.OpenQuickAccessMenu(3)")
        time.sleep(2)
        res = steam.page(steam.QAM).eval(self.NAVY_JS)
        self.assertIsNotNone(res, "no se abrió la lista de amigos")
        self.assertIsNotNone(res["list"], "no hay .friendlist")
        # the list shows the panel's paper through (transparent) or is a surface token
        self.assertTrue(res["list"] in ("rgba(0, 0, 0, 0)", "transparent") or
                        any(self._close(res["list"], h) for h in SURFACES), res["list"])
        self.assertEqual(res["bad"], [], "fondos azul marino en amigos")
