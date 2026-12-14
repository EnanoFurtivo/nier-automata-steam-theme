"""Every menu window of the desktop client, live: the title-bar root menus (Steam, View,
Friends, Games, Help), the Supernav dropdowns (Store, Library, Community, Profile), the
Notifications and Account menus, and a library game's right-click menu with a sub menu.

Each menu is opened the way a user opens it, checked against the contract with a screenshot,
its first option hovered (the ink bar; the tear on the ::before cursor or a label, never on the
option that holds :hover) and, when Steam marks one, the keyboard-selected option checked the
same way; then it is closed again. No option is ever activated (no click or Enter on an item:
they quit Steam, go offline, open dialogs...).

How Steam drives them (read from its menu component, `menu_MenuWrapper`):
- the root menus, Notifications and Account open on a click on their trigger (a click on an
  open menu's trigger does nothing, it never toggles it shut); they take the focus, so Escape
  in their window closes them;
- the Supernav menus open on mouse enter and close 200 ms after the pointer leaves both the
  trigger and the menu; they do not take the focus (Escape may not reach them), so they are
  closed by moving the pointer away;
- a sub menu opens on mouse enter over its parent option (`contextmenu_SubMenu`), and the parent
  carries `contextmenu_active` while it is open: that is the non-hover "selected" state of a
  desktop menu. Steam's desktop menus handle no arrow keys (only Escape), so the ArrowDown step
  is skipped, not failed, when no option takes a keyboard state.

The menu windows are exactly as big as the sheet (Steam sizes the popup to the menu when it
shows it; the theme's `.contextmenu_contextMenu` keeps 3/4 px for the shadow) and their html is
opaque paper, so the contract asks them for paper and the grid like any window; a separate check
asserts that the sheet fits its window (not cut) and that the window has no loose paper around
it, which is what makes that expectation hold.

Triggers are found by the popup title Steam gives them (fixed English in every language), read
from the React props of `menu_MenuWrapper`; if those cannot be read, by their position among the
friendly classes. Nothing here matches visible text."""
import json
import time

from shared.tests.live.desktop import driver as desktop
from shared.tests.live.desktop.contract import GLITCH_OPTION, DesktopCase

cdp = desktop.cdp

ROOT_MENUS = ("Steam Root Menu", "View Root Menu", "Friends Root Menu", "Games Root Menu",
              "Help Root Menu")
# trigger of each menu when Steam's React props cannot be read: (friendly selector, index)
FALLBACK_TRIGGERS = {
    **{t: (".rootmenu_RootMenuButton", i) for i, t in enumerate(ROOT_MENUS)},
    **{t: (".supernav_SuperNavMenu", i) for i, t in enumerate(desktop.SUPERNAV_TITLES)},
    "Notifications Menu": (".titlebarcontrols_NotificationsButton", 0),
    "Account Menu": (".titlebarcontrols_AccountMenu", 0),
}

MENU = ".contextmenu_contextMenu"
SHEET = ".contextmenu_contextMenuContents"
POPUP_HTML = "html.contextmenu_ContextMenuPopup"
ITEM = ".contextmenu_contextMenuItem"
USABLE = ":not(.disabled):not(.menu_Disabled):not(.contextmenu_MenuSectionHeader)"
OPTION = ITEM + USABLE + ":not(.contextmenu_SubMenu)"   # a plain option (opens nothing on hover)
SUBMENU = ITEM + USABLE + ".contextmenu_SubMenu"
KEYBOARD = ".contextmenu_active, .gpfocus, :focus, :focus-visible"
ACTIVE = ".contextmenu_active"   # the parent option of an open sub menu
GAME_ROW = ".gamelistentry_Container"
NOTIFICATIONS_BUTTON = ".titlebarcontrols_AllNotificationsButton"

# Centre of the menu trigger whose wrapper's React component has `title` (null if none).
TRIGGER_JS = r"""((sel, title) => {
  for (const e of document.querySelectorAll(sel)) {
    const k = Object.keys(e).find(k => k.startsWith('__reactFiber'));
    let f = k && e[k];
    for (let i = 0; f && i < 3; i++, f = f.return)
      if (f.memoizedProps && f.memoizedProps.title === title) {
        const r = e.getBoundingClientRect();
        if (r.width > 1 && r.height > 1) return {x: r.left + r.width / 2, y: r.top + r.height / 2};
      }
  }
  return null;
})(%s, %s)"""

# 'popup' if this window is a menu popup showing a menu, 'window' if a menu is drawn inside
# another window (the library's context menu may be), null if no menu is shown here.
OPEN_MENU_JS = r"""((menu, popup) => {
  if (document.visibilityState !== 'visible') return null;
  const shown = [...document.querySelectorAll(menu)].some(e => { const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && e.checkVisibility({opacityProperty: true, visibilityProperty: true}); });
  if (!shown) return null;
  return document.documentElement.matches(popup) ? 'popup' : 'window';
})(%s, %s)"""

# Number of menus shown in this window.
MENU_COUNT_JS = r"""((menu) => [...document.querySelectorAll(menu)].filter(e => { const r = e.getBoundingClientRect();
  return r.width > 1 && r.height > 1 && e.checkVisibility({opacityProperty: true, visibilityProperty: true}); }).length)(%s)"""

# The first element matching `want` inside the `n`-th shown menu (negative: from the last), as
# its index among the visible `items` (the same filter as contract.STATE_JS, so the index can
# be handed to assertBar / state), its centre and whether it is in the `state` state.
FIND_ITEM_JS = r"""((menu, items, want, state, n) => {
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 1 && r.height > 1 && e.checkVisibility(); };
  const menus = [...document.querySelectorAll(menu)].filter(e => vis(e) &&
    e.checkVisibility({opacityProperty: true, visibilityProperty: true}));
  const m = menus[n < 0 ? menus.length + n : n]; if (!m) return null;
  const e = [...m.querySelectorAll(want)].find(vis); if (!e) return null;
  const all = [...document.querySelectorAll(items)].filter(vis);
  const r = e.getBoundingClientRect();
  return {index: all.indexOf(e), x: r.left + r.width / 2, y: r.top + r.height / 2,
          active: e.matches(state)};
})(%s, %s, %s, %s, %d)"""

# Index (among the visible `items`) of the first one in a keyboard / selected state that is not
# under the pointer, or null.
KEYBOARD_JS = r"""((items, state) => {
  const all = [...document.querySelectorAll(items)].filter(e => { const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && e.checkVisibility(); });
  const i = all.findIndex(e => !e.matches(':hover') && (e.matches(state) ||
    (e !== document.activeElement && e.contains(document.activeElement))));
  return i < 0 ? null : i;
})(%s, %s)"""

# Where the glitch runs on the `i`-th visible option: the tear on the option itself (must be
# empty: it holds :hover), its colour split (allowed), the tear on its ::before / ::after
# cursor and on its descendants (one of them must run it).
GLITCH_JS = r"""((sel, i) => {
  const els = [...document.querySelectorAll(sel)].filter(e => { const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && e.checkVisibility(); });
  const e = els[i]; if (!e) return null;
  const names = (x, p) => getComputedStyle(x, p).animationName.split(',').map(s => s.trim())
                            .filter(n => n.startsWith('nier-glitch'));
  const tear = (x, p) => names(x, p).filter(n => n === 'nier-glitch');
  const label = x => (typeof x.className === 'string' && x.className ? x.className : x.tagName).slice(0, 50);
  return {self: tear(e), split: names(e).filter(n => n !== 'nier-glitch'),
          before: tear(e, '::before'), after: tear(e, '::after'),
          kids: [...e.querySelectorAll('*')].filter(k => tear(k).length).map(label).slice(0, 4),
          hover: e.matches(':hover'), cls: label(e)};
})(%s, %d)"""

# The sheet's box and the window's size.
FIT_JS = r"""((sheet) => {
  const e = [...document.querySelectorAll(sheet)].find(e => { const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1; });
  if (!e) return null;
  const r = e.getBoundingClientRect();
  return {w: innerWidth, h: innerHeight, left: Math.round(r.left), top: Math.round(r.top),
          right: Math.round(r.right), bottom: Math.round(r.bottom)};
})(%s)"""

FIT_SLACK = 12   # px of window around the sheet: the shadow's 3/4 px and rounding


class Sel(str):
    """A friendly selector, translated to Steam's hashes when put into a script."""


def _js(template, *args):
    """`template` with `args` filled in: Sel as the translated selector (JSON), ints as they
    are, anything else as JSON."""
    return template % tuple(json.dumps(desktop.selector(a)) if isinstance(a, Sel) else
                            (a if isinstance(a, int) else json.dumps(a)) for a in args)


def menu_pages(skip_ids=()):
    """[(target, 'popup' | 'window')] of every window that shows a menu now. The targets carry
    their debugger id as `tid`."""
    found = []
    for t in desktop.targets():
        if t.get("title") == desktop.SHARED or t["id"] in skip_ids or not t.get("webSocketDebuggerUrl"):
            continue
        pg = desktop.Target(lambda x, tid=t["id"]: x.get("id") == tid, t.get("title", "?"))
        pg.tid = t["id"]
        try:
            where = pg.eval(_js(OPEN_MENU_JS, Sel(MENU), Sel(POPUP_HTML)))
        except cdp.CDPError:
            where = None
        if where:
            found.append((pg, where))
        else:
            pg.close()
    return found


def wait_menu_page(skip_ids=(), timeout=4):
    end = time.time() + timeout
    while time.time() < end:
        found = menu_pages(skip_ids)
        if found:
            for pg, _ in found[1:]:
                pg.close()
            return found[0]
        time.sleep(0.2)
    return None, None


def menu_shown(pg):
    """Does `pg` still show a menu (False once the window is hidden or gone)?"""
    try:
        return bool(pg.eval(_js(OPEN_MENU_JS, Sel(MENU), Sel(POPUP_HTML))))
    except cdp.CDPError:
        return False


class MenuCase(DesktopCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        try:
            cls.glitch = desktop.get_patch(GLITCH_OPTION) == "Yes"
        except KeyError:
            cls.glitch = True

    # ------------------------------------------------------------ opening and closing
    def trigger(self, title):
        """Centre of the trigger of menu `title` in the main window."""
        r = self.main.eval(_js(TRIGGER_JS, Sel(".menu_MenuWrapper"), title))
        if not r:
            friendly, index = FALLBACK_TRIGGERS[title]
            r = desktop.rect(self.main, friendly, index)
        if not r:
            self.fail(f"{title}: no se encontró su botón en la ventana principal")
        return r

    def open_menu(self, title, how="click"):
        """Open the menu window `title` from its trigger (a click, or the pointer resting on it
        for the Supernav) and wait until it is shown and placed."""
        pg = desktop.by_title(title)
        if not pg.exists():
            self.fail(f"{title}: Steam no tiene esa ventana de menú")
        desktop.park_mouse(self.main)
        time.sleep(0.3)   # a menu that just closed ignores clicks on its trigger for 250 ms
        r = self.trigger(title)
        if how == "click":
            desktop.click(self.main, r["x"], r["y"])
        else:
            desktop.mouse_move(self.main, r["x"], r["y"])
        try:
            desktop.wait_for(pg, "document.visibilityState === 'visible' && innerWidth > 0", timeout=4)
        except TimeoutError:
            self.fail(f"{title}: el menú no se abrió ({'clic' if how == 'click' else 'mouse encima'} en su botón)")
        time.sleep(0.4)   # Steam places and sizes the window after showing it
        return pg

    @staticmethod
    def wait_closed(pg, timeout):
        end = time.time() + timeout
        while menu_shown(pg):
            if time.time() >= end:
                return False
            time.sleep(0.15)
        return True

    def close_menu(self, pg, what):
        """Pointer out of the menu and of its trigger (that closes a Supernav menu), Escape in
        the menu (the others); it must hide. Escape is only pressed while a menu is shown, so
        it never reaches a window without one."""
        try:
            desktop.park_mouse(pg)
            if menu_shown(pg):
                desktop.press(pg, "esc")
            desktop.park_mouse(self.main)
        except cdp.CDPError:
            pass   # the window went away: closed
        if not self.wait_closed(pg, 3):
            try:
                desktop.press(pg, "esc")
            except cdp.CDPError:
                pass
            self.assertTrue(self.wait_closed(pg, 1.5), f"{what}: el menú no se cerró con Escape")

    # ------------------------------------------------------------ checks
    def check_window(self, pg, name):
        """The sheet fits its window and the window fits the sheet, then the contract."""
        end = time.time() + 1.5
        while True:
            fit = pg.eval(_js(FIT_JS, Sel(SHEET)))
            self.assertIsNotNone(fit, f"{name}: la ventana no tiene la hoja del menú")
            cut = fit["left"] < -1 or fit["top"] < -1 or fit["right"] > fit["w"] + 1 or fit["bottom"] > fit["h"] + 1
            loose = fit["w"] - fit["right"] > FIT_SLACK or fit["h"] - fit["bottom"] > FIT_SLACK
            if not (cut or loose) or time.time() >= end:
                break
            time.sleep(0.2)
        self.assertFalse(cut, f"{name}: la hoja del menú no cabe en su ventana (se corta): {fit}")
        self.assertFalse(loose, f"{name}: la ventana del menú sobra alrededor de la hoja (papel suelto): {fit}")
        self.check_surface(pg, name)

    def assertMenuGlitch(self, pg, index, what):
        """The option at `index` (visible ITEM) runs no tear itself (it holds :hover); its
        ::before cursor or a label inside it does."""
        if not self.glitch:
            return
        st = pg.eval(_js(GLITCH_JS, Sel(ITEM), index))
        self.assertIsNotNone(st, f"{what}: no hay una opción visible")
        self.assertEqual(st["self"], [], f"{what}: el tear corre sobre la opción que tiene :hover: {st}")
        self.assertTrue(st["before"] or st["after"] or st["kids"],
                        f"{what}: ni el cursor (::before) ni una etiqueta de la opción corren el glitch: {st}")

    def find_item(self, pg, want, menu_index=0):
        return pg.eval(_js(FIND_ITEM_JS, Sel(MENU), Sel(ITEM), Sel(want), Sel(ACTIVE), menu_index))

    def check_hover(self, pg, what, menu_index=0):
        """Pointer on the first plain option: the ink bar, the glitch off the option, no ring."""
        it = self.find_item(pg, OPTION, menu_index)
        if not it:
            self.fail(f"{what}: el menú no tiene una opción habilitada")
        desktop.mouse_move(pg, it["x"], it["y"])
        time.sleep(0.15)
        try:
            self.assertBar(pg, ITEM, it["index"], what=f"{what} (mouse)")
            self.assertMenuGlitch(pg, it["index"], f"{what} (mouse)")
            self.assertNoOutline(pg, ITEM, it["index"], what=f"{what} (mouse)")
        finally:
            desktop.park_mouse(pg)

    def check_keyboard(self, pg, what):
        """ArrowDown with the pointer away: the option Steam marks gets the same bar and glitch."""
        desktop.park_mouse(pg)
        desktop.press(pg, "down")
        time.sleep(0.25)
        index = pg.eval(_js(KEYBOARD_JS, Sel(ITEM), Sel(KEYBOARD)))
        if index is None:
            self.skipTest(f"{what}: ninguna opción quedó marcada con ↓ (los menús de escritorio "
                          "de Steam solo atienden Escape)")
        self.assertBar(pg, ITEM, index, what=f"{what} (teclado)")
        self.assertMenuGlitch(pg, index, f"{what} (teclado)")
        self.assertNoOutline(pg, ITEM, index, what=f"{what} (teclado)")

    def check_menu(self, pg, name, keyboard=True):
        """Contract, hover and keyboard of an open menu window, each step its own subtest."""
        with self.subTest(menú=name, paso="superficie"):
            desktop.park_mouse(pg)
            self.check_window(pg, name)
        with self.subTest(menú=name, paso="mouse"):
            self.check_hover(pg, name)
        if keyboard:
            with self.subTest(menú=name, paso="teclado"):
                self.check_keyboard(pg, name)


class TitleBarMenusTest(MenuCase):
    def test_root_menus(self):
        """Steam, View, Friends, Games and Help, each opened with a click on its title-bar
        button."""
        for title in ROOT_MENUS:
            with self.subTest(menú=title):
                pg = self.open_menu(title)
                try:
                    self.check_menu(pg, title)
                finally:
                    self.close_menu(pg, title)

    def test_notifications_menu(self):
        """The bell's menu (opening it may mark notifications as seen, as a user's click does):
        the contract, and its "all notifications" button as the ink bar under the pointer.
        Notification rows are not hovered (that may mark them read)."""
        title = "Notifications Menu"
        pg = self.open_menu(title)
        try:
            with self.subTest(paso="superficie"):
                desktop.park_mouse(pg)
                self.check_window(pg, title)
            with self.subTest(paso="mouse"):
                if not desktop.hover(pg, NOTIFICATIONS_BUTTON, settle=0.15):
                    self.skipTest("el menú de notificaciones no muestra el botón de todas las notificaciones")
                try:
                    self.assertBar(pg, NOTIFICATIONS_BUTTON, what="botón de todas las notificaciones (mouse)")
                    self.assertNoOutline(pg, NOTIFICATIONS_BUTTON, what="botón de todas las notificaciones (mouse)")
                finally:
                    desktop.park_mouse(pg)
        finally:
            self.close_menu(pg, title)

    def test_account_menu(self):
        """The account menu: the contract only (it shows the account name and the wallet; no
        option is hovered or chosen)."""
        title = "Account Menu"
        pg = self.open_menu(title)
        try:
            desktop.park_mouse(pg)
            self.check_window(pg, title)
        finally:
            self.close_menu(pg, title)


class SupernavMenusTest(MenuCase):
    def test_supernav_menus(self):
        """Store, Library, Community and Profile, each opened by resting the pointer on its
        Supernav button (a click there would navigate)."""
        for title in desktop.SUPERNAV_TITLES:
            with self.subTest(menú=title):
                pg = self.open_menu(title, how="hover")
                try:
                    self.check_menu(pg, title)
                finally:
                    self.close_menu(pg, title)


class GameContextMenuTest(MenuCase):
    def test_game_context_menu(self):
        """Right-click on the first game of the library list: the menu (a popup of its own or
        drawn inside the main window), its options, and the first sub menu it has (opened by
        resting the pointer on its parent option, whose `contextmenu_active` state is the bar
        too)."""
        if not (desktop.route() or "").startswith("/library"):
            desktop.navigate("/library/home", wait=1.5)
        row = desktop.rect(self.main, GAME_ROW)
        if not row:
            self.skipTest("la lista de la biblioteca no muestra ningún juego")
        desktop.park_mouse(self.main)
        desktop.click(self.main, row["x"], row["y"], button="right")
        pg, where = wait_menu_page()
        if not pg:
            self.fail("el clic derecho sobre un juego de la lista no abrió su menú")
        name = "menú de un juego" + (" (en la ventana principal)" if where == "window" else "")
        self.sub = None
        try:
            with self.subTest(paso="superficie"):
                desktop.park_mouse(pg)
                if where == "popup":
                    self.check_window(pg, name)
                else:   # drawn in the main window: that window is what is checked
                    self.check_surface(pg, name)
            with self.subTest(paso="mouse"):
                self.check_hover(pg, name)
            with self.subTest(paso="teclado"):
                self.check_keyboard(pg, name)
            with self.subTest(paso="submenú"):
                self.check_submenu(pg, name)
        finally:
            # Escape in the menu hides it with its sub menu; a sub menu left in a window of its
            # own gets its own Escape
            try:
                self.close_menu(pg, name)
                if self.sub is not None and self.sub is not pg and menu_shown(self.sub):
                    self.close_menu(self.sub, f"{name} submenú")
            finally:
                for page in (pg, self.sub):
                    if page is not None:
                        page.close()

    def check_submenu(self, pg, name):
        """Pointer on the first sub menu option of the menu in `pg`: the sub menu opens (in a
        window of its own or in the same one, kept in `self.sub`) and is checked; the parent
        is the bar under the pointer and stays the bar once the pointer moves into the sub
        menu."""
        parent = self.find_item(pg, SUBMENU)
        if not parent:
            self.skipTest(f"{name}: el menú no tiene submenús")
        count = pg.eval(_js(MENU_COUNT_JS, Sel(MENU)))
        desktop.mouse_move(pg, parent["x"], parent["y"])
        end = time.time() + 3
        while self.sub is None and time.time() < end:
            if pg.eval(_js(MENU_COUNT_JS, Sel(MENU))) > count:
                self.sub = pg
            else:
                self.sub, _ = wait_menu_page(skip_ids={pg.tid}, timeout=0.3)
        if self.sub is None:
            self.fail(f"{name}: el mouse sobre una opción con submenú no lo abrió")
        sub, same = self.sub, self.sub is pg
        sub_menu = -1 if same else 0   # the sub menu among the menus shown in its window
        what = f"{name} › opción con submenú abierto"

        parent = self.find_item(pg, SUBMENU)
        self.assertTrue(parent and parent["active"], f"{what}: Steam no la marcó (contextmenu_active): {parent}")
        self.assertBar(pg, ITEM, parent["index"], what=f"{what} (mouse)")
        self.assertMenuGlitch(pg, parent["index"], f"{what} (mouse)")
        self.assertNoOutline(pg, ITEM, parent["index"], what=f"{what} (mouse)")

        with self.subTest(paso="submenú superficie"):
            if same:
                self.check_surface(pg, f"{name} con submenú")
            else:
                desktop.park_mouse(sub)
                self.check_window(sub, f"{name} submenú")
        # pointer into the sub menu (and out of the parent's window when it is another one)
        it = self.find_item(sub, OPTION, sub_menu)
        if not it:
            self.fail(f"{name} submenú: no tiene una opción habilitada")
        desktop.mouse_move(sub, it["x"], it["y"])
        if not same:
            desktop.park_mouse(pg)
        time.sleep(0.3)
        with self.subTest(paso="submenú mouse"):
            self.assertBar(sub, ITEM, it["index"], what=f"{name} submenú (mouse)")
            self.assertMenuGlitch(sub, it["index"], f"{name} submenú (mouse)")
            self.assertNoOutline(sub, ITEM, it["index"], what=f"{name} submenú (mouse)")
        with self.subTest(paso="submenú padre sin mouse"):
            parent = self.find_item(pg, SUBMENU)
            if not (parent and parent["active"]) or not menu_shown(sub):
                self.skipTest(f"{what}: el submenú se cerró al llevar el mouse a sus opciones")
            self.assertBar(pg, ITEM, parent["index"], what=f"{what} (sin mouse)")
            self.assertMenuGlitch(pg, parent["index"], f"{what} (sin mouse)")


class MenuGlitchRulesTest(MenuCase):
    def test_menu_stylesheets(self):
        """The glitch rules a menu window loaded: the tear never on the option holding :hover,
        and every glitch on :hover also on a keyboard / selected state (read from the hidden
        Steam Root Menu window: menu windows stay alive while hidden)."""
        self.require_glitch()
        pg = desktop.by_title("Steam Root Menu")
        if not pg.exists():
            self.skipTest("Steam no tiene la ventana del menú Steam")
        self.assertGlitchRules(pg, "ventana del menú Steam")
