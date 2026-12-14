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

Steam rate-limits store traffic, so the module loads as few pages as it can, one at a time and
at least NIER_STORE_GAP seconds apart (15 by default). It shares the store budget with the
other store sessions: each load is a line in the fetch log
(~/.cache/nier-store-dev/steam-fetch-log.jsonl, or NIER_STORE_FETCH_LOG), nothing loads once
that log holds 40 loads in the last hour, and the first error page (429 or any status of 400 and
above) stops every store test for the run. Each class opens its page once, the
tests in it only scroll, hover and Tab, and the store web view's URL and the main window's
route are put back once, when the module ends. Every test drops keyboard focus, parks the mouse
and puts the scroll back. Nothing is ever clicked: the pages are opened with location.assign,
rows are hovered and focused with Tab only. Text is never matched (the store may be in any
language).
"""
import contextlib
import fcntl
import json
import os
import re
import time
import unittest
from pathlib import Path

from shared.tests.live.desktop import driver as desktop
from shared.tests.live.desktop.contract import DesktopCase, INK, INK_SOFT, PAPER_HI, _rgb, close_to

SALMON = "#bb9a7e"                                     # --nier-salmon: the discount chip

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
HOME_TAB_CLOSED_JS = r"""((sel) => [...document.querySelectorAll(sel)]
  .filter(e => e.checkVisibility() && !e.classList.contains('active')).map(e => {
    const t = [e, ...e.querySelectorAll('*')].filter(x => [...x.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())).pop() || e;
    let o = 1; for (let x = e; x && x !== document.body; x = x.parentElement) o *= +getComputedStyle(x).opacity;
    return [(e.textContent || '').trim().slice(0, 30), getComputedStyle(t).color, +o.toFixed(2)]; }))(%s)"""
PURCHASE_ACTION = classes("game_purchase_action")
# what of a purchase box pokes out of it (price, buttons): store.css keeps them inside the strip
PURCHASE_INSIDE_JS = r"""((box, parts) => [...document.querySelectorAll(box)].filter(b => b.checkVisibility()).flatMap(b => {
  const r = b.getBoundingClientRect();
  return [...b.querySelectorAll(parts)].filter(x => x.checkVisibility()).map(x => [x.className.toString().slice(0, 40), x.getBoundingClientRect()])
    .filter(([, q]) => q.bottom > r.bottom + 1 || q.top < r.top - 1 || q.right > r.right + 1)
    .map(([c, q]) => [c, Math.round(q.bottom - r.bottom)]); }))(%s, %s)"""
DETAIL_LINK = f"{classes('details_block')} a{classes('linkbar')}"
STRIP = "rgba(128, 119, 106, 0.4)"                    # base.css --nier-strip: a resting strip
SEARCH_ROWS = "#search_resultsRows"
SEARCH_ROW = classes("search_result_row")
COLLAPSED_HEADER = f"{classes('search_collapse_block')}{classes('collapsed')} {classes('block_header')}"
FILTER_ROW = classes("tab_filter_control_row")
FILTER_LABEL = classes("tab_filter_control_label")
HUB_URL = f"{STORE_URL}tags/en/RPG/"                   # a content hub: hero, tab row, sale capsules
HUB_TABS = classes("SaleSectionTabContainer")
HUB_TAB = f"{HUB_TABS} [role=\"button\"]"
HUB_TAB_LIST = f"{classes('SaleSectionTabListContainer')} > div:has(> {HUB_TABS})"
SALE_DISCOUNT = classes("StoreSaleDiscountBox")
# the hub tab that carries Steam's underline (its ::after drawn), store.css turns it to ink
HUB_OPEN_JS = r"""((sel) => [...document.querySelectorAll(sel)].filter(e => e.checkVisibility()).map(e => {
  const a = getComputedStyle(e, '::after');
  return [(e.textContent || '').trim().slice(0, 24), a.content !== 'none' && parseFloat(a.height) > 0 &&
          !/rgba\(.*, 0\)$/.test(a.backgroundColor) ? a.filter : null]; }))(%s)"""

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
    .map(e => { let b = e, bg = null;                // the chip the text sits on, if any, inside the row
      while (b && b !== row) { const c = getComputedStyle(b).backgroundColor;
        if (!/rgba\(.*, 0\)$|^transparent$/.test(c)) { bg = c; break; } b = b.parentElement; }
      return [(typeof e.className === 'string' && e.className ? e.className : e.tagName).slice(0, 50),
              getComputedStyle(e).color, bg]; });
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
    False when there is none. Scrolls again while lazy images above it push it away."""
    js = f"""(() => {{
      const e = [...document.querySelectorAll({json.dumps(css)})].find(x => x.checkVisibility());
      if (!e) return null;
      const d = e.getBoundingClientRect().top - {top};
      if (Math.abs(d) > 4) scrollTo(0, Math.max(0, scrollY + d));
      return Math.abs(d); }})()"""
    for _ in range(4):
        drift = page.eval(js)
        if drift is None:
            return False
        time.sleep(0.6)                                # lazy images and the store's scroll handlers
        if drift <= 40:
            break
    return True


NAV_GAP = float(os.environ.get("NIER_STORE_GAP", "15"))   # seconds between store page loads
HOURLY_BUDGET = 40                                         # loads per hour, every lane together
RUN_BUDGET = int(os.environ.get("NIER_STORE_MAX_LOADS", "4"))   # loads in one run of this module
FETCH_LOG = Path(os.environ.get("NIER_STORE_FETCH_LOG") or
                 Path.home() / ".cache" / "nier-store-dev" / "steam-fetch-log.jsonl")
_last_load = [0.0]
_loads = []             # the loads of this run
_stopped = []           # the reason store loads stopped for this run (an error page)
# what the module found, put back by tearDownModule: the main window's route, the store's URL
_initial = {"route": None, "href": None}
_landed = {}                                           # class name -> URL its page redirected to


def _log_times():
    try:
        lines = FETCH_LOG.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            out.append(float(json.loads(line)["t"]))
        except (ValueError, KeyError, TypeError):
            pass
    return out


def throttle():
    """Before a store page load: skip if loads stopped or the shared hourly budget is spent; wait
    until NAV_GAP seconds have passed since the last load of any lane; log this one."""
    if _stopped:
        raise unittest.SkipTest(f"cargas de la tienda detenidas: {_stopped[0]}")
    if len(_loads) >= RUN_BUDGET:
        raise unittest.SkipTest(f"esta corrida ya cargó {RUN_BUDGET} páginas de la tienda (NIER_STORE_MAX_LOADS)")
    now = time.time()
    times = _log_times()
    if sum(1 for t in times if now - t < 3600) >= HOURLY_BUDGET:
        raise unittest.SkipTest(f"presupuesto de la tienda agotado ({HOURLY_BUDGET} cargas en la última hora)")
    last = max([_last_load[0]] + [t for t in times if t <= now])
    if last + NAV_GAP > now:
        time.sleep(last + NAV_GAP - now)
    _last_load[0] = time.time()
    _loads.append(_last_load[0])
    FETCH_LOG.parent.mkdir(parents=True, exist_ok=True)
    with FETCH_LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"t": round(_last_load[0], 3), "lane": "test-desktop"}) + "\n")


@contextlib.contextmanager
def store_load():
    """One store page load, start to end, inside the fetch lock that store_shots.py takes (so
    the loads of every lane never overlap), after the throttle."""
    FETCH_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(FETCH_LOG.parent / "steam-fetch.lock", "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            throttle()
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def check_status(page):
    """Stop every later store load at the first error page (429, or any status >= 400)."""
    status = page.eval("performance.getEntriesByType('navigation')[0]?.responseStatus ?? 0")
    if status and status >= 400:
        _stopped.append(f"HTTP {status} en {page.eval('location.pathname')}")
        raise unittest.SkipTest(f"la tienda respondió {status}: se detienen las cargas (esperar 1 h)")


def setUpModule():
    if os.environ.get("NIER_LIVE") != "1" or not desktop.reachable():
        return
    try:
        _initial["route"] = desktop.route()
        st = desktop.store()
        if st.exists() and desktop.visible(st):        # a hidden web view is not put back (a load)
            _initial["href"] = st.eval("location.href")
    except Exception:
        pass


def tearDownModule():
    st = desktop.store()
    try:
        if _initial["href"] and st.exists() and st.eval("location.href") != _initial["href"]:
            goto(st, _initial["href"])
    except unittest.SkipTest:
        pass   # loads stopped or budget spent: the web view stays where it is
    finally:
        if _initial["route"] and desktop.route() != _initial["route"]:
            desktop.navigate(_initial["route"], wait=1.0)


# the web view is on `url`: the same path, or one under it (the store redirects app/570/ to
# app/570/Dota_2/), its query too when `url` has one, any hash
AT_JS = """(u => { const a = new URL(u), b = location;
  const path = b.pathname === a.pathname || (a.pathname !== '/' && b.pathname.startsWith(a.pathname));
  return a.origin === b.origin && path && (!a.search || a.search === b.search); })(%s)"""


def goto(page, url, ready="true", timeout=25):
    """Open `url` in the store web view (location.assign), throttled, and wait until the new
    document is loaded and `ready` (JS) holds. Redirects are fine (app/570/ -> app/570/Dota_2/)."""
    with store_load():
        origin = page.eval("performance.timeOrigin")
        try:
            page.eval(f"location.assign({json.dumps(url)}); 1")
        except cdp.CDPError:                           # the old document went away mid-reply
            pass
        desktop.wait_for(page, f"performance.timeOrigin !== {origin!r} && document.readyState === 'complete'", timeout)
        check_status(page)
    desktop.wait_for(page, f"!!({ready})", timeout)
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
        super().setUp()
        self._route = None                             # the main window stays on the store until
        self._href, self._scroll = None, 0             # tearDownModule puts its route back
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
        if self.store.exists() and not desktop.visible(self.store):
            desktop.navigate("/browser/", wait=1.0)    # alive but hidden: shown again, no load
        if self.store.exists() and desktop.visible(self.store):
            self._href = self.store.eval("location.href")
            self._scroll = self.store.eval("scrollY")
        else:
            with store_load():                         # straight to this class's page: one load
                desktop.open_store(self.url or STORE_URL)
                desktop.wait_for(self.store, "document.readyState === 'complete'", 30)
                check_status(self.store)
            if not desktop.visible(self.store):        # loaded behind the library: show it
                desktop.navigate("/browser/", wait=1.0)
            desktop.wait_for(self.store, "document.visibilityState === 'visible'", 10)
            self._href = self._href or self.store.eval("location.href")
            self._scroll = 0
        if not self.store.eval("getComputedStyle(document.documentElement).getPropertyValue('--nier-paper').trim()"):
            self.fail("el tema no está inyectado en la tienda (pestaña storepages de CSS Loader)")
        landed = _landed.get(type(self).__name__)          # where this class's URL redirected to
        if self.url and not any(self.store.eval(AT_JS % json.dumps(u)) for u in filter(None, (self.url, landed))):
            goto(self.store, self.url, self.ready)
            _landed[type(self).__name__] = self.store.eval("location.origin + location.pathname")
            if self.store.eval("location.pathname.startsWith('/agecheck')"):
                self.skipTest(f"la tienda pide verificar la edad en {self.url}")
        else:
            try:
                desktop.wait_for(self.store, f"!!({self.ready})", 15)
            except TimeoutError:                       # say what the page is showing instead
                where = self.store.eval("[location.href, document.readyState, document.visibilityState, document.title]")
                raise TimeoutError(f"la página no está lista ({self.ready[:70]}): {where}") from None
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
        """The scroll back (the URL stays this class's page; tearDownModule puts it back)."""
        if self.store.exists():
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
        # on the bar the text is cream; on a chip of its own it is the salmon discount chip with
        # its ink figure (store.css keeps it: cream on salmon is 2:1)
        on_bar = [t for t in texts if not t[2] or close_to(t[2], INK)]
        on_chip = [t for t in texts if t[2] and not close_to(t[2], INK)]
        pale = [t[:2] for t in on_bar if not close_to(t[1], PAPER_HI)]
        self.assertEqual(pale, [], f"{what}: texto que no es crema sobre la barra: {pale[:6]}")
        chips = [t for t in on_chip if not (close_to(t[2], SALMON) and close_to(t[1], INK))]
        self.assertEqual(chips, [], f"{what}: chip sobre la barra que no es salmón con tinta: {chips[:6]}")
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
        with self.subTest(check="cerradas"):
            closed = self.store.eval(HOME_TAB_CLOSED_JS % json.dumps(TAB_BUTTON)) or []
            self.assertTrue(closed, "no se encontraron pestañas de sección cerradas")
            bad = [c for c in closed if not close_to(c[1], INK_SOFT) or c[2] < 0.99]
            self.assertEqual(bad, [], f"pestañas cerradas que no son ink-soft o están desvanecidas: {bad}")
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

    def test_purchase_strip(self):
        """Price and buttons sit inside each purchase box's strip: nothing hangs below it."""
        self.assertTrue(scroll_to(self.store, PURCHASE), "no se encontró el área de compra")
        parts = f"{PURCHASE_ACTION}, {PURCHASE_ACTION} *"
        out = self.store.eval(PURCHASE_INSIDE_JS % (json.dumps(PURCHASE), json.dumps(parts)))
        self.assertEqual(out, [], f"partes del área de compra fuera de la franja (px por debajo): {out[:6]}")

    def test_detail_links(self):
        """The details links (website, social, news...) are strips: the resting strip colour,
        ink text, and the ink bar with cream text under the mouse."""
        self.assertTrue(scroll_to(self.store, DETAIL_LINK, top=200), "no se encontraron los enlaces de detalles")
        st = self.state(self.store, DETAIL_LINK, 0)
        self.assertIsNotNone(st, "enlace de detalles: no hay uno visible")
        bg, strip = _rgb(st["bg"]), _rgb(STRIP)
        self.assertTrue(bg and all(abs(bg[k] - strip[k]) <= 6 for k in range(3)) and abs(bg[3] - strip[3]) < 0.1,
                        f"enlace de detalles: no es la franja en reposo: {st['bg']}")
        self.assertTrue(close_to(st["color"], INK) or close_to(st["color"], INK_SOFT),
                        f"enlace de detalles: texto que no es tinta: {st['color']}")
        i = self.hover_row(DETAIL_LINK, "enlace de detalles (mouse)")
        try:
            self.assertRowBar(DETAIL_LINK, i, "enlace de detalles (mouse)")
        finally:
            desktop.park_mouse(self.store)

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

    def test_collapsed_filter_blocks(self):
        """A collapsed filter block shows the ▸ of store.css after its header."""
        arrows = self.store.eval(f"""[...document.querySelectorAll({json.dumps(COLLAPSED_HEADER)})]
          .map(h => getComputedStyle(h, '::after').content)""") or []
        if not arrows:
            self.skipTest("la búsqueda no tiene bloques de filtros plegados")
        self.assertEqual([a for a in arrows if a != '"▸"'], [], f"bloques plegados sin ▸: {arrows}")

    def test_filter_row_hover(self):
        """Mouse over a filter row (tags, types...): the ink bar, cream label."""
        self.assertTrue(scroll_to(self.store, FILTER_ROW, top=300), "no se encontraron filas de filtros")
        i = self.hover_row(FILTER_ROW, "fila de filtro (mouse)")
        try:
            st = self.state(self.store, FILTER_ROW, i)
            self.assertTrue(close_to(st["bg"], INK), f"fila de filtro (mouse): no es la barra de tinta: {st['bg']}")
            label = self.store.eval(f"""(() => {{ const r = document.querySelector({json.dumps(FILTER_ROW + ':hover')});
              const l = r && r.querySelector({json.dumps(FILTER_LABEL)}); return l && getComputedStyle(l).color; }})()""")
            self.assertTrue(label and close_to(label, PAPER_HI), f"fila de filtro (mouse): etiqueta no crema: {label}")
        finally:
            desktop.park_mouse(self.store)


class StoreHubTest(StoreCase):
    url = HUB_URL
    ready = f"document.querySelector({json.dumps(HUB_TABS)})"

    def test_top_screenful(self):
        """The hub's hero and first capsules keep the contract (the hero's sale collage is
        sepia and faded on purpose: no paper minimum)."""
        self.store.eval("scrollTo(0, 0); 1")
        time.sleep(0.4)
        self.surface("hub arriba", paper=0)

    def test_tab_row(self):
        """The tab row sits on the paper grid, the open tab keeps its underline turned to ink
        (store.css filters Steam's colour), a closed tab under the mouse is the ink bar."""
        self.assertTrue(scroll_to(self.store, HUB_TAB_LIST, top=200), "no se encontró la fila de pestañas del hub")
        with self.subTest(check="fondo"):
            bg = self.store.eval(f"""(e => e && [getComputedStyle(e).backgroundColor, getComputedStyle(e).backgroundImage])
              (document.querySelector({json.dumps(HUB_TAB_LIST)}))""")
            self.assertTrue(bg and not re.search(r"rgba\(.*, 0\)$", bg[0]), f"fila de pestañas transparente: {bg}")
        with self.subTest(check="abierta"):
            tabs = self.store.eval(HUB_OPEN_JS % json.dumps(HUB_TAB)) or []
            lined = [t for t in tabs if t[1]]
            self.assertEqual(len(lined), 1, f"pestañas con subrayado (se espera una): {tabs}")
            self.assertIn("brightness(0)", lined[0][1], f"el subrayado no pasa a tinta: {lined}")
        with self.subTest(check="mouse"):
            i = self.hover_row(HUB_TAB, "pestaña del hub (mouse)", 1)
            try:
                st = self.state(self.store, HUB_TAB, i)
                self.assertTrue(close_to(st["bg"], INK), f"pestaña del hub (mouse): no es la barra de tinta: {st['bg']}")
            finally:
                desktop.park_mouse(self.store)

    def test_sale_discounts(self):
        """Every sale capsule's discount box is the salmon chip."""
        scroll_to(self.store, SALE_DISCOUNT, top=300)
        found = self.store.eval(f"""[...document.querySelectorAll({json.dumps(SALE_DISCOUNT)})]
          .filter(e => e.checkVisibility()).map(e => getComputedStyle(e).backgroundColor)""") or []
        if not found:
            self.skipTest("el hub no muestra cajas de descuento")
        self.assertEqual([b for b in found if not close_to(b, SALMON)], [], "cajas de descuento que no son salmón")




def load_tests(loader, tests, pattern):
    """Home first, then the app page, the search and a content hub: one load each, so a run
    stays within RUN_BUDGET."""
    suite = unittest.TestSuite()
    for case in (StoreHomeTest, StoreAppPageTest, StoreSearchTest, StoreHubTest):
        suite.addTests(loader.loadTestsFromTestCase(case))
    return suite


if __name__ == "__main__":
    unittest.main()
