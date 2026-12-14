"""The store web view (CSS Loader tab `storepages`: store.steampowered.com shown inside the main
window), themed by store.css and generated/store-assets.css on top of base.css/controls.css.

- home: the store's menu bar and search box, the big capsule carousel and its page markers,
  the tab section (New & Trending, Top Sellers...): section tabs and rows take the ink bar,
  rows the glitch too, on hover and on keyboard focus;
- an app page of a free, public game: header, highlights, tags, purchase area, sidebar,
  reviews and footer; secondary text readable, Steam's sprite icons printed in the palette;
- search results: rows on hover and on keyboard focus;
- the glitch rules of the stylesheets the store loaded.

The store is Valve's web site: plain, unhashed classes. desktop.selector() takes any
`.word_word` token for a client class and fails on it (`tab_item`, `app_tag`...), so store
classes are written here as attribute selectors (`classes("tab_item")` -> `[class~="tab_item"]`),
which it leaves alone.

Every test restores what it changed: the store web view goes back to the URL and scroll it
had, keyboard focus is dropped, the mouse is parked, and DesktopCase.tearDown returns the main
window to its starting route. Nothing is ever clicked: the pages are opened with
location.assign, rows are hovered and focused with Tab only. Text is never matched (the store
may be in any language).
"""
import json
import re
import time
import unittest

from shared.tests.live.desktop import driver as desktop
from shared.tests.live.desktop.contract import DesktopCase, INK, INK_SOFT, PAPER_HI, close_to

PAPER_LT = "#e0dac1"                                   # base.css --nier-paper-lt: input fields

cdp = desktop.cdp

STORE_URL = desktop.STORE_URL
APP_ID = 570                                       # Dota 2: free to play, public, no age gate
APP_URL = f"{STORE_URL}app/{APP_ID}/"
SEARCH_URL = f"{STORE_URL}search/?term=nier"

# Minimum share of paper among the pixels of a screenful that are not images (capsules,
# screenshots, videos and sprite icons are left out by the contract). store.css lays the paper
# once on <html> and makes every Steam panel, band and gradient transparent, so what is not
# paper is ink: text, the ink bar of the previewed row, the buy buttons, rules; plus the
# vignette's darkest corners. A text-dense screenful (rows of names, tags and prices) stays
# well above half paper; Steam's navy panels coming back on half the page would not.
PAPER_MIN = 0.45
# the reviews are the densest text of the store (paragraphs, counts, dates on every box)
PAPER_MIN_REVIEWS = 0.40


def classes(*names):
    """Selector of an element carrying every class in `names`, in a form desktop.selector()
    does not try to translate."""
    return "".join(f'[class~="{n}"]' for n in names)


# store home (checked on the public HTML of the pages, December 2026)
NAV = '[data-featuretarget="store-menu-v7"]'          # the store's menu bar (React, hashed classes)
# its search box (seen live: the only text input inside NAV); #store_nav_search_term is the old one
SEARCH_INPUT = f':is({NAV} input[type="text"], #store_nav_search_term)'
MAIN_CAROUSEL = "#home_maincap_v7"                     # Featured & Recommended
CAROUSEL_THUMBS = f"{MAIN_CAROUSEL} {classes('carousel_thumbs')} > div"
TABS_SECTION = f"{classes('tabs_menu_ctn')}, #home_tabs_row"   # tab buttons, then the rows
TAB_BUTTON = f"a{classes('home_tab_button')}"           # New & Trending, Top Sellers... (never clicked)
# the rows are a.tab_row_item today (title in .tab_item_title); .tab_item is the older name.
# home.js previews one row and marks it .focus: the first one at load, then the last one that
# took hover, focus or gamepad focus.
TAB_ITEM = f":is({classes('tab_row_item')}, {classes('tab_item')})"
# app page
PURCHASE = classes("game_area_purchase_game")
BUY_BUTTON = f"{PURCHASE} a:is({classes('btn_green_steamui')}, {classes('btn_blue_steamui')})"
SIDEBAR = "#category_block"                            # features list (sprite icons + labels)
REVIEWS = "#app_reviews_hash"                          # filled by React once reached
FOOTER = "#footer"                                     # Valve and Steam logos (SVG), legal links
APP_TAG = classes("app_tag")
SECONDARY = (                                          # store.css: ink-soft (or ink) text
    ".glance_ctn .subtitle, .release_date .date, .dev_row .subtitle, .user_reviews_count, "
    ".tab_item_details, .tab_item_release_date, .search_released, .responsive_secondrow")
SPRITE_ICONS = (                                       # Steam's pictures used as icons
    "#category_block .game_area_details_specs_ctn .icon img, "
    ".game_area_purchase_platform .platform_img")
# search
SEARCH_ROWS = "#search_resultsRows"
SEARCH_ROW = classes("search_result_row")

# index (as contract.STATE_JS counts: visible matches, in the viewport or not) of the match
# that holds the element at a point / the keyboard focus
INDEX_AT_JS = r"""((sel, x, y) => {
  const els = [...document.querySelectorAll(sel)].filter(e => { const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && e.checkVisibility(); });
  const hit = document.elementFromPoint(x, y);
  return hit ? els.findIndex(e => e === hit || e.contains(hit)) : -1;
})(%s, %s, %s)"""
FOCUS_INDEX_JS = r"""((sel) => {
  const els = [...document.querySelectorAll(sel)].filter(e => { const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && e.checkVisibility(); });
  const a = document.activeElement;
  return a && a !== document.body ? els.findIndex(e => e === a || e.contains(a)) : -1;
})(%s)"""
# script focus on the `i`-th match inside the viewport (the row before the one Tab will reach)
FOCUS_JS = r"""((sel, i) => {
  const els = [...document.querySelectorAll(sel)].filter(e => { const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && r.top >= 0 && r.bottom <= innerHeight && e.checkVisibility(); });
  const e = els[i]; if (!e) return false;
  e.focus({preventScroll: true}); return document.activeElement === e;
})(%s, %d)"""
# colours of the text inside a row: [text, colour] of every visible element with its own text
ROW_TEXT_JS = r"""((sel, i) => {
  const els = [...document.querySelectorAll(sel)].filter(e => { const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && e.checkVisibility(); });
  const row = els[i]; if (!row) return null;
  return [row, ...row.querySelectorAll('*')].filter(e => e.checkVisibility({opacityProperty: true}) &&
      [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()))
    .map(e => [(typeof e.className === 'string' && e.className ? e.className : e.tagName).slice(0, 50),
               getComputedStyle(e).color]);
})(%s, %d)"""
# computed colour of every visible element matching a selector (anywhere on the page)
COLOURS_JS = r"""((sel) => [...document.querySelectorAll(sel)]
  .filter(e => e.checkVisibility({opacityProperty: true, visibilityProperty: true}) &&
               (e.innerText || '').trim())
  .map(e => [(typeof e.className === 'string' && e.className ? e.className : e.tagName).slice(0, 50),
             getComputedStyle(e).color]))(%s)"""
# filter of every sprite icon: [class/src tail, filter, own or inherited from an ancestor]
FILTERS_JS = r"""((sel) => [...document.querySelectorAll(sel)]
  .filter(e => e.checkVisibility({opacityProperty: true, visibilityProperty: true}))
  .map(e => { let f = 'none';
    for (let x = e; x && f === 'none'; x = x.parentElement) f = getComputedStyle(x).filter;
    const name = (typeof e.className === 'string' && e.className) ? e.className : (e.getAttribute('src') || e.tagName).split('/').pop();
    return [name.slice(0, 50), f]; }))(%s)"""


def alpha(rgb):
    """Alpha of a computed `rgb(...)` / `rgba(...)` colour (1 when it has none)."""
    m = re.match(r"rgba?\(([^)]*)\)", rgb or "")
    parts = re.split(r"[,\s/]+", m.group(1).strip()) if m else []
    return float(parts[3]) if len(parts) > 3 else 1.0


def scroll_to(page, css, top=80):
    """Scroll the page so the first visible match starts `top` px below the viewport's top;
    False when there is none."""
    ok = page.eval(f"""(() => {{
      const e = [...document.querySelectorAll({json.dumps(css)})].find(x => x.checkVisibility());
      if (!e) return false;
      scrollTo(0, Math.max(0, scrollY + e.getBoundingClientRect().top - {top})); return true; }})()""")
    time.sleep(0.6)                                    # lazy images and the store's scroll handlers
    return ok


def goto(page, url, ready="true", timeout=25):
    """Open `url` in the store web view (location.assign) and wait until the new document is
    loaded and `ready` (JS) holds. Redirects are fine (app/570/ -> app/570/Dota_2/)."""
    origin = page.eval("performance.timeOrigin")
    try:
        page.eval(f"location.assign({json.dumps(url)}); 1")
    except cdp.CDPError:                               # the old document went away mid-reply
        pass
    desktop.wait_for(page, f"performance.timeOrigin !== {origin!r} && document.readyState === 'complete' "
                           f"&& !!({ready})", timeout)
    time.sleep(1.0)                                    # the store's scripts fill the page after load


class StoreCase(DesktopCase):
    """The store web view shown and themed; it goes back to the URL and scroll it had."""

    # the page each test opens (None: the store as it is, home if it was not shown)
    url = None
    ready = "true"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store = desktop.store()
        # the Cuadrícula grid is part of the contract only while the option is on
        cls.grid = desktop.get_patch("Cuadrícula") != "No"

    def setUp(self):
        super().setUp()                                # remembers the main window's route
        self._href, self._scroll = None, 0
        try:
            self.show_store()
        except BaseException:                          # skip or failure: unittest runs no tearDown
            try:
                self.tearDown()
            except Exception:
                pass
            raise

    def show_store(self):
        """The store shown in the main window, on this class's page."""
        if self.store.exists() and desktop.visible(self.store):
            self._href = self.store.eval("location.href")
            self._scroll = self.store.eval("scrollY")
        else:
            if self.store.exists():                    # alive but hidden: back to this URL after
                self._href = self.store.eval("location.href")
            desktop.open_store()
            desktop.wait_for(self.store, "document.readyState === 'complete' && document.visibilityState === 'visible'", 20)
            self._href = self._href or self.store.eval("location.href")
            self._scroll = 0
        if not self.store.eval("getComputedStyle(document.documentElement).getPropertyValue('--nier-paper').trim()"):
            self.fail("el tema no está inyectado en la tienda (pestaña storepages de CSS Loader)")
        if self.url and self.store.eval("location.href") != self.url:
            goto(self.store, self.url, self.ready)
            if self.store.eval("location.pathname.startsWith('/agecheck')"):
                self.skipTest(f"la tienda pide verificar la edad en {self.url}")
        else:
            desktop.wait_for(self.store, self.ready, 15)
        desktop.park_mouse(self.store)

    def tearDown(self):
        errors = []
        steps = (("foco", lambda: self.store.eval("document.activeElement?.blur(); 1")),
                 ("mouse en la tienda", lambda: desktop.park_mouse(self.store)),
                 ("url de la tienda", self.restore_store))
        for label, step in steps:
            try:
                step()
            except Exception as exc:
                errors.append(f"{label}: {exc!r}")
        try:
            super().tearDown()
        except Exception as exc:
            errors.append(str(exc))
        if errors:
            raise RuntimeError("falló la limpieza del tearDown: " + "; ".join(errors))

    def restore_store(self):
        if not self._href or not self.store.exists():
            return
        if self.store.eval("location.href") != self._href:
            goto(self.store, self._href)
        self.store.eval(f"scrollTo(0, {int(self._scroll or 0)}); 1")

    # ---------------------------------------------------------------- helpers
    def surface(self, name, paper=PAPER_MIN, **kw):
        desktop.park_mouse(self.store)
        return self.check_surface(self.store, name, grid=self.grid, paper=paper, **kw)

    def assertRowBar(self, sel, index, what):
        """The row is the ink bar and the text in it is cream. (contract.assertBar reads the
        row's own colour: store rows are links whose text sits in children, and the link
        itself keeps store.css's ink.)"""
        st = self.state(self.store, sel, index)
        self.assertIsNotNone(st, f"{what}: no hay un elemento visible")
        self.assertTrue(close_to(st["bg"], INK), f"{what}: la fila no es la barra de tinta: {st}")
        texts = self.store.eval(ROW_TEXT_JS % (json.dumps(sel), index)) or []
        pale = [t for t in texts if not close_to(t[1], PAPER_HI)]
        self.assertEqual(pale, [], f"{what}: texto que no es crema sobre la barra: {pale[:6]}")
        return st

    def hover_row(self, sel, what, index=0):
        """Mouse over the `index`-th match inside the viewport; returns its index as
        contract.STATE_JS counts (visible matches anywhere on the page)."""
        r = desktop.hover(self.store, sel, index, settle=0.15)
        if not r:
            self.fail(f"{what}: no hay un elemento visible para pasar el mouse")
        i = self.store.eval(INDEX_AT_JS % (json.dumps(sel), r["x"], r["y"]))
        self.assertGreaterEqual(i, 0, f"{what}: el mouse no quedó sobre la fila: {r}")
        return i

    def tab_onto(self, sel, what, start=0):
        """Keyboard focus onto a row with the Tab key: the `start`-th row inside the viewport
        takes script focus, then Tab is pressed until the focus is on a later row. Returns
        that row's index as contract.STATE_JS counts."""
        desktop.park_mouse(self.store)
        before = self.store.eval(FOCUS_JS % (json.dumps(sel), start))
        self.assertTrue(before, f"{what}: no hay una fila visible para empezar con el teclado")
        first = self.store.eval(FOCUS_INDEX_JS % json.dumps(sel))
        for _ in range(8):
            desktop.press(self.store, "tab")
            time.sleep(0.12)
            i = self.store.eval(FOCUS_INDEX_JS % json.dumps(sel))
            if i >= 0 and i != first:
                time.sleep(0.1)
                return i
        self.fail(f"{what}: Tab no llevó el foco a la fila siguiente")

    def row_checks(self, sel, index, what, glitch=True):
        """The ink bar, the glitch on a child (not the row) and no foreign outline, each one
        reported on its own."""
        with self.subTest(what=what, check="barra"):
            self.assertRowBar(sel, index, what)
        if glitch:
            with self.subTest(what=what, check="glitch"):
                self.assertGlitchOnChild(self.store, sel, index, what=what)
        with self.subTest(what=what, check="contorno"):
            self.assertNoOutline(self.store, sel, index, what=what)

    def glitch_on(self):
        try:
            return desktop.get_patch("Glitch al enfocar") == "Yes"
        except KeyError:
            return False


# ====================================================================== home
class StoreHomeTest(StoreCase):
    url = STORE_URL
    ready = f"document.querySelector({json.dumps(TAB_ITEM)})"

    def test_top_screenful(self):
        """Menu bar, search box and the big capsule carousel keep the contract."""
        self.store.eval("scrollTo(0, 0); 1")
        time.sleep(0.4)
        self.assertTrue(self.store.eval(f"!!document.querySelector({json.dumps(NAV)})"),
                        "no se encontró la barra de menú de la tienda")
        self.surface("inicio arriba")

    def test_search_box_focus(self):
        """The menu bar's search box with keyboard focus (a text field shows :focus-visible
        on script focus too): no Chromium ring or Steam outline on it or around it, the
        theme's light paper field with ink text. Nothing is typed."""
        self.store.eval("scrollTo(0, 0); 1")
        ok = self.store.eval(f"""(() => {{ const e = document.querySelector({json.dumps(SEARCH_INPUT)});
          if (!e) return false; e.focus({{preventScroll: true}}); return document.activeElement === e; }})()""")
        self.assertTrue(ok, "no se pudo enfocar el buscador de la tienda")
        time.sleep(0.3)
        with self.subTest(check="campo"):
            st = self.assertNoOutline(self.store, SEARCH_INPUT, what="buscador enfocado")
            self.assertTrue(close_to(st["bg"], PAPER_LT), f"buscador enfocado: fondo que no es paper-lt: {st}")
            self.assertTrue(close_to(st["color"], INK), f"buscador enfocado: texto que no es tinta: {st}")
        with self.subTest(check="pantalla"):   # the menu bar's own focus frame, if any
            self.surface("inicio buscador enfocado")

    def test_carousel_markers(self):
        """The carousel's page markers survive store.css dropping every Steam background: each
        one is drawn (background, border or shadow), and the current one differs from the rest."""
        scroll_to(self.store, MAIN_CAROUSEL)
        marks = self.store.eval(f"""[...document.querySelectorAll({json.dumps(CAROUSEL_THUMBS)})]
          .filter(e => e.checkVisibility()).map(e => {{ const cs = getComputedStyle(e);
            const drawn = !/rgba\\(0, 0, 0, 0\\)|transparent/.test(cs.backgroundColor) ||
              (cs.borderTopStyle !== 'none' && parseFloat(cs.borderTopWidth) > 0) || cs.boxShadow !== 'none' ||
              cs.backgroundImage !== 'none';
            return [e.className, drawn, cs.backgroundColor + ' ' + cs.boxShadow]; }})""")
        if not marks:
            self.skipTest("el carrusel principal no tiene marcadores de página")
        hidden = [m for m in marks if not m[1]]
        self.assertEqual(hidden, [], f"marcadores del carrusel invisibles (sin fondo ni borde): {hidden[:4]}")
        self.assertGreater(len({m[2] for m in marks}), 1,
                           f"el marcador del carrusel actual no se distingue de los demás: {marks[:3]}")

    def test_tabs_screenful(self):
        """The tab section (rows of capsules, names, tags and prices) keeps the contract."""
        self.assertTrue(scroll_to(self.store, TABS_SECTION), "no se encontró la sección de pestañas")
        self.surface("inicio pestañas")

    def test_tab_buttons(self):
        """The open section tab is the ink bar with cream text, and so is a closed one under
        the mouse (hovered, never clicked)."""
        self.assertTrue(scroll_to(self.store, TABS_SECTION), "no se encontró la sección de pestañas")
        with self.subTest(check="abierta"):
            i = self.store.eval(f"""[...document.querySelectorAll({json.dumps(TAB_BUTTON)})]
              .filter(e => e.checkVisibility()).findIndex(e => e.matches('.active'))""")
            self.assertGreaterEqual(i, 0, "ninguna pestaña de sección está abierta")
            self.assertRowBar(TAB_BUTTON, i, "pestaña de sección abierta")
        with self.subTest(check="mouse"):
            closed = f"{TAB_BUTTON}:not({classes('active')})"
            i = self.hover_row(closed, "pestaña de sección (mouse)")
            try:
                self.assertRowBar(closed, i, "pestaña de sección (mouse)")
                self.assertNoOutline(self.store, closed, i, what="pestaña de sección (mouse)")
            finally:
                desktop.park_mouse(self.store)

    def test_tab_row_hover(self):
        """Mouse over a tab row: the ink bar with cream text, the glitch on a child (the
        title), never on the row, and no outline."""
        self.assertTrue(scroll_to(self.store, TABS_SECTION), "no se encontró la sección de pestañas")
        # the second row: the first one is already previewed (.focus) from the page load
        i = self.hover_row(TAB_ITEM, "fila de pestaña (mouse)", 1)
        self.row_checks(TAB_ITEM, i, "fila de pestaña (mouse)", glitch=self.glitch_on())

    def test_tab_row_keyboard(self):
        """Tab onto a tab row: the same bar and glitch as the mouse, no focus ring."""
        self.assertTrue(scroll_to(self.store, TABS_SECTION), "no se encontró la sección de pestañas")
        i = self.tab_onto(TAB_ITEM, "fila de pestaña (teclado)", start=1)
        self.row_checks(TAB_ITEM, i, "fila de pestaña (teclado)", glitch=self.glitch_on())

    def test_glitch_rules(self):
        """The glitch rules the store loaded: never on the element holding :hover, and every
        one that starts on :hover also starts on keyboard focus."""
        self.require_glitch()
        self.assertGlitchRules(self.store, "tienda")


# ====================================================================== app page
class StoreAppPageTest(StoreCase):
    url = APP_URL
    ready = f"document.querySelector({json.dumps(PURCHASE)})"

    def test_screenfuls(self):
        """Header (name, highlights, tags, review summary), purchase area, sidebar, reviews
        and footer keep the contract, one screenful each."""
        with self.subTest(screen="cabecera"):
            self.store.eval("scrollTo(0, 0); 1")
            time.sleep(0.4)
            self.surface("app cabecera")
        with self.subTest(screen="compra"):
            self.assertTrue(scroll_to(self.store, PURCHASE), "no se encontró el área de compra")
            self.surface("app compra")
        with self.subTest(screen="barra lateral"):
            self.assertTrue(scroll_to(self.store, SIDEBAR), "no se encontró la barra lateral")
            self.surface("app barra lateral")
        with self.subTest(screen="reseñas"):
            self.assertTrue(scroll_to(self.store, REVIEWS), "no se encontró la sección de reseñas")
            try:   # the reviews are fetched and drawn once the section is reached
                desktop.wait_for(self.store, f"document.querySelectorAll({json.dumps(REVIEWS + ' img')}).length > 2", 10)
            except TimeoutError:
                pass
            scroll_to(self.store, REVIEWS)
            self.surface("app reseñas", paper=PAPER_MIN_REVIEWS)
        with self.subTest(screen="pie"):    # the last screenful: end of the reviews, the footer
            self.assertTrue(scroll_to(self.store, FOOTER), "no se encontró el pie de página")
            self.surface("app pie", paper=PAPER_MIN_REVIEWS)

    def test_purchase_button(self):
        """The play / buy button is the ink bar at rest, with cream text (looked at, never
        clicked)."""
        self.assertTrue(scroll_to(self.store, PURCHASE), "no se encontró el área de compra")
        self.assertRowBar(BUY_BUTTON, 0, "botón del área de compra")

    def test_secondary_text(self):
        """Secondary text (dates, developer labels, review counts...) is ink-soft or ink on
        the whole page, not Steam's pale blue-grey."""
        found = self.store.eval(COLOURS_JS % json.dumps(SECONDARY)) or []
        self.assertTrue(found, "no se encontró texto secundario en la página del juego")
        pale = [f for f in found if not (close_to(f[1], INK_SOFT) or close_to(f[1], INK))]
        self.assertEqual(pale, [], f"texto secundario que no es ink-soft ni tinta: {pale[:8]}")

    def test_tag_hover(self):
        """A user tag on hover: no Steam blue fill, ink text, no outline."""
        self.store.eval("scrollTo(0, 0); 1")
        i = self.hover_row(APP_TAG, "etiqueta (mouse)")
        try:
            st = self.assertNoOutline(self.store, APP_TAG, i, what="etiqueta (mouse)")
            self.assertTrue(close_to(st["color"], INK) or close_to(st["color"], INK_SOFT),
                            f"etiqueta (mouse): texto que no es tinta: {st}")
            self.assertTrue(alpha(st["bg"]) < 0.05 or close_to(st["bg"], INK),
                            f"etiqueta (mouse): fondo que no es el papel ni la tinta: {st}")
        finally:
            desktop.park_mouse(self.store)

    def test_sprite_icons(self):
        """Steam's picture icons (feature list, platforms) are printed in the palette through
        a filter, as store.css does for the button sprites."""
        found = self.store.eval(FILTERS_JS % json.dumps(SPRITE_ICONS)) or []
        if not found:
            self.skipTest("la página no muestra íconos de características ni de plataformas")
        raw = [f for f in found if f[1] == "none"]
        self.assertEqual(raw, [], f"íconos de Steam sin el filtro de la paleta: {raw[:8]}")


# ====================================================================== search
class StoreSearchTest(StoreCase):
    url = SEARCH_URL
    ready = f"document.querySelector({json.dumps(SEARCH_ROWS + ' ' + SEARCH_ROW)})"

    def test_results_screenful(self):
        """Search bar, filters and the first results keep the contract."""
        self.store.eval("scrollTo(0, 0); 1")
        time.sleep(0.4)
        self.surface("búsqueda")

    def test_row_hover(self):
        """Mouse over a result: the ink bar with cream text, the glitch on a child, no outline."""
        scroll_to(self.store, SEARCH_ROWS)
        i = self.hover_row(SEARCH_ROW, "resultado (mouse)", 1)
        self.row_checks(SEARCH_ROW, i, "resultado (mouse)", glitch=self.glitch_on())

    def test_row_keyboard(self):
        """Tab onto a result: the same bar and glitch as the mouse, no focus ring."""
        scroll_to(self.store, SEARCH_ROWS)
        i = self.tab_onto(SEARCH_ROW, "resultado (teclado)", start=0)
        self.row_checks(SEARCH_ROW, i, "resultado (teclado)", glitch=self.glitch_on())


if __name__ == "__main__":
    unittest.main()
