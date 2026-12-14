"""Friends list window (popup `friendslist_*`) and chat windows of the desktop client, checked
against the contract (tests/live/contract.py) with a screenshot each, plus the rows' focus:

- the friends list: the whole window, the persona header and its status, the social tab bar
  (search, friend requests, add friend), the window controls, group headings, friend rows,
  favourites, the search field, and the group-chat list; rows take the ink bar with cream text
  on hover and on keyboard focus, and the glitch runs on a child (`.labelHolder`,
  `.groupNameStatusContainer`), never on the row that holds :hover;
- a chat window: the one already open, or one opened for the test by double-clicking a friend
  row (Steam opens a chat on double-click while `bSingleClickActivate` is off) and closed
  again with the window's own close button. Chats open as their own popup (`chat_ChatWindow_<n>`)
  unless the friends list is docked ("single window"); both are handled.

Read only towards other people: nothing is typed into a chat or into the search field, no
message is sent, nobody is invited, added or removed, the online status is left alone. The
chat is opened with a friend who has no unread messages (so nothing is marked read), offline
friends first. Hover, Tab and arrow keys only; Enter and Space are never pressed (they open a
chat on a focused row)."""
import contextlib
import json
import time
import unittest

from shared.tests.live.desktop import driver as desktop
from shared.tests.live.desktop.contract import INK, INK_SOFT, PAPER_HI, DesktopCase, _rgb, close_to

cdp = desktop.cdp

PAPER_LT = "#e0dac1"
MINT = "#6fb39a"

LIST = ".friendlistListContainer"
ROW = ".friendlistListContainer .friend"
FAVORITE = ".quickAccessFriends .friend"
GROUP_HEADER = ".friendlist .groupName"
GROUP_CHAT = ".ChatRoomList .ChatRoomListGroupItem"
SEARCH_BUTTON = ".friendsTabButtonsContainer .searchIconButton"
SEARCH_INPUT = ".friendSearchInput"
# what holds the keyboard: Steam's nav class, or the browser's keyboard focus
KEYBOARD = ":is(.gpfocus, :focus-visible)"

# (selector, name): buttons that take the ink bar on hover (they are only hovered, never
# clicked: friend requests and add friend open other windows)
BUTTONS = (
    (".friendsTabButtonsContainer .searchIconButton", "botón buscar"),
    (".friendsTabButtonsContainer .friendRequestButton", "botón solicitudes de amistad"),
    (".friendsTabButtonsContainer .friendListButton", "botón añadir amigo"),
    (".friendsListSectionTitle .createChatRoomButton", "botón nuevo chat de grupo"),
    (".friendsListSectionTitle .ToggleGroupChatList", "botón plegar chats de grupo"),
)
WINDOW_BUTTON = ".window-controls .windowControlButton"
CLOSE_BUTTON = ".window-controls .closeButton"
MINIMIZE_BUTTON = ".window-controls .minimizeButton"

ACTIVE_TAB = ".chattabs_ChatTab.chattabs_Active"
CHAT_TEXT = ".chatEntry .chatentry_chatTextarea"

# a chat popup: chat DOM and no friends list (the docked chat lives in the friends window)
CHAT_POPUP_JS = "!!document.querySelector('.chatWindow') && !document.querySelector('.friendlist')"
HAS_CHAT_JS = "!!document.querySelector('.chatWindow')"
CHAT_POPUPS_JS = ("[...g_PopupManager.GetPopups()].map(p => p.m_strName)"
                  ".filter(n => /(^|_)ChatWindow_/.test(n))")
# account ids of the friends whose chat has unread messages (opening it would mark them read)
UNREAD_JS = ("(g_FriendsUIApp.m_ChatStore.FriendChatStore.GetFriendsWithUnreadMessages() || [])"
             ".map(c => c.accountid_partner)")
# the friends list popup, read in SharedJSContext (no debugger target needed): null when it is
# closed, false when it is hidden (minimised), true when it is shown
FRIENDS_SHOWN_JS = r"""(() => { const p = [...g_PopupManager.GetPopups()].find(p => /^friendslist/.test(p.m_strName));
  if (!p) return null; const w = p.window;
  return !!(w && !w.closed && w.document.visibilityState === 'visible' && w.innerWidth > 0); })()"""

# a friend row to open a chat with: fully inside the list's scroll box, no unread messages,
# offline first; the point is its avatar, away from the name's menu arrow (a button of its own)
PICK_ROW_JS = r"""((sel, unread) => {
  const box = document.querySelector('.friendlistListContainer')?.getBoundingClientRect();
  if (!box) return null;
  const account = e => { const k = Object.keys(e).find(k => k.startsWith('__reactFiber'));
    let f = k && e[k];
    for (let i = 0; f && i < 8; i++, f = f.return) { const fr = f.memoizedProps && f.memoizedProps.friend;
      if (fr) return fr.accountid ?? fr.m_unAccountID ?? null; }
    return null; };
  const rows = [...document.querySelectorAll(sel)].filter(e => { const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && r.top >= box.top && r.bottom <= box.bottom &&
           e.checkVisibility({opacityProperty: true, visibilityProperty: true}); });
  const ok = rows.filter(e => { const a = account(e); return a !== null && !unread.includes(a); });
  const row = ok.find(e => e.classList.contains('offline')) || ok[0];
  if (!row) return null;
  const r = (row.querySelector('.avatarHolder') || row).getBoundingClientRect();
  const x = r.left + r.width / 2, y = r.top + r.height / 2, hit = document.elementFromPoint(x, y);
  if (!hit || hit.closest(sel) !== row || hit.closest('.ContextMenuButton, a, button')) return null;
  return {x, y};
})(%s, %s)"""

# does a match of `sel` hold the keyboard focus?
KEY_FOCUS_JS = r"""((sel) => { const a = document.activeElement;
  return !!(document.querySelector(sel + '.gpfocus') || (a && a !== document.body && a.matches(sel))); })(%s)"""

# centre of an element, visible or not (a tab's close button shows on hover only)
CENTER_JS = r"""((sel) => { const e = document.querySelector(sel); if (!e) return null;
  const r = e.getBoundingClientRect(); return r.width > 0 ? {x: r.left + r.width / 2, y: r.top + r.height / 2} : null; })(%s)"""


def double_click(pg, x, y):
    """A real double click (two press/release pairs, the second with clickCount 2)."""
    desktop.mouse_move(pg, x, y)
    for count in (1, 2):
        for kind in ("mousePressed", "mouseReleased"):
            pg.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=count)


def chat_popups():
    return desktop.shared().eval(CHAT_POPUPS_JS) or []


def chat_popup_page():
    """The chat popup's target, found by its DOM (its title is a friend's name)."""
    return desktop.find_by_probe(CHAT_POPUP_JS)


def friends_shown():
    """True: the friends list is shown; False: it exists but is hidden; None: it is closed."""
    return desktop.shared().eval(FRIENDS_SHOWN_JS)


def same_rgba(a, b, tol=6, alpha_tol=0.05):
    ca, cb = _rgb(a), _rgb(b)
    return bool(ca and cb and all(abs(ca[i] - cb[i]) <= tol for i in range(3))
                and abs(ca[3] - cb[3]) <= alpha_tol)


class FriendsCase(DesktopCase):
    """Opens the friends list when it is closed or hidden and puts it back as it was."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.restore_friends = None
        shown = friends_shown()
        if not shown:
            cls.restore_friends = MINIMIZE_BUTTON if shown is False else CLOSE_BUTTON
            desktop.steam_url("steam://open/friends")
            end = time.time() + 8
            while not friends_shown():
                if time.time() > end:
                    raise unittest.SkipTest("no se pudo abrir la lista de amigos")
                time.sleep(0.3)
            time.sleep(1.0)
        cls.fr = desktop.friends()
        cls.grid = desktop.get_patch("Cuadrícula") != "No"

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()  # the privacy style leaves the window first
        if cls.restore_friends:
            with contextlib.suppress(Exception):
                desktop.click_el(cls.fr, cls.restore_friends)
                time.sleep(0.5)

    def setUp(self):
        super().setUp()
        desktop.park_mouse(self.fr)

    def tearDown(self):
        with contextlib.suppress(Exception):
            desktop.park_mouse(self.fr)
        super().tearDown()

    # ---------------------------------------------------------------- helpers
    def glitch_on(self):
        return desktop.get_patch("Glitch al enfocar") == "Yes"

    def list_at_top(self):
        """The friend list scrolled to its top (put back after the test), so the first visible
        row is the first row for both the mouse (RECT_JS) and the state (STATE_JS)."""
        sel = json.dumps(LIST)
        before = self.fr.eval(f"document.querySelector({sel})?.scrollTop ?? 0")
        self.fr.eval(f"(() => {{ const e = document.querySelector({sel}); if (e) e.scrollTop = 0; return 1; }})()")
        self.addCleanup(lambda: self.fr.eval(
            f"(() => {{ const e = document.querySelector({sel}); if (e) e.scrollTop = {float(before)}; return 1; }})()"))
        time.sleep(0.2)

    @contextlib.contextmanager
    def hovered(self, page, friendly, index=0, what=""):
        """Mouse over the `index`-th visible match for the block; parked on exit."""
        r = desktop.hover(page, friendly, index, settle=0.15)
        if not r:
            self.fail(f"{what or friendly}: no hay un elemento visible para pasar el mouse")
        try:
            yield r
        finally:
            desktop.park_mouse(page)

    def require_visible(self, page, friendly, what):
        r = desktop.rect(page, friendly)
        if not r:
            self.skipTest(f"{what}: no hay ninguno visible")
        return r

    def tab_from(self, page, start, target, limit=8):
        """Keyboard focus walked with Tab from `start` (focused by script, as a starting point)
        to the first `target`. True when a `target` holds the keyboard focus. The focus is
        dropped again after the test. The window believes it has the OS focus meanwhile
        (:focus-visible needs it)."""
        stack = contextlib.ExitStack()
        stack.enter_context(desktop.focused_window(page))
        self.addCleanup(stack.close)
        s, t = json.dumps(desktop.selector(start)), json.dumps(desktop.selector(target))
        if not page.eval(f"(() => {{ const e = document.querySelector({s}); if (!e) return false;"
                         " e.focus(); return e.contains(document.activeElement); })()"):
            return False
        for _ in range(limit):
            desktop.press(page, "tab")
            time.sleep(0.1)
            if page.eval(KEY_FOCUS_JS % t):
                time.sleep(0.15)
                return True
        return False

    def color_of(self, page, friendly, inside=None):
        """Computed `color` of the first match (inside the first `inside` match, when given)."""
        sel = json.dumps(desktop.selector(friendly))
        root = f"document.querySelector({json.dumps(desktop.selector(inside))})" if inside else "document"
        return page.eval(f"(() => {{ const e = {root}?.querySelector({sel}); return e ? getComputedStyle(e).color : null; }})()")


class FriendsListTest(FriendsCase):
    def test_window(self):
        """The whole window at rest: paper, grid, ink text, palette icons, no Steam blue."""
        data = self.check_surface(self.fr, "lista de amigos", grid=self.grid)
        self.assertGreater(data["texts"], 5, "la lista de amigos casi sin textos: ¿cargó?")

    def test_header(self):
        """Own persona block: name in ink, status in soft ink after a mint square when online
        or in game; Steam's glow and dark fades hidden; the FRIENDS tab label in ink."""
        fr = self.fr
        name = self.color_of(fr, ".currentUserContainer .personanameandstatus_playerName")
        self.assertIsNotNone(name, "no está el nombre propio en la cabecera")
        self.assertTrue(close_to(name, INK), f"nombre propio sin tinta: {name}")
        status = self.color_of(fr, ".currentUserContainer .personanameandstatus_richPresenceLabel")
        self.assertIsNotNone(status, "no está el estado propio en la cabecera")
        self.assertTrue(close_to(status, INK_SOFT), f"estado propio sin tinta suave: {status}")
        label = json.dumps(desktop.selector(".currentUserContainer .personanameandstatus_richPresenceLabel"))
        square = fr.eval(f"""(() => {{ const c = document.querySelector('.currentUserContainer');
          if (!c || !c.matches('.online, .ingame')) return 'n/a';
          const b = getComputedStyle(document.querySelector({label}), '::before');
          return b.content === 'none' ? null : b.backgroundColor; }})()""")
        if square != "n/a":
            self.assertTrue(square and close_to(square, MINT), f"sin el cuadrado menta antes del estado: {square}")
        fades = json.dumps(desktop.selector(".insetshadow_FriendListInsetShadowTop, "
                                            ".insetshadow_FriendListInsetShadowBottom, "
                                            ".currentUserContainer .statusHeaderGlow"))
        shown = fr.eval(f"[...document.querySelectorAll({fades})]"
                        ".filter(e => getComputedStyle(e).display !== 'none')"
                        ".map(e => String(e.className.baseVal ?? e.className).slice(0, 50))")
        self.assertEqual(shown, [], "las sombras oscuras o el brillo de la cabecera siguen a la vista")
        tab = self.color_of(fr, ".socialListTab .tabLabel")
        self.assertTrue(tab and close_to(tab, INK), f"la pestaña AMIGOS sin tinta: {tab}")

    def test_buttons_hover(self):
        """Search, friend requests, add friend, new group chat, fold group chats and the window
        controls: the ink bar with cream glyphs under the mouse (hovered, never clicked)."""
        buttons = list(BUTTONS)
        n = self.fr.eval(f"document.querySelectorAll({json.dumps(WINDOW_BUTTON)}).length") or 0
        buttons += [(WINDOW_BUTTON, f"botón de la ventana {i + 1}", i) for i in range(n)]
        for b in buttons:
            sel, what, index = (b + (0,))[:3]
            with self.subTest(botón=what):
                if not desktop.rect(self.fr, sel, index):
                    self.skipTest(f"{what}: no está visible")
                self.hover_check(self.fr, sel, index, what=what, glitch=False)

    def test_group_headers_hover(self):
        """Group headings: the resting strip under the mouse (not Steam's slate), ink text,
        no outline and no tear on the heading itself."""
        self.list_at_top()
        self.require_visible(self.fr, GROUP_HEADER, "encabezados de grupo")
        strip = self.fr.eval("getComputedStyle(document.documentElement).getPropertyValue('--nier-strip').trim()")
        with self.hovered(self.fr, GROUP_HEADER, what="encabezado de grupo"):
            st = self.state(self.fr, GROUP_HEADER)
            self.assertTrue(same_rgba(st["bg"], strip), f"encabezado de grupo (mouse) sin la franja {strip}: {st}")
            self.assertTrue(close_to(st["color"], INK), f"encabezado de grupo (mouse) sin tinta: {st}")
            self.assertEqual(st["self"], [], f"el glitch corre sobre el encabezado que tiene :hover: {st}")
            self.assertNoOutline(self.fr, GROUP_HEADER, what="encabezado de grupo (mouse)")

    def test_rows_hover(self):
        """A friend row under the mouse: the ink bar, cream name and cream status line."""
        self.list_at_top()
        self.require_visible(self.fr, ROW, "filas de amigos")
        self.hover_check(self.fr, ROW, what="fila de amigo", glitch=False)
        with self.hovered(self.fr, ROW, what="fila de amigo"):
            for part, what in ((".personanameandstatus_playerName", "nombre"),
                               (".personanameandstatus_richPresenceLabel", "línea de estado")):
                c = self.color_of(self.fr, part, inside=ROW + ":hover")
                if c is not None:
                    self.assertTrue(close_to(c, PAPER_HI), f"fila de amigo (mouse): {what} sin crema: {c}")

    def test_rows_hover_glitch(self):
        self.require_glitch()
        self.list_at_top()
        self.require_visible(self.fr, ROW, "filas de amigos")
        with self.hovered(self.fr, ROW, what="fila de amigo"):
            st = self.assertGlitchOnChild(self.fr, ROW, what="fila de amigo (mouse)")
            self.assertTrue(any(k.startswith("labelHolder") for k in st["kids"]),
                            f"fila de amigo (mouse): el glitch no corre en .labelHolder: {st['kids']}")

    def test_rows_keyboard(self):
        """Tab from the list into its rows: the focused row is the ink bar (Steam's .gpfocus or
        the browser's keyboard focus), with no focus ring; an arrow key keeps it on a row."""
        self.list_at_top()
        self.require_visible(self.fr, ROW, "filas de amigos")
        if not self.tab_from(self.fr, LIST, ROW):
            self.skipTest("Tab no llega a las filas de amigos")
        focused = ROW + KEYBOARD
        self.assertBar(self.fr, focused, what="fila de amigo (teclado)")
        self.assertNoOutline(self.fr, focused, what="fila de amigo (teclado)")
        desktop.press(self.fr, "down")
        time.sleep(0.3)
        if self.state(self.fr, focused):  # Steam moved the focus, or the list only scrolled
            self.assertBar(self.fr, focused, what="fila de amigo (teclado, flecha abajo)")
        self.check_surface(self.fr, "lista de amigos con foco de teclado", grid=self.grid)

    def test_rows_keyboard_glitch(self):
        self.require_glitch()
        self.list_at_top()
        if not self.tab_from(self.fr, LIST, ROW):
            self.skipTest("Tab no llega a las filas de amigos")
        st = self.assertGlitchOnChild(self.fr, ROW + KEYBOARD, what="fila de amigo (teclado)")
        self.assertTrue(any(k.startswith("labelHolder") for k in st["kids"]),
                        f"fila de amigo (teclado): el glitch no corre en .labelHolder: {st['kids']}")

    def test_favorites_hover_and_keyboard(self):
        """Favourites (the avatar strip under the persona): ink square with a cream name under
        the mouse and on keyboard focus; the glitch on a child."""
        self.require_visible(self.fr, FAVORITE, "favoritos")
        name = ":is(.playerName, .personanameandstatus_playerName)"
        glitch = self.glitch_on()
        with self.hovered(self.fr, FAVORITE, what="favorito"):
            st = self.state(self.fr, FAVORITE)
            self.assertTrue(close_to(st["bg"], INK), f"favorito (mouse) sin fondo de tinta: {st}")
            c = self.color_of(self.fr, name, inside=FAVORITE + ":hover")
            self.assertTrue(c is None or close_to(c, PAPER_HI), f"favorito (mouse): el nombre sin crema: {c}")
            self.assertNoOutline(self.fr, FAVORITE, what="favorito (mouse)")
            if glitch:
                self.assertGlitchOnChild(self.fr, FAVORITE, what="favorito (mouse)")
        if not self.tab_from(self.fr, ".quickAccessFriends .favoriteElement", FAVORITE, limit=3):
            self.skipTest("Tab no llega a los favoritos")
        focused = FAVORITE + KEYBOARD
        st = self.state(self.fr, focused)
        self.assertIsNotNone(st, "favorito (teclado): ninguno con foco visible")
        self.assertTrue(close_to(st["bg"], INK), f"favorito (teclado) sin fondo de tinta: {st}")
        c = self.color_of(self.fr, name, inside=focused)
        self.assertTrue(c is None or close_to(c, PAPER_HI), f"favorito (teclado): el nombre sin crema: {c}")
        self.assertNoOutline(self.fr, focused, what="favorito (teclado)")
        if glitch:
            self.assertGlitchOnChild(self.fr, focused, what="favorito (teclado)")

    def test_search_field(self):
        """The search field the magnifying glass opens: paper-lt, ink text, an ink inset line
        when focused and no focus ring. Nothing is typed; the field is closed again."""
        fr = self.fr
        sel = json.dumps(desktop.selector(SEARCH_INPUT))
        is_open = f"!!document.querySelector({sel})"
        had = fr.eval(is_open)
        try:
            if not had:
                if not desktop.click_el(fr, SEARCH_BUTTON):
                    self.skipTest("no está el botón de búsqueda")
                desktop.park_mouse(fr)
                try:
                    desktop.wait_for(fr, is_open, timeout=3)
                except TimeoutError:
                    self.fail("el botón de búsqueda no abrió el campo")
            time.sleep(0.4)
            stack = contextlib.ExitStack()
            stack.enter_context(desktop.focused_window(fr))
            self.addCleanup(stack.close)
            fr.eval(f"(() => {{ const e = document.querySelector({sel});"
                    " if (e && document.activeElement !== e) e.focus(); return 1; })()")
            desktop.settle(fr)   # Steam fades the field's box-shadow in over 0.32 s
            st = fr.eval(f"""(() => {{ const e = document.querySelector({sel}), cs = getComputedStyle(e);
              return {{focused: document.activeElement === e, bg: cs.backgroundColor, color: cs.color,
                       shadow: cs.boxShadow}}; }})()""")
            self.assertTrue(st["focused"], f"el campo de búsqueda no toma el foco: {st}")
            self.assertTrue(close_to(st["bg"], PAPER_LT), f"campo de búsqueda sin papel claro: {st}")
            self.assertTrue(close_to(st["color"], INK), f"campo de búsqueda sin tinta: {st}")
            self.assertIn("rgb(74, 71, 64)", st["shadow"], f"campo de búsqueda enfocado sin la línea de tinta: {st}")
            self.assertNoOutline(fr, SEARCH_INPUT, what="campo de búsqueda enfocado")
            self.check_surface(fr, "lista de amigos con búsqueda", grid=self.grid)
        finally:
            if not had:
                self.close_search()
        if not had:
            self.assertFalse(fr.eval(is_open), "no se pudo cerrar el campo de búsqueda")

    def close_search(self):
        """Close the (empty) search field: blur, the magnifying glass again, then Escape in it."""
        fr = self.fr
        sel = json.dumps(desktop.selector(SEARCH_INPUT))
        is_open = f"!!document.querySelector({sel})"
        steps = (lambda: fr.eval(f"document.querySelector({sel})?.blur(); 1"),
                 lambda: desktop.click_el(fr, SEARCH_BUTTON),
                 lambda: (fr.eval(f"document.querySelector({sel})?.focus(); 1"), desktop.press(fr, "esc")))
        for step in steps:
            if not fr.eval(is_open):
                break
            step()
            time.sleep(0.6)
        desktop.park_mouse(fr)

    def test_glitch_rules(self):
        """The glitch rules Steam loaded in this window: never on the element that holds :hover,
        and every one that runs on :hover also runs on keyboard focus."""
        self.assertGlitchRules(desktop.friends(), "amigos")


class GroupChatListTest(FriendsCase):
    """The group chats under the friends list (`.ChatRoomList`)."""

    def setUp(self):
        super().setUp()
        self.require_visible(self.fr, GROUP_CHAT, "chats de grupo")

    def test_rows_hover(self):
        self.hover_check(self.fr, GROUP_CHAT, what="chat de grupo", glitch=False)
        with self.hovered(self.fr, GROUP_CHAT, what="chat de grupo"):
            c = self.color_of(self.fr, ".chatRoomName", inside=GROUP_CHAT + ":hover")
            self.assertTrue(c and close_to(c, PAPER_HI), f"chat de grupo (mouse): el nombre sin crema: {c}")

    def test_rows_hover_glitch(self):
        self.require_glitch()
        with self.hovered(self.fr, GROUP_CHAT, what="chat de grupo"):
            st = self.assertGlitchOnChild(self.fr, GROUP_CHAT, what="chat de grupo (mouse)")
            self.assertTrue(any(k.startswith("groupNameStatusContainer") for k in st["kids"]),
                            f"chat de grupo (mouse): el glitch no corre en .groupNameStatusContainer: {st['kids']}")

    def test_rows_keyboard(self):
        """Tab from the new-group-chat button into the group chats: the ink bar, no ring."""
        if not self.tab_from(self.fr, ".friendsListSectionTitle .createChatRoomButton", GROUP_CHAT, limit=3):
            self.skipTest("Tab no llega a los chats de grupo")
        focused = GROUP_CHAT + KEYBOARD
        self.assertBar(self.fr, focused, what="chat de grupo (teclado)")
        self.assertNoOutline(self.fr, focused, what="chat de grupo (teclado)")
        if self.glitch_on():
            self.assertGlitchOnChild(self.fr, focused, what="chat de grupo (teclado)")


class ChatWindowTest(FriendsCase):
    def test_chat_window(self):
        """A chat: the one already open, or one opened with a friend for the test and closed
        again. The tab strip with the open chat as the ink bar, history, text box (no ring),
        window controls, the contract on the whole window and its glitch rules."""
        before = chat_popups()
        docked_before = bool(self.fr.eval(HAS_CHAT_JS))
        opened, docked = False, docked_before
        try:
            if before:
                chat = chat_popup_page()
                if chat is None:
                    self.skipTest("hay una ventana de chat oculta: no se abre otra")
            elif docked_before:
                chat = self.fr
            else:
                opened = True
                chat, docked = self.open_chat(before)
            desktop.wait_for(chat, "!!document.querySelector('.chatEntry')", timeout=6)
            try:
                desktop.wait_for(chat, desktop.THEMED_JS, timeout=10)
            except TimeoutError:
                self.fail("el tema no llegó a la ventana de chat (CSS Loader no la inyectó en 10 s)")
            time.sleep(0.8)
            self.check_chat(chat, docked)
        finally:
            if opened:
                self.close_chat(before, docked_before)

    def open_chat(self, before):
        """Double-click a friend row (on its avatar) and wait for the chat: a new `ChatWindow_`
        popup, or the chat docked in the friends window. Returns (page, docked)."""
        self.list_at_top()
        unread = desktop.shared().eval(UNREAD_JS) or []
        pick = self.fr.eval(PICK_ROW_JS % (json.dumps(desktop.selector(ROW)), json.dumps(unread)))
        if not pick:
            self.skipTest("no hay un amigo visible (sin mensajes sin leer) para abrir un chat")
        double_click(self.fr, pick["x"], pick["y"])
        desktop.park_mouse(self.fr)
        end = time.time() + 8
        while time.time() < end:
            if [n for n in chat_popups() if n not in before]:
                page = chat_popup_page()
                if page:
                    return page, False
            elif self.fr.eval(HAS_CHAT_JS):
                return self.fr, True
            time.sleep(0.3)
        self.skipTest("el doble clic en la fila no abrió un chat")

    def close_chat(self, before, docked_before):
        """Close whatever chat the test opened: new chat popups with their own close button
        (Steam's popup API if one stays), and a chat docked in the friends list (when there was
        none before) with its tab's close button."""
        def new():
            return [n for n in chat_popups() if n not in before]

        if new():
            page = chat_popup_page()
            if page:
                with contextlib.suppress(cdp.CDPError):
                    desktop.click_el(page, CLOSE_BUTTON)
            end = time.time() + 3
            while new() and time.time() < end:
                time.sleep(0.2)
            if new():
                desktop.shared().eval(f"""(() => {{ const names = {json.dumps(new())};
                  for (const p of g_PopupManager.GetPopups()) if (names.includes(p.m_strName)) p.Close();
                  return 1; }})()""")
                end = time.time() + 3
                while new() and time.time() < end:
                    time.sleep(0.2)
        if not docked_before:
            close = json.dumps(desktop.selector(ACTIVE_TAB + " .chattabs_CloseButton"))
            for _ in range(3):
                if not self.fr.eval(HAS_CHAT_JS):
                    break
                desktop.hover(self.fr, ACTIVE_TAB)  # the tab's close button shows on hover
                time.sleep(0.2)
                p = self.fr.eval(CENTER_JS % close)
                if p:
                    desktop.click(self.fr, p["x"], p["y"])
                desktop.park_mouse(self.fr)
                time.sleep(0.8)
        left = new() + (["chat acoplado"] if not docked_before and self.fr.eval(HAS_CHAT_JS) else [])
        if left:
            raise AssertionError(f"no se pudo cerrar el chat que abrió el test: {left}")

    def check_chat(self, chat, docked):
        self.check_surface(chat, "chat", grid=self.grid)
        self.assertTrue(desktop.rect(chat, ACTIVE_TAB), "el chat sin pestaña activa en la tira")
        self.assertBar(chat, ACTIVE_TAB, what="pestaña del chat abierto")
        self.assertTrue(chat.eval("!!document.querySelector('.chatHistory, .ChatHistoryContainer')"),
                        "el chat sin historial")
        self.assertTrue(desktop.rect(chat, CHAT_TEXT), "el chat sin cuadro de texto")
        self.assertNoOutline(chat, CHAT_TEXT, what="cuadro de texto del chat")
        if not docked:  # the docked chat shares the friends list's controls (FriendsListTest)
            n = chat.eval(f"document.querySelectorAll({json.dumps(WINDOW_BUTTON)}).length") or 0
            if not n:
                with self.subTest(botón="ninguno"):
                    self.skipTest(f"la ventana de chat sin {WINDOW_BUTTON} (¿otra barra de título?)")
            for i in range(n):
                with self.subTest(botón=i + 1):
                    self.hover_check(chat, WINDOW_BUTTON, i, what=f"botón de la ventana de chat {i + 1}", glitch=False)
        if self.glitch_on():
            # the open tab runs the colour split on its row (a child), not the tear on the tab
            self.assertGlitchOnChild(chat, ACTIVE_TAB, what="pestaña del chat abierto")
        self.assertGlitchRules(chat, "chat")


if __name__ == "__main__":
    unittest.main()
