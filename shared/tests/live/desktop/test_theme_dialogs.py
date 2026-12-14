"""Steam Settings and a game's Properties (the paged-settings popups), checked against the
desktop contract (tests/live/contract.py) with a screenshot per page in .shots/live/<date>/.

Both windows are the same component: a page list on the left (`PagedSettingsDialog_PageListItem`,
role=tab, its id ends in the page's route: `.../settings/account`, `.../app/<appid>/properties/general`)
and the page's option rows on the right (`gamepaddialog_Field.gamepaddialog_HighlightOnFocus`).
They are found by that DOM, never by their (translated) window titles, and pages are named by
their route, never by their labels.

- every page of the list keeps the contract (Account included: the screenshots stay local);
- a page item under the mouse: the ink bar, the glitch on its title (not on the item), no ring,
  and the open page does not keep a second ink bar meanwhile;
- a row under the mouse, on every page: the bar, the glitch on its label, no ring; toggles and
  sliders in the row follow it (ink at rest, cream on the bar); a button and a dropdown in a
  hovered row are a cream frame, and cream paper with ink under the mouse; the chosen segment
  of a radio group is the bar;
- keyboard: Tab into a row shows the bar (`:has(:focus-visible)`), the glitch on its label, no
  ring, and the bar follows the focus; up/down (only while the focus is outside the page
  content) try Steam's focus navigation on the page list;
- the glitch rules the Settings and Properties windows loaded.

Read only: the page list is the only thing clicked (to switch pages); the mouse hovers, Tab and
up/down move the focus, never Space, Enter or left/right. No setting changes. Settings opens with
steam://open/settings and Properties with the call Steam's own library menu makes
(SteamClient.Apps.OpenAppSettingsDialog); a window the suite opened is closed when its class
ends, one that was already open stays open. Every test puts back the page it found open, the
focus and the mouse.

Failure messages leave out the texts of the elements (the Account, Family and Installed Files
pages show personal data): the class names and the screenshot say which.

    cd desktop && NIER_LIVE=1 python3 -m unittest tests.live.test_theme_dialogs
"""
import contextlib
import json
import re
import time
import unittest

from shared.tests.live.desktop import driver as desktop
from shared.tests.live.desktop.contract import (GLITCH_OPTION, INK, PAPER_HI, DesktopCase, _rgb, close_to,
                                                colors_in)

ITEM = ".pagedsettings_PagedSettingsDialog_PageListItem"
TITLE = ".pagedsettings_PageListItem_Title"
LIST = ".pagedsettings_PagedSettingsDialog_PageList"
CONTENT = ".pagedsettings_PagedSettingsDialog_PageContent"
ROW = ".gamepaddialog_Field.gamepaddialog_HighlightOnFocus"
ROW_ON = ROW + ":not(.gamepaddialog_Disabled)"
LABEL = ".gamepaddialog_FieldLabel"
RAIL = ".gamepaddialog_ToggleRail"
HANDLE = ".gamepadslider_SliderHandle"
CONTROLS = {"button": ".DialogButton:not(:disabled)", "dropdown": ".DialogDropDown:not(.Disabled)"}
RADIO_ON = '.Shared_Radio_Group .RadioButton[aria-checked="true"]'
# value controls: up/down are never pressed while one of them has the focus
RISKY = ".DialogDropDown, .gamepadslider_SliderControl, .Shared_Radio_Group"
CLOSE_BUTTON = ".title-bar-actions .closeButton"
# keyboard states the theme styles (dialogs.css): Steam's focus navigation and :focus-visible
KEY_ROW = ".gpfocus, .gpfocuswithin, :has(:focus-visible)"
KEY_ITEM = ".gpfocus, .gpfocuswithin, :focus-visible, :has(:focus-visible)"

# the same visibility filter as contract.STATE_JS, so an index here is an index for
# assertBar / assertGlitchOnChild / assertNoOutline
VIS = "(e => { const r = e.getBoundingClientRect(); return r.width > 1 && r.height > 1 && e.checkVisibility(); })"


def js(template):
    return template.replace("__VIS__", VIS)


# ------------------------------------------------------------------ the windows
# a popup (not the main window) whose page list carries the marker in its items' ids
DIALOG_JS = js("""((sel, marker) => document.documentElement.classList.contains('ModalDialogPopup') &&
  [...document.querySelectorAll(sel)].some(e => e.id.includes(marker)))(%s, %s)""")
FIRST_ID_JS = "(sel => (document.querySelector(sel) || {}).id || '')(%s)"
THEMED_JS = "!!getComputedStyle(document.documentElement).getPropertyValue('--nier-ink').trim()"
# in SharedJSContext: close that popup the way its own close button does
CLOSE_JS = """((sel, marker) => {
  const p = [...g_PopupManager.GetPopups()].find(p => {
    if (/^(SP Desktop|friendslist|contextmenu)/.test(p.m_strName)) return false;
    try { const d = p.m_popup && p.m_popup.document;
      return !!d && d.documentElement.classList.contains('ModalDialogPopup') &&
             [...d.querySelectorAll(sel)].some(e => e.id.includes(marker)); } catch (e) { return false; } });
  if (!p) return false; p.Close(); return true; })(%s, %s)"""

# ------------------------------------------------------------------ pages
PAGES_JS = js("""(sel => [...document.querySelectorAll(sel)].filter(__VIS__)
  .map(e => ({id: e.id, active: e.getAttribute('aria-selected') === 'true'})))(%s)""")
CLICK_PAGE_JS = """((sel, id) => { const e = [...document.querySelectorAll(sel)].find(e => e.id === id);
  if (!e) return false; e.click(); return true; })(%s, %s)"""
PAGE_OPEN_JS = """((sel, id) => [...document.querySelectorAll(sel)]
  .some(e => e.id === id && e.getAttribute('aria-selected') === 'true'))(%s, %s)"""
# the page list's scroll position (read, or set when the value is not null)
LIST_SCROLL_JS = """((sel, v) => { const l = document.querySelector(sel); if (!l) return null;
  if (v !== null) l.scrollTop = v; return l.scrollTop; })(%s, %s)"""

# ------------------------------------------------------------------ pointer and states
# a point on the index-th visible match (scrolled into view), and whether it is on top there
POINT_JS = js("""((sel, i, fx) => {
  const e = [...document.querySelectorAll(sel)].filter(__VIS__)[i]; if (!e) return null;
  e.scrollIntoView({block: 'nearest', inline: 'nearest'});
  const r = e.getBoundingClientRect();
  const x = r.left + Math.max(3, Math.min(r.width - 3, r.width * fx)), y = r.top + r.height / 2;
  const h = document.elementFromPoint(x, y);
  return {x, y, hit: !!h && (h === e || e.contains(h))}; })(%s, %d, %s)""")
# the row to hover on this page: one with a label and a toggle or slider if there is one
ROW_PICK_JS = js("""((sel, label, ctl) => {
  const rows = [...document.querySelectorAll(sel)].filter(__VIS__);
  let best = -1, top = -1;
  rows.forEach((r, i) => { const s = (r.querySelector(label) ? 2 : 0) + (r.querySelector(ctl) ? 1 : 0);
    if (s > top) { top = s; best = i; } });
  return best < 0 ? null : {i: best, label: top >= 2, ctl: top === 1 || top === 3}; })(%s, %s, %s)""")
ROW_CONTROLS_JS = js("""((sel, i, rail, handle) => {
  const r = [...document.querySelectorAll(sel)].filter(__VIS__)[i]; if (!r) return null;
  const a = r.querySelector(rail), b = r.querySelector(handle);
  return {color: getComputedStyle(r).color, rail: a && getComputedStyle(a).borderTopColor,
          handle: b && getComputedStyle(b).backgroundColor}; })(%s, %d, %s, %s)""")
CHILD_ANIM_JS = js("""((sel, i, child) => {
  const e = [...document.querySelectorAll(sel)].filter(__VIS__)[i], c = e && e.querySelector(child);
  return c ? getComputedStyle(c).animationName.split(',').map(s => s.trim()) : null; })(%s, %d, %s)""")
# first visible row holding a visible control of a kind
CONTROL_ROW_JS = js("""((rows, ctl) => [...document.querySelectorAll(rows)].filter(__VIS__)
  .findIndex(r => [...r.querySelectorAll(ctl)].some(__VIS__)))(%s, %s)""")
# that control: its state, a point on it, or a point on its row away from it
CONTROL_JS = js("""((rows, i, ctl, mode) => {
  const row = [...document.querySelectorAll(rows)].filter(__VIS__)[i]; if (!row) return null;
  const c = [...row.querySelectorAll(ctl)].find(__VIS__); if (!c) return null;
  if (mode === 'state') { const cs = getComputedStyle(c);
    return {bg: cs.backgroundColor, color: cs.color, shadow: cs.boxShadow,
            hover: c.matches(':hover'), rowHover: row.matches(':hover')}; }
  const over = h => !!h && (h === c || c.contains(h));
  if (mode === 'control') { c.scrollIntoView({block: 'nearest'}); const r = c.getBoundingClientRect();
    const x = r.left + r.width / 2, y = r.top + r.height / 2;
    return {x, y, hit: over(document.elementFromPoint(x, y))}; }
  row.scrollIntoView({block: 'nearest'}); const r = row.getBoundingClientRect();
  for (const fy of [0.5, 0.25, 0.75]) for (const fx of [0.04, 0.2, 0.5, 0.8, 0.96]) {
    const x = r.left + r.width * fx, y = r.top + r.height * fy;
    if (y < 1 || y > innerHeight - 1) continue;
    const h = document.elementFromPoint(x, y);
    if (h && row.contains(h) && !over(h)) return {x, y, hit: true}; }
  return {hit: false}; })(%s, %d, %s, %s)""")
RADIO_JS = js("""(sel => [...document.querySelectorAll(sel)].filter(__VIS__).slice(0, 4)
  .map(e => { const cs = getComputedStyle(e); return {bg: cs.backgroundColor, color: cs.color}; }))(%s)""")

# ------------------------------------------------------------------ keyboard
KEY_INDEX_JS = js("""((sel, state) => [...document.querySelectorAll(sel)].filter(__VIS__)
  .findIndex(e => e.matches(state)))(%s, %s)""")
ROWS_FOCUS_JS = js("""((sel, state) => [...document.querySelectorAll(sel)].filter(__VIS__)
  .map(r => [getComputedStyle(r).backgroundColor, r.matches(state)]))(%s, %s)""")
TABBABLE_ROW_JS = js("""(sel => [...document.querySelectorAll(sel)].filter(__VIS__).some(r => [...r.querySelectorAll(
  '[tabindex]:not([tabindex="-1"]), button:not(:disabled), input:not([type=hidden]):not([type=file]):not(:disabled), select:not(:disabled), a[href]')]
  .some(__VIS__)))(%s)""")
# up/down only while the focus is on nothing that takes them as a value
ARROW_SAFE_JS = """((content, risky) => { const a = document.activeElement;
  if (!a || a === document.body || a === document.documentElement) return true;
  if (a.matches('input, select, textarea, [contenteditable], [role=slider], [role=spinbutton], [role=combobox], [role=listbox], [role=radiogroup], [role=radio]')) return false;
  if (a.closest(risky)) return false;
  return !a.closest(content); })(%s, %s)"""
ACTIVE_JS = """(() => { const a = document.activeElement;
  return a ? a.tagName + ' ' + (typeof a.className === 'string' ? a.className : '') : ''; })()"""
MODAL_FOCUSED_JS = "document.activeElement === document.querySelector('.ModalPosition')"
RESTORE_FOCUS_JS = """(was => { const a = document.activeElement; if (a && a.blur) a.blur();
  if (was) { const m = document.querySelector('.ModalPosition'); if (m) m.focus({preventScroll: true}); }
  return 1; })(%s)"""


def q(friendly):
    """A friendly selector as a JS string literal with Steam's hashes."""
    return json.dumps(desktop.selector(friendly))


def page_key(page_id, i):
    """`account`, `general`... from the item's id (its route), whatever Steam's language."""
    m = re.search(r"/(?:settings|properties)/([^/]+)", page_id or "")
    return m.group(1) if m else f"página-{i}"


def find_dialog(marker):
    return desktop.find_by_probe(DIALOG_JS % (q(ITEM), json.dumps(marker)))


def readable_classes(desc):
    return " ".join(desktop.readable(t) for t in (desc or "").split())


def alpha(css_color):
    c = _rgb(css_color)
    return c[3] if c else 1.0


_TEXT_RX = re.compile(r"«[^»]*»")
_FIELD_RX = re.compile(r"""(['"]text['"]: )(?:'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")""")


def redact(message):
    """The contract's messages quote the texts of the elements; these pages show personal data."""
    return _FIELD_RX.sub(r"\1'…'", _TEXT_RX.sub("«…»", message))


def gone(dlg, timeout=4):
    """The window closed (or is hidden) within `timeout` seconds."""
    end = time.time() + timeout
    while time.time() < end:
        try:
            if not dlg.exists() or not desktop.visible(dlg):
                return True
        except (desktop.cdp.CDPError, OSError):
            pass  # closing under the debugger: look again
        time.sleep(0.2)
    return False


class PagedDialogTests:
    """Tests shared by Settings and Properties (a mixin: the subclasses are the TestCases).
    Subclasses set WHAT, MIN_PAGES, REQUIRED and define dialog_marker() and open_dialog()."""

    WHAT = ""
    MIN_PAGES = 1
    REQUIRED = frozenset({"fila"})  # what the rows test must have found on some page

    # ---------------------------------------------------------------- the window
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.marker = cls.dialog_marker()
        cls.dlg = find_dialog(cls.marker)
        if cls.dlg is None or not desktop.visible(cls.dlg):
            cls.addClassCleanup(cls.close_dialog)  # registered first: it runs even if opening fails
            cls.open_dialog()
            end = time.time() + 12
            cls.dlg = None
            while cls.dlg is None and time.time() < end:
                time.sleep(0.4)
                pg = find_dialog(cls.marker)
                if pg is not None and desktop.visible(pg):
                    cls.dlg = pg
            if cls.dlg is None:
                raise AssertionError(f"no se abrió la ventana de {cls.WHAT}")
        desktop.wait_for(cls.dlg, THEMED_JS, timeout=8)
        desktop.wait_for(cls.dlg, f"document.querySelectorAll({q(ITEM)}).length > 0", timeout=8)
        time.sleep(0.8)
        cls.glitch = cls.patch_value(GLITCH_OPTION, "Yes") == "Yes"
        cls.grid = cls.patch_value("Cuadrícula", "Marcadas") != "No"

    @staticmethod
    def patch_value(name, default):
        try:
            return desktop.get_patch(name)
        except KeyError:
            return default

    @classmethod
    def close_dialog(cls):
        """Close the window this class opened: Steam's popup Close(), else its title bar's X."""
        dlg = find_dialog(cls.marker)
        if dlg is None or gone(dlg, timeout=0.1):
            return
        if not (desktop.shared().eval(CLOSE_JS % (q(ITEM), json.dumps(cls.marker))) and gone(dlg)):
            try:
                r = desktop.rect(dlg, CLOSE_BUTTON)
                if r:
                    desktop.click(dlg, r["x"], r["y"])
            except (desktop.cdp.CDPError, OSError):
                pass
            if not gone(dlg):
                raise AssertionError(f"no se pudo cerrar la ventana de {cls.WHAT}")
        dlg.close()

    # ---------------------------------------------------------------- each test puts things back
    def setUp(self):
        super().setUp()
        if not self.dlg.exists():
            self.fail(f"la ventana de {self.WHAT} ya no está abierta")
        self._page = next((p["id"] for p in self.pages() if p["active"]), None)
        self._scroll = self.dlg.eval(LIST_SCROLL_JS % (q(LIST), "null"))

    def tearDown(self):
        errors = []
        for label, step in (("mouse del diálogo", lambda: desktop.park_mouse(self.dlg)),
                            ("página", self.restore_page),
                            ("lista", lambda: self.dlg.eval(LIST_SCROLL_JS % (q(LIST), json.dumps(self._scroll))))):
            try:
                step()
            except Exception as exc:
                errors.append(f"{label}: {exc!r}")
        try:
            super().tearDown()
        finally:
            if errors:
                raise RuntimeError("falló la limpieza del tearDown: " + "; ".join(errors))

    def restore_page(self):
        if self._page and not self.dlg.eval(PAGE_OPEN_JS % (q(ITEM), json.dumps(self._page))):
            self.open_page(self._page)

    @contextlib.contextmanager
    def private(self):
        """Failures without the elements' texts (see `redact`)."""
        try:
            yield
        except self.failureException as exc:
            raise self.failureException(redact(str(exc))) from None

    @contextlib.contextmanager
    def keyboard(self):
        """The window believes it has the focus (:focus-visible needs it, and Steam's window is
        not the OS's focused one under the debugger); the focus goes back where it was."""
        was_modal = bool(self.dlg.eval(MODAL_FOCUSED_JS))
        desktop.park_mouse(self.dlg)
        try:
            self.dlg.call("Emulation.setFocusEmulationEnabled", enabled=True)
        except desktop.cdp.CDPError as exc:
            self.fail(f"{self.WHAT}: el depurador no emula el foco de la ventana ({exc})")
        try:
            yield
        finally:
            for step in (lambda: self.dlg.eval(RESTORE_FOCUS_JS % json.dumps(was_modal)),
                         lambda: self.dlg.call("Emulation.setFocusEmulationEnabled", enabled=False)):
                try:
                    step()
                except (desktop.cdp.CDPError, OSError):
                    pass

    # ---------------------------------------------------------------- pages
    def pages(self):
        return self.dlg.eval(PAGES_JS % q(ITEM)) or []

    def open_page(self, page_id, settle=1.0):
        if not self.dlg.eval(CLICK_PAGE_JS % (q(ITEM), json.dumps(page_id))):
            self.fail(f"{self.WHAT}: no está el ítem de la página {page_key(page_id, '?')}")
        desktop.wait_for(self.dlg, PAGE_OPEN_JS % (q(ITEM), json.dumps(page_id)), timeout=5)
        time.sleep(settle)

    def for_each_page(self, fn):
        """fn(index, key) on every page of the list, each one a subTest."""
        pages = self.pages()
        self.assertGreaterEqual(len(pages), self.MIN_PAGES,
                                f"{self.WHAT}: solo {len(pages)} páginas en la lista")
        for i, p in enumerate(pages):
            key = page_key(p["id"], i)
            with self.subTest(página=f"{i:02d} {key}"), self.private():
                self.open_page(p["id"])
                fn(i, key)

    def find_page(self, js_template):
        """Key of the first page (the open one first) where `js_template % ROW_ON` is truthy;
        that page stays open. None if there is none."""
        probe = js_template % q(ROW_ON)
        pages = self.pages()
        pages.sort(key=lambda p: not p["active"])
        for i, p in enumerate(pages):
            if not p["active"]:
                self.open_page(p["id"])
            if self.dlg.eval(probe):
                return page_key(p["id"], i)
        return None

    # ---------------------------------------------------------------- pointer
    def hover_at(self, friendly, index, fx=0.5, what="", required=True):
        """Mouse on the index-th visible match (contract.state numbering), scrolled into view:
        at `fx` of its width, else near either end when something sits on that point."""
        for f in (fx, 0.1, 0.9):
            pt = self.dlg.eval(POINT_JS % (q(friendly), index, json.dumps(f)))
            self.assertIsNotNone(pt, f"{what}: no hay un elemento visible para pasar el mouse")
            if pt["hit"]:
                break
        if not required and not pt["hit"]:
            return False
        self.assertTrue(pt["hit"], f"{what}: otro elemento tapa el elemento donde va el mouse")
        desktop.mouse_move(self.dlg, pt["x"], pt["y"])
        time.sleep(0.15)
        desktop.settle(self.dlg)

    def assertChildGlitch(self, friendly, index, child, what):
        """The glitch (the tear) runs on that very child: the title of an item, a row's label."""
        names = self.dlg.eval(CHILD_ANIM_JS % (q(friendly), index, q(child)))
        self.assertIsNotNone(names, f"{what}: sin {child}")
        self.assertIn("nier-glitch", names, f"{what}: el glitch no corre en {child}: {names}")

    def assertControlsFollow(self, st, color, what):
        """Toggle rail and slider thumb are drawn in the row's colour."""
        for part in ("rail", "handle"):
            if st.get(part):
                self.assertTrue(close_to(st[part], color),
                                f"{what}: {part} {st[part]}, se esperaba {color} (el color de la fila)")

    # ---------------------------------------------------------------- the tests
    def test_every_page(self):
        """Every page of the list against the contract."""
        self.for_each_page(lambda i, key: self.check_surface(
            self.dlg, f"{self.WHAT} {i:02d} {key}", grid=self.grid))

    def test_page_list_under_the_mouse(self):
        """The first and the last item that is not the open page: ink bar, the tear on the
        title (never on the item holding :hover), no ring; the open page keeps no ink bar."""
        pages = self.pages()
        idle = [i for i, p in enumerate(pages) if not p["active"]]
        self.assertTrue(idle, f"{self.WHAT}: una sola página en la lista")
        active = next((i for i, p in enumerate(pages) if p["active"]), None)
        for i in sorted({idle[0], idle[-1]}):
            what = f"{self.WHAT}: ítem {page_key(pages[i]['id'], i)}"
            with self.subTest(página=page_key(pages[i]["id"], i)), self.private():
                self.hover_at(ITEM, i, what=what)
                try:
                    self.assertBar(self.dlg, ITEM, i, what=f"{what} (mouse)")
                    if self.glitch:
                        self.assertGlitchOnChild(self.dlg, ITEM, i, what=f"{what} (mouse)")
                        self.assertChildGlitch(ITEM, i, TITLE, f"{what} (mouse)")
                    self.assertNoOutline(self.dlg, ITEM, i, what=f"{what} (mouse)")
                    if active is not None:
                        st = self.state(self.dlg, ITEM, active)
                        self.assertFalse(close_to(st["bg"], INK),
                                         f"{what}: la página abierta conserva la barra de tinta mientras "
                                         f"el mouse está en otra (dos barras): {st}")
                finally:
                    desktop.park_mouse(self.dlg)

    def test_rows_under_the_mouse(self):
        """On every page, a row under the mouse is the bar with the tear on its label and the
        toggles / sliders in it turn cream; at rest they are ink. The first button and the first
        dropdown in a row, and the chosen radio segments, are checked where they first appear."""
        seen = {}

        def check(i, key):
            if self.check_row(key):
                seen.setdefault("fila", key)
            for kind, ctl in CONTROLS.items():
                if kind not in seen and self.check_control(kind, ctl, key):
                    seen[kind] = key
            if "radio" not in seen and self.check_radios(key):
                seen["radio"] = key
            seen.update({k: key for k in self._found if k not in seen})

        self._found = set()
        self.for_each_page(check)
        missing = sorted(set(self.REQUIRED) - set(seen))
        self.assertFalse(missing, f"{self.WHAT}: ninguna página tiene {missing} para revisar "
                                  f"(revisados: {seen})")

    def check_row(self, key):
        pick = self.dlg.eval(ROW_PICK_JS % (q(ROW_ON), q(LABEL), q(f"{RAIL}, {HANDLE}")))
        if not pick:
            return False
        i, what = pick["i"], f"{self.WHAT} {key}: fila"
        rest = self.dlg.eval(ROW_CONTROLS_JS % (q(ROW_ON), i, q(RAIL), q(HANDLE))) or {}
        self.assertControlsFollow(rest, INK, f"{what} en reposo")
        if self.hover_at(ROW_ON, i, what=what, required=False) is False:
            return False   # another layer of the page covers the row: no pointer reaches it
        try:
            self.assertBar(self.dlg, ROW_ON, i, what=f"{what} (mouse)")
            if self.glitch and pick["label"]:
                self.assertGlitchOnChild(self.dlg, ROW_ON, i, what=f"{what} (mouse)")
                self.assertChildGlitch(ROW_ON, i, LABEL, f"{what} (mouse)")
            self.assertNoOutline(self.dlg, ROW_ON, i, what=f"{what} (mouse)")
            on_bar = self.dlg.eval(ROW_CONTROLS_JS % (q(ROW_ON), i, q(RAIL), q(HANDLE))) or {}
            self.assertControlsFollow(on_bar, PAPER_HI, f"{what} con el mouse")
        finally:
            desktop.park_mouse(self.dlg)
        self._found.update(k for k, part in (("toggle", "rail"), ("slider", "handle")) if rest.get(part))
        return True

    def check_control(self, kind, ctl, key):
        row = self.dlg.eval(CONTROL_ROW_JS % (q(ROW_ON), q(ctl)))
        if row is None or row < 0:
            return False
        what = f"{self.WHAT} {key}: {kind} en una fila"
        args = (q(ROW_ON), row, q(ctl))
        away = self.dlg.eval(CONTROL_JS % (*args, '"away"'))
        if not away or not away["hit"]:
            return False  # the control fills its row: nothing of the row to hover beside it
        try:
            desktop.mouse_move(self.dlg, away["x"], away["y"])
            time.sleep(0.15)
            desktop.settle(self.dlg)
            st = self.dlg.eval(CONTROL_JS % (*args, '"state"'))
            self.assertTrue(st["rowHover"] and not st["hover"], f"{what}: el mouse no quedó en la fila: {st}")
            # on the ink bar the control is a cream outline or a faint cream fill, never opaque
            self.assertLessEqual(alpha(st["bg"]), 0.2, f"{what} (fila con el mouse): fondo opaco sobre la barra {st}")
            self.assertTrue(close_to(st["color"], PAPER_HI), f"{what} (fila con el mouse): texto no crema {st}")
            framed = any(close_to(c, PAPER_HI) for c in colors_in(st["shadow"]))
            tinted = alpha(st["bg"]) >= 0.05 and close_to(st["bg"], PAPER_HI)
            self.assertTrue(framed or tinted, f"{what} (fila con el mouse): ni marco ni relleno crema {st}")
            pt = self.dlg.eval(CONTROL_JS % (*args, '"control"'))
            self.assertTrue(pt and pt["hit"], f"{what}: otro elemento tapa el control")
            desktop.mouse_move(self.dlg, pt["x"], pt["y"])
            time.sleep(0.15)
            desktop.settle(self.dlg)
            st = self.dlg.eval(CONTROL_JS % (*args, '"state"'))
            self.assertTrue(st["hover"], f"{what}: el mouse no quedó sobre el control: {st}")
            self.assertTrue(close_to(st["bg"], PAPER_HI) and close_to(st["color"], INK),
                            f"{what} (mouse encima): no es papel crema con tinta {st}")
        finally:
            desktop.park_mouse(self.dlg)
        return True

    def check_radios(self, key):
        radios = self.dlg.eval(RADIO_JS % q(RADIO_ON))
        for st in radios or []:
            self.assertTrue(close_to(st["bg"], INK) and close_to(st["color"], PAPER_HI),
                            f"{self.WHAT} {key}: la opción elegida de un grupo no es la barra de tinta {st}")
        return bool(radios)

    def test_keyboard_rows(self):
        """Tab into the rows: the focused row is the bar with the tear on its label and no ring
        anywhere (the contract on the window), and the bar follows the focus on the next Tabs."""
        key = self.find_page(TABBABLE_ROW_JS)
        if key is None:
            self.skipTest(f"{self.WHAT}: ninguna página tiene filas con controles enfocables")
        with self.keyboard(), self.private():
            self.dlg.eval(RESTORE_FOCUS_JS % "false")  # Tab starts from the top of the window
            i = -1
            for _ in range(30):
                desktop.press(self.dlg, "tab")
                time.sleep(0.15)
                i = self.dlg.eval(KEY_INDEX_JS % (q(ROW), json.dumps(KEY_ROW)))
                if i >= 0:
                    break
            self.assertGreaterEqual(i, 0, f"{self.WHAT} {key}: Tab no llevó el foco a ninguna fila "
                                          f"(foco en {readable_classes(self.dlg.eval(ACTIVE_JS))})")
            time.sleep(0.25)
            what = f"{self.WHAT} {key}: fila con foco de teclado"
            self.assertBar(self.dlg, ROW, i, what=what)
            if self.glitch and self.dlg.eval(CHILD_ANIM_JS % (q(ROW), i, q(LABEL))) is not None:
                self.assertGlitchOnChild(self.dlg, ROW, i, what=what)
                self.assertChildGlitch(ROW, i, LABEL, what)
            self.assertNoOutline(self.dlg, ROW, i, what=what)
            self.check_surface(self.dlg, f"{self.WHAT} {key} fila con foco de teclado", grid=self.grid)
            for n in range(3):
                desktop.press(self.dlg, "tab")
                time.sleep(0.25)
                rows = self.dlg.eval(ROWS_FOCUS_JS % (q(ROW), json.dumps(KEY_ROW))) or []
                bars = [j for j, (bg, _) in enumerate(rows) if close_to(bg, INK)]
                focused = [j for j, (_, k) in enumerate(rows) if k]
                self.assertEqual(bars, focused, f"{what}: tras {n + 2} Tab, filas con barra {bars} "
                                                f"y filas con el foco {focused}")

    def test_keyboard_page_list(self):
        """Up/down from outside the page content: if Steam's focus navigation takes the page
        list, the focused item is the bar with the tear on its title and no ring. Skipped when
        Steam does not move the keyboard focus there (its desktop items are not focusable)."""
        pages = self.pages()
        active = next((i for i, p in enumerate(pages) if p["active"]), 0)
        with self.keyboard(), self.private():
            # a click on the open page's own item (it stays open) gives the navigation a start
            pt = self.dlg.eval(POINT_JS % (q(ITEM), active, "0.5"))
            if pt and pt["hit"]:
                desktop.click(self.dlg, pt["x"], pt["y"])
            desktop.park_mouse(self.dlg)
            self.dlg.eval(RESTORE_FOCUS_JS % "false")
            i = -1
            for arrow in ("down", "up", "down"):
                if not self.dlg.eval(ARROW_SAFE_JS % (q(CONTENT), q(RISKY))):
                    break
                desktop.press(self.dlg, arrow)
                time.sleep(0.4)
                i = self.dlg.eval(KEY_INDEX_JS % (q(ITEM), json.dumps(KEY_ITEM)))
                if i >= 0:
                    break
            if i < 0:
                self.skipTest(f"{self.WHAT}: Steam no lleva el foco del teclado a la lista de páginas "
                              f"(foco en {readable_classes(self.dlg.eval(ACTIVE_JS))})")
            time.sleep(0.25)
            what = f"{self.WHAT}: ítem con foco de teclado"
            self.assertBar(self.dlg, ITEM, i, what=what)
            if self.glitch:
                self.assertGlitchOnChild(self.dlg, ITEM, i, what=what)
                self.assertChildGlitch(ITEM, i, TITLE, what)
            self.assertNoOutline(self.dlg, ITEM, i, what=what)

    def test_glitch_rules(self):
        """The glitch rules the window loaded: never on the element holding :hover, never on
        the mouse alone (tests/glitch_rules.py)."""
        self.assertGlitchRules(self.dlg, self.WHAT)


class SettingsTest(PagedDialogTests, DesktopCase):
    """Steam Settings (`steam://open/settings`)."""

    WHAT = "configuración"
    MIN_PAGES = 10
    REQUIRED = frozenset({"fila", "toggle", "button", "dropdown"})

    @classmethod
    def dialog_marker(cls):
        return "/settings/"

    @classmethod
    def open_dialog(cls):
        desktop.steam_url("steam://open/settings")


class PropertiesTest(PagedDialogTests, DesktopCase):
    """A game's Properties: one already open (any game) is used as it is; otherwise the first
    game of the library's, opened the way the library's menu does."""

    WHAT = "propiedades"
    MIN_PAGES = 3

    @classmethod
    def dialog_marker(cls):
        pg = find_dialog("/properties/")
        m = pg and re.search(r"/app/(\d+)/properties/", pg.eval(FIRST_ID_JS % q(ITEM)) or "")
        cls.appid = int(m.group(1)) if m else desktop.first_owned_app()
        if cls.appid is None:
            raise unittest.SkipTest("no hay juegos en la biblioteca")
        return f"/app/{cls.appid}/properties/"

    @classmethod
    def open_dialog(cls):
        desktop.shared().eval(f"SteamClient.Apps.OpenAppSettingsDialog({int(cls.appid)}, '')")


if __name__ == "__main__":
    unittest.main()
