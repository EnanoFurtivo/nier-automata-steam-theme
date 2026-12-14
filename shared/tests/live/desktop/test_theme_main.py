"""Main window ("Steam"): the shell (title bar with the root menus, the title-bar buttons and the
window controls, the Supernav tabs STORE / LIBRARY / COMMUNITY / <profile>, the bottom bar),
the library home, the game list and a game's page, each checked against the contract
(tests/live/contract.py) with a screenshot in .shots/live/<date>/, plus the focus bar and the
glitch under the mouse and the keyboard, and the glitch rules of the window's stylesheets.

Read only: the mouse only hovers (Play, Install, the play bar's menu buttons, the Supernav tabs
and the window controls are never clicked). The one click is on a game list row: it only
selects that game (its page opens) and gives the list the keyboard focus, so the arrow keys
reach it. Nothing is typed: the search field is only focused and blurred again. Every test
leaves the window on the route it found it on (DesktopCase.tearDown), menus and Supernav
popups closed and the mouse parked.

The profile tab and the account menu carry the account's name: their failure messages leave
the element's text out (the *Quiet assertions); the palette checks report class names and
colours only."""
import contextlib
import json
import re
import time
import unittest

from shared.tests.live.desktop import driver as desktop
from shared.tests.live.desktop.contract import INK, INK_SOFT, PAPER, PAPER_HI, DesktopCase, close_to

ROW = ".gamelistentry_Container"
ROW_CHILD = ".gamelistentry_GameListEntryContainer"
ROW_SELECTED = ".gamelistentry_Container.gamelistentry_Selected"
ROW_GPFOCUS = ".gamelistentry_Container.gpfocus"
LIST = ".gamelistbar_Container"            # the left column; it takes the keyboard focus
SEARCH = ".gamelistsearchbar_Container input"
NAV_TAB = ".supernav_SuperNavMenu"         # holds :hover; the bar is its .supernav_MenuButton
NAV_BUTTON = ".supernav_MenuButton"
PLAY = ".appactionbutton_PlayButton"
PLAY_LABEL = ".appactionbutton_ButtonText"
PLAY_BAR = ".appdetailsplaysection_PlayBar"
PLAY_MENU = ".appdetailsplaysection_MenuButton"   # settings, info, favourite
SALMON = "#bb9a7e"                        # the favourite star
SCROLL = ".appdetails_ScrollContainer"
HOME = ".libraryhome_LibraryHome"

TEAR_RX = re.compile(r"nier-glitch(?![-\w])")

# Indices (in desktop.rect()'s order, so they work with desktop.hover / click_el) of the
# matches whose centre is on top: not clipped by a scroller (the game list is virtualised and
# keeps rows under the search bar and the bottom bar), not under a modal. `skip`: a selector
# the match must not match (the selected row...).
PICK_JS = r"""((sel, skip) => {
  const els = [...document.querySelectorAll(sel)].filter(e => { const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth &&
           e.checkVisibility({opacityProperty: true, visibilityProperty: true}); });
  const out = [];
  els.forEach((e, i) => { if (skip && e.matches(skip)) return;
    const r = e.getBoundingClientRect(), hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (hit && (hit === e || e.contains(hit))) out.push(i); });
  return out;
})(%s, %s)"""

# Colours painted inside every visible match of a scope: text colours of the elements that own
# text and fill / stroke of the visible SVG shapes (not masks or defs), skipping what sits
# under a CSS filter (the theme tints some glyphs that way) or under another layer. Class
# names only, never the text.
REGION_JS = r"""(sel => {
  const W = innerWidth, H = innerHeight;
  const shown = (e, r) => { const x0 = Math.max(r.left, 0), x1 = Math.min(r.right, W),
                                   y0 = Math.max(r.top, 0), y1 = Math.min(r.bottom, H);
    for (const [fx, fy] of [[0.5, 0.5], [0.2, 0.5], [0.8, 0.5]]) {
      const hit = document.elementFromPoint(x0 + (x1 - x0) * fx, y0 + (y1 - y0) * fy);
      if (hit && (hit === e || e.contains(hit) || hit.contains(e))) return true; }
    return false; };
  const vis = e => { const r = e.getBoundingClientRect();
    return r.width >= 2 && r.height >= 2 && r.bottom > 0 && r.right > 0 && r.top < H && r.left < W &&
           e.checkVisibility({opacityProperty: true, visibilityProperty: true}) && shown(e, r); };
  const filtered = e => { for (let x = e; x && x !== document.documentElement; x = x.parentElement)
    if (getComputedStyle(x).filter !== 'none') return true; return false; };
  const cls = e => String(e.getAttribute('class') || e.tagName).slice(0, 80);
  const out = {roots: 0, texts: [], paints: []};
  for (const root of document.querySelectorAll(sel)) {
    if (!vis(root)) continue;
    out.roots++;
    for (const e of [root, ...root.querySelectorAll('*')]) {
      const tag = e.tagName.toLowerCase();
      if (tag === 'svg') {
        if (!vis(e) || filtered(e)) continue;
        for (const p of e.querySelectorAll('path, circle, rect, polygon, polyline, ellipse, line, text, use')) {
          if (p.closest('defs, mask, clipPath, pattern, symbol, marker') ||
              !p.checkVisibility({opacityProperty: true, visibilityProperty: true})) continue;
          const ps = getComputedStyle(p);
          out.paints.push([cls(e), ps.fill]);
          if (ps.stroke !== 'none' && parseFloat(ps.strokeWidth) > 0) out.paints.push([cls(e), ps.stroke]);
        }
        continue;
      }
      if (e.closest('svg') || ![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
      if (vis(e) && !filtered(e)) out.texts.push([cls(e), getComputedStyle(e).color]);
    }
  }
  return out;
})(%s)"""

# Text colours of the visible matches (secondary labels), class names only.
COLOURS_JS = r"""(sel => [...document.querySelectorAll(sel)].filter(e => { const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && r.bottom > 0 && r.top < innerHeight &&
           e.checkVisibility({opacityProperty: true, visibilityProperty: true}); })
  .map(e => [String(e.getAttribute('class') || e.tagName).slice(0, 80), getComputedStyle(e).color]))(%s)"""

# Scroll the nearest scrollable ancestor-or-self of the first match: 'page' (80% of a screen
# further), 'end', or a scrollTop. Returns the previous scrollTop (null: nothing scrolls).
SCROLL_JS = r"""((sel, to) => {
  let s = document.querySelector(sel);
  while (s && !(s.scrollHeight > s.clientHeight + 20 && /(auto|scroll|overlay)/.test(getComputedStyle(s).overflowY)))
    s = s.parentElement;
  if (!s) return null;
  const before = s.scrollTop;
  s.scrollTop = to === 'page' ? before + s.clientHeight * 0.8 : to === 'end' ? s.scrollHeight : +to;
  return before;
})(%s, %s)"""

# The row that has the keyboard: Steam's .gpfocus if it draws one, else the selected game.
# `key` (the row's text) is only compared, never reported.
KEY_ROW_JS = r"""((row, gp, sel) => {
  const vis = [...document.querySelectorAll(row)].filter(e => { const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && e.checkVisibility(); });
  const e = vis.find(x => x.matches(gp)) || vis.find(x => x.matches(sel));
  return e ? {gpfocus: e.matches(gp), key: (e.innerText || '').trim()} : null;
})(%s, %s, %s)"""


# ------------------------------------------------------------------ colours
def _rgba(s):
    m = re.match(r"rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:[,\s/]+([\d.]+))?", s or "")
    return tuple(float(g) for g in m.groups(default="1")) if m else None


def steam_colour(s, min_alpha=0.25):
    """'azul' / 'gris' when a computed colour is Steam blue / navy or one of Steam's neutral or
    cool greys (white and black included), as the contract classifies them; None otherwise."""
    c = _rgba(s)
    if not c or c[3] < min_alpha:
        return None
    r, g, b = c[:3]
    mx, mn = max(r, g, b), min(r, g, b)
    chroma = mx - mn
    if chroma == 0:
        hue = 0.0
    elif mx == r:
        hue = ((g - b) / chroma * 60) % 360
    elif mx == g:
        hue = ((b - r) / chroma + 2) * 60
    else:
        hue = ((r - g) / chroma + 4) * 60
    if chroma >= 10 and mx >= 8 and 185 <= hue <= 255:
        return "azul"
    if chroma < 40 and (chroma <= 4 or 150 <= hue <= 300):
        return "gris"
    return None


def _lum(c):
    def f(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])


def _hex(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def contrast_on_paper(s):
    """WCAG contrast of a computed colour, its alpha blended over the paper, against the paper."""
    c, paper = _rgba(s), _hex(PAPER)
    if not c:
        return None
    seen = [p * (1 - c[3]) + v * c[3] for v, p in zip(c[:3], paper)]
    hi, lo = sorted((_lum(seen), _lum(paper)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def readable_classes(text):
    """Hashed Steam classes in `text` replaced with their readable names."""
    return re.sub(r"-?[_a-zA-Z][-_a-zA-Z0-9]{12,}", lambda m: desktop.readable(m.group(0)), text)


def _redacted(st):
    return {k: v for k, v in (st or {}).items() if k != "text"}


# ------------------------------------------------------------------ base
class MainWindowCase(DesktopCase):
    """Helpers for the main window. Hover checks assert on `<selector>:hover`, so they test the
    element the pointer really is on (and fail if the hover never registered), whatever order
    the virtualised lists keep their rows in."""

    def go(self, path, ready=None, wait=1.2, timeout=8):
        if desktop.route() != path:
            desktop.navigate(path, wait=wait)
        if ready:
            desktop.wait_for(self.main, f"!!document.querySelector({json.dumps(desktop.selector(ready))})",
                             timeout=timeout)
        desktop.park_mouse(self.main)
        time.sleep(0.3)

    def pick(self, friendly, skip=None):
        """Indices of the matches the pointer can reach (see PICK_JS)."""
        return self.main.eval(PICK_JS % (json.dumps(desktop.selector(friendly)),
                                         json.dumps(desktop.selector(skip)) if skip else "null")) or []

    @contextlib.contextmanager
    def hovering(self, friendly, index, what, settle=0.35):
        """Mouse over the `index`-th match for the block (long enough for Steam's colour
        transitions to end), parked again afterwards."""
        r = desktop.hover(self.main, friendly, index, settle=settle)
        if not r:
            self.fail(f"{what}: no hay un elemento visible para pasar el mouse")
        try:
            held = self.main.eval(f"!!document.querySelector({json.dumps(desktop.selector(friendly + ':hover'))})")
            self.assertTrue(held, f"{what}: el mouse no quedó sobre el elemento")
            yield r
        finally:
            desktop.park_mouse(self.main)
            time.sleep(0.15)

    def hover_bar(self, friendly, index, what):
        """Mouse over an item the theme gives no glitch: the ink bar with cream text, no
        outline (DesktopCase.hover_check, asserted on the hovered element itself)."""
        with self.hovering(friendly, index, what):
            held = friendly + ":hover"
            self.assertBar(self.main, held, what=f"{what} (mouse)")
            self.assertNoOutline(self.main, held, what=f"{what} (mouse)")

    # private variants: messages without the element's text (account and profile names)
    def assertBarQuiet(self, friendly, what, bgs=(INK,), color=PAPER_HI):
        st = _redacted(self.state(self.main, friendly))
        self.assertTrue(st, f"{what}: no hay un elemento visible")
        self.assertTrue(any(close_to(st["bg"], b) for b in bgs) and close_to(st["color"], color),
                        f"{what}: sin barra de tinta y texto crema: {st}")
        return st

    def assertGlitchOnChildQuiet(self, friendly, what):
        st = _redacted(self.state(self.main, friendly))
        self.assertTrue(st, f"{what}: no hay un elemento visible")
        self.assertEqual(st["self"], [], f"{what}: el glitch corre sobre el elemento que tiene :hover: {st}")
        self.assertTrue(any(TEAR_RX.search(k) for k in st["kids"]), f"{what}: ningún hijo corre el desgarro: {st}")
        return st

    def assertPalette(self, scope, what):
        """Inside every visible `scope`: no text and no icon left in Steam's blue or greys
        (translucent white text included, which the contract's contrast pass skips)."""
        data = self.main.eval(REGION_JS % json.dumps(desktop.selector(scope))) or {}
        self.assertGreater(data.get("roots", 0), 0, f"{what}: no está a la vista")
        bad = []
        for kind, rows, alpha in (("texto", data["texts"], 0.15), ("ícono", data["paints"], 0.25)):
            for cls, colour in rows:
                verdict = steam_colour(colour, alpha)
                if verdict:
                    bad.append(f"{kind} {verdict} {colour} en {readable_classes(cls)}")
        self.assertEqual(sorted(set(bad)), [], f"{what}: colores de Steam sin estilo")

    def assertReadable(self, friendly, what):
        """Every visible match reads at least as well as ink-soft would on the paper (its own
        alpha counted: rgba(255,255,255,.3) labels are not readable)."""
        rows = self.main.eval(COLOURS_JS % json.dumps(desktop.selector(friendly))) or []
        need = 0.85 * contrast_on_paper(f"rgb{_hex(INK_SOFT)}")
        bad = [f"{colour} {contrast_on_paper(colour):.2f}:1 en {readable_classes(cls)}"
               for cls, colour in rows if (contrast_on_paper(colour) or 0) < need or steam_colour(colour, 0.15)]
        self.assertEqual(sorted(set(bad)), [], f"{what}: texto secundario ilegible o en gris/blanco de Steam "
                                               f"(mínimo {need:.2f}:1 sobre el papel)")
        return rows

    @contextlib.contextmanager
    def scrolled(self, friendly, to):
        """The scroller holding `friendly` moved for the block, put back afterwards."""
        sel = json.dumps(desktop.selector(friendly))
        before = self.main.eval(SCROLL_JS % (sel, json.dumps(to)))
        if before is None:
            self.skipTest(f"{friendly}: no hay nada para desplazar")
        time.sleep(1.0)
        try:
            yield
        finally:
            self.main.eval(SCROLL_JS % (sel, json.dumps(before)))
            time.sleep(0.3)


# ------------------------------------------------------------------ shell
class ShellTest(MainWindowCase):
    """Title bar, Supernav tabs, window controls and bottom bar (on the library home)."""

    def setUp(self):
        super().setUp()
        self.go("/library/home", ready=".steamdesktop_TopBar")

    def test_bars_in_palette(self):
        """The top and bottom bars are translucent strips over the paper (no Steam navy), and
        no text or icon in them is left in Steam's blue or greys (root menus, title-bar
        buttons, window controls, Supernav tabs and arrows, Add a Game / downloads / Friends)."""
        for bar, name in ((".steamdesktop_TopBar", "barra superior"),
                          (".bottombar_BottomBarContainer", "barra inferior")):
            st = self.state(self.main, bar)
            self.assertIsNotNone(st, f"{name}: no está a la vista")
            self.assertIsNone(steam_colour(st["bg"]), f"{name}: fondo de Steam {st['bg']}")
        for scope, name in ((".steamdesktop_TitleBar", "barra de título"),
                            (".steamdesktop_SuperNavBar", "barra de navegación"),
                            (".bottombar_BottomBar", "barra inferior")):
            with self.subTest(zona=name):
                self.assertPalette(scope, name)

    def test_selected_tab(self):
        """On a library route the LIBRARY tab is the open page: the ink bar on its button and
        the glitch on that button, not on the tab (the selected state counts as keyboard
        focus for the glitch rule). Mouse parked."""
        self.require_glitch()
        sel = f"{NAV_TAB}.supernav_Selected"
        self.assertBarQuiet(f"{sel} {NAV_BUTTON}", "pestaña de la página abierta")
        self.assertGlitchOnChildQuiet(sel, "pestaña de la página abierta")
        self.assertNoOutline(self.main, f"{sel} {NAV_BUTTON}", what="pestaña de la página abierta")

    def test_supernav_tabs_hover(self):
        """Each Supernav tab under the mouse: its button is the ink bar with cream text and
        runs the glitch; the tab, which holds :hover, does not. (The Supernav popup each one
        opens is closed again; the popups themselves are another test's.)"""
        self.require_glitch()
        tabs = self.pick(NAV_TAB)
        self.assertGreaterEqual(len(tabs), 3, f"pocas pestañas en la barra de navegación: {len(tabs)}")
        for n, i in enumerate(tabs):
            with self.subTest(pestaña=n):
                what = f"pestaña {n + 1} de la barra de navegación"
                try:
                    with self.hovering(NAV_TAB, i, what):
                        held = f"{NAV_TAB}:hover"
                        self.assertBarQuiet(f"{held} {NAV_BUTTON}", f"{what} (mouse)")
                        self.assertGlitchOnChildQuiet(held, f"{what} (mouse)")
                        self.assertNoOutline(self.main, f"{held} {NAV_BUTTON}", what=f"{what} (mouse)")
                finally:
                    self.close_menus()
                    time.sleep(0.3)

    def test_title_bar_hover(self):
        """Root menus (Steam, View, Friends, Games, Help), the title-bar buttons, the account
        menu and the window controls: the ink bar with cream text under the mouse (the theme
        gives them no glitch). Nothing is clicked."""
        groups = ((".rootmenu_RootMenuButton", "menú raíz", 4),
                  (".titlebarcontrols_Button", "botón de la barra de título", 1),
                  (".steamdesktop_WindowControls .title-bar-actions > *", "control de la ventana", 1))
        for friendly, name, least in groups:
            found = self.pick(friendly)
            self.assertGreaterEqual(len(found), least, f"{name}: se encontraron {len(found)}")
            for n, i in enumerate(found):
                with self.subTest(elemento=f"{name} {n + 1}"):
                    self.hover_bar(friendly, i, f"{name} {n + 1}")
        account = ".titlebarcontrols_AccountMenu"
        with self.subTest(elemento="menú de la cuenta"):
            found = self.pick(account)
            if not found:
                self.skipTest("no hay menú de la cuenta en la barra de título")
            with self.hovering(account, found[0], "menú de la cuenta"):
                self.assertBarQuiet(f"{account}:hover", "menú de la cuenta (mouse)")
                self.assertNoOutline(self.main, f"{account}:hover", what="menú de la cuenta (mouse)")

    def test_bottom_bar_hover(self):
        """Add a Game, the download status and Friends & Chat: the ink bar with cream text
        under the mouse. Nothing is clicked."""
        for friendly, name in ((".bottombar_AddGameButton", "agregar un juego"),
                               (".bottombar_DownloadStatus", "estado de descargas"),
                               (".bottombar_FriendsButton", "amigos y chat")):
            with self.subTest(elemento=name):
                found = self.pick(friendly)
                if not found:
                    self.skipTest(f"{name}: no está en la barra inferior")
                self.hover_bar(friendly, found[0], name)


# ------------------------------------------------------------------ library home
class LibraryHomeTest(MainWindowCase):
    def setUp(self):
        super().setUp()
        self.go("/library/home", ready=HOME, wait=1.5)

    def test_home(self):
        """The library home at the top (What's New, the first shelf: recent games): the whole
        window against the contract, shell and game list included; Home is the ink bar."""
        self.check_surface(self.main, "biblioteca inicio")
        self.assertBar(self.main, ".gamelisthome_Bar.gamelisthome_Selected", what="botón Inicio (página abierta)")

    def test_shelves(self):
        """Scrolled a screen down: the showcases / shelves, against the contract."""
        with self.scrolled(HOME, "page"):
            self.check_surface(self.main, "biblioteca inicio estanterías")

    def test_shelf_header_and_news_hover(self):
        """A shelf's name (a dropdown drawn as a heading) and a What's New game chip: the ink
        bar with cream text under the mouse. Nothing is clicked."""
        heads = ".libraryhomeshowcases_ShowcaseHeader .DialogDropDown"
        chip = ".libraryhomenewupdates_GameIconAndName"
        found_heads, found_chips = self.pick(heads), self.pick(chip)
        if not found_heads and not found_chips:
            self.skipTest("ni estanterías ni Novedades a la vista")
        if found_heads:
            with self.subTest(elemento="título de estantería"):
                self.hover_bar(heads, found_heads[0], "título de estantería")
        if found_chips:
            with self.subTest(elemento="juego en Novedades"):
                with self.hovering(chip, found_chips[0], "juego en Novedades"):
                    st = self.state(self.main, f"{chip}:hover")
                    self.assertTrue(st and close_to(st["bg"], INK),
                                    f"juego en Novedades (mouse): sin barra de tinta: {st and st['bg']}")
                    name = self.state(self.main, f"{chip}:hover .libraryhomenewupdates_GameName")
                    if name:
                        self.assertTrue(close_to(name["color"], PAPER_HI),
                                        f"juego en Novedades (mouse): el nombre no es crema: {name['color']}")


# ------------------------------------------------------------------ game list
class GameListTest(MainWindowCase):
    """The left column: home bar, view dropdown, search, collections and games."""

    def setUp(self):
        super().setUp()
        self.go("/library/home", ready=ROW, wait=1.5)

    def test_list_in_palette(self):
        """Every text and icon of the column in the palette: section headers, rows, the
        download circles of updating games, the filter and advanced-search icons."""
        self.assertPalette(LIST, "lista de juegos")

    def test_row_hover(self):
        """A game row under the mouse: the ink bar with cream text; the tear runs on its
        content (.gamelistentry_GameListEntryContainer), never on the row, which holds
        :hover."""
        self.require_glitch()
        rows = self.pick(ROW, skip=ROW_SELECTED)
        if not rows:
            self.skipTest("no hay una fila de juego visible en la lista")
        what = "fila de juego (mouse)"
        with self.hovering(ROW, rows[0], "fila de juego"):
            held = f"{ROW}:hover"
            self.assertBar(self.main, held, what=what)
            self.assertGlitchOnChild(self.main, held, what=what)
            st = self.state(self.main, f"{held} {ROW_CHILD}")
            self.assertIsNotNone(st, f"{what}: sin .gamelistentry_GameListEntryContainer")
            self.assertIn("nier-glitch", st["self"], f"{what}: el contenido de la fila no corre el desgarro")
            self.assertNoOutline(self.main, held, what=what)

    def test_keyboard_moves_the_bar(self):
        """A click on a row selects that game (its page opens) and gives the list the keyboard,
        as a user does; with the mouse parked, the selected row is the bar with the glitch on
        its content. Arrow down: the next row (Steam's .gpfocus or the newly selected game)
        takes the bar and the glitch, without a focus ring on it or on the list."""
        self.require_glitch()
        m = self.main
        rows = self.pick(ROW, skip=ROW_SELECTED)
        if not rows:
            self.skipTest("no hay una fila de juego visible en la lista")
        desktop.click_el(m, ROW, rows[0])
        time.sleep(1.2)
        desktop.park_mouse(m)
        time.sleep(0.3)
        key_row = KEY_ROW_JS % (json.dumps(desktop.selector(ROW)), json.dumps(desktop.selector(ROW_GPFOCUS)),
                                json.dumps(desktop.selector(ROW_SELECTED)))
        start = m.eval(key_row)
        self.assertIsNotNone(start, "el clic no dejó ninguna fila seleccionada")
        sel = ROW_GPFOCUS if start["gpfocus"] else ROW_SELECTED
        self.assertBar(m, sel, what="fila seleccionada (sin mouse)")
        self.assertGlitchOnChild(m, sel, what="fila seleccionada (sin mouse)")
        # the game page may take the focus while it opens: hand it back to the list
        lst = json.dumps(desktop.selector(LIST))
        if not m.eval(f"!!document.activeElement?.closest({lst})"):
            m.eval(f"document.querySelector({lst})?.focus()")
        desktop.press(m, "down")
        time.sleep(1.0)
        now = m.eval(key_row)
        if not now or now["key"] == start["key"]:
            self.skipTest("la flecha abajo no movió la selección de la lista (¿el foco no quedó en la lista?)")
        sel = ROW_GPFOCUS if now["gpfocus"] else ROW_SELECTED
        what = "fila elegida con el teclado"
        self.assertBar(m, sel, what=what)
        st = self.assertGlitchOnChild(m, sel, what=what)
        self.assertTrue(any(TEAR_RX.search(k) for k in st["kids"]), f"{what}: el desgarro no corre en ningún hijo")
        self.assertNoOutline(m, sel, what=what)
        if m.eval("!!document.querySelector(':focus')"):
            self.assertNoOutline(m, ":focus", what="elemento con el foco del teclado")

    def test_search_focus(self):
        """The search field focused (nothing typed): no focus ring other than the palette's,
        on it or its frame, and no Steam blue in its background or ring."""
        m = self.main
        if not desktop.rect(m, SEARCH):
            self.skipTest("el buscador de la lista no está a la vista")
        sel = json.dumps(desktop.selector(SEARCH))
        value = m.eval(f"document.querySelector({sel}).value")
        stack = contextlib.ExitStack()
        stack.enter_context(desktop.focused_window(m))
        self.addCleanup(stack.close)
        m.eval(f"document.querySelector({sel}).focus()")
        try:
            desktop.wait_for(m, f"document.activeElement === document.querySelector({sel})", timeout=2)
            time.sleep(0.3)
            focused = f"{SEARCH}:focus"
            st = self.assertNoOutline(m, focused, what="buscador con el foco")
            self.assertIsNone(steam_colour(st["bg"]), f"buscador con el foco: fondo de Steam {st['bg']}")
            for frame in (".gamelistsearchbar_Container", ".gamelistsearchbar_Container :has(> input)"):
                self.assertNoOutline(m, frame, what="marco del buscador con el foco")
            ring = m.eval(f"getComputedStyle(document.querySelector({sel})).boxShadow")
            blue = [c for c in re.findall(r"rgba?\([^)]+\)", ring or "") if steam_colour(c) == "azul"]
            self.assertEqual(blue, [], f"buscador con el foco: anillo azul de Steam {ring}")
            self.assertEqual(m.eval(f"document.querySelector({sel}).value"), value, "cambió el texto del buscador")
        finally:
            m.eval("document.activeElement && document.activeElement.blur && document.activeElement.blur()")


# ------------------------------------------------------------------ game page
class GamePageTest(MainWindowCase):
    """A game's page (the first installed game, else the first owned one)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.appid = desktop.first_owned_app()
        if cls.appid is None:
            raise unittest.SkipTest("la cuenta no tiene juegos")

    def setUp(self):
        super().setUp()
        self.go(f"/library/app/{self.appid}", ready=PLAY_BAR, wait=2.5)

    def test_top(self):
        """Hero art and play bar: the whole window against the contract; the play bar sits on
        the paper (not Steam's dark glass), its labels read as ink, its icons are in the
        palette."""
        data = self.check_surface(self.main, "juego arriba")
        hero = desktop.rect(self.main, ".sharedappdetailsheader_TopCapsule")
        self.assertTrue(hero, "sin el arte de cabecera")
        # an image (img or background) at least half as wide as the hero, inside it
        top, bottom = hero["y"] - hero["h"] / 2, hero["y"] + hero["h"] / 2
        art = [b for b in data["images"] if b[2] - b[0] >= hero["w"] / 2 and b[1] < bottom and b[3] > top]
        self.assertTrue(art, "el arte de cabecera no se dibujó")
        bar = self.state(self.main, PLAY_BAR)
        self.assertIsNotNone(bar, "la barra de juego no está a la vista")
        bg = _rgba(bar["bg"])
        self.assertTrue(bg and bg[3] > 0.9 and _lum(bg[:3]) > 0.3,
                        f"la barra de juego no está sobre el papel: {bar['bg']}")
        self.assertReadable(".appdetailsplaysection_PlayBarLabel", "etiquetas de la barra de juego")
        self.assertReadable(".appdetailsplaysection_PlayBarDetailLabel", "detalles de la barra de juego")
        self.assertPalette(PLAY_BAR, "barra de juego")

    def test_play_button_hover(self):
        """The Play (Install / Update) button under the mouse, never clicked: still the ink
        block with a cream label; the label tears, the button (it holds :hover) does not."""
        self.require_glitch()
        found = self.pick(PLAY)
        if not found:
            self.skipTest("no hay un botón de jugar a la vista")
        with self.hovering(PLAY, found[0], "botón Jugar"):
            held = f"{PLAY}:hover"
            self.assertBarQuiet(held, "botón Jugar (mouse)", bgs=(INK, INK_SOFT))
            st = self.assertGlitchOnChild(self.main, held, what="botón Jugar (mouse)")
            label = self.state(self.main, f"{held} {PLAY_LABEL}")
            self.assertIsNotNone(label, "botón Jugar: sin .appactionbutton_ButtonText")
            self.assertIn("nier-glitch", label["self"], f"botón Jugar (mouse): la etiqueta no se desgarra: {st['kids']}")
            self.assertTrue(close_to(label["color"], PAPER_HI), f"botón Jugar (mouse): etiqueta no crema {label['color']}")
            self.assertNoOutline(self.main, held, what="botón Jugar (mouse)")

    def test_play_bar_buttons_hover(self):
        """Settings, info and favourite at the right of the play bar: the ink square under the
        mouse with a cream icon (never clicked)."""
        found = self.pick(PLAY_MENU)
        if not found:
            self.skipTest("no hay botones en la barra de juego")
        for n, i in enumerate(found):
            with self.subTest(botón=n + 1):
                what = f"botón {n + 1} de la barra de juego"
                with self.hovering(PLAY_MENU, i, what):
                    held = f"{PLAY_MENU}:hover"
                    st = self.state(self.main, held)
                    self.assertTrue(st and close_to(st["bg"], INK), f"{what} (mouse): sin fondo de tinta {st and st['bg']}")
                    data = self.main.eval(REGION_JS % json.dumps(desktop.selector(held))) or {}
                    paints = {c for _, c in data.get("paints", []) if (_rgba(c) or (0, 0, 0, 0))[3] >= 0.25}
                    self.assertTrue(paints, f"{what} (mouse): sin ícono")
                    # cream on the ink; a favourite keeps its salmon star
                    off = sorted(c for c in paints if not (close_to(c, PAPER_HI, 14) or close_to(c, SALMON, 14)))
                    self.assertEqual(off, [], f"{what} (mouse): ícono que no es crema sobre la tinta")
                    self.assertNoOutline(self.main, held, what=f"{what} (mouse)")

    def test_sections_below(self):
        """Scrolled a screen down (links, game info, achievements, friends, notes) and to the
        end (the activity feed): the contract, and the play bar that stays on top while
        scrolled reads as ink as well."""
        with self.scrolled(SCROLL, "page"):
            self.check_surface(self.main, "juego secciones")
            self.assertReadable(".appdetailsplaysection_PlayBarLabel", "etiquetas de la barra de juego (desplazada)")
            if self.pick(PLAY_BAR):
                self.assertPalette(PLAY_BAR, "barra de juego (desplazada)")
        with self.scrolled(SCROLL, "end"):
            self.check_surface(self.main, "juego al final")


# ------------------------------------------------------------------ glitch rules
class GlitchRulesTest(MainWindowCase):
    def test_rules(self):
        """The glitch rules of the stylesheets the main window loaded: never on the element
        that holds :hover, never on the mouse alone."""
        self.assertGlitchRules(self.main, "ventana principal")


if __name__ == "__main__":
    unittest.main()
