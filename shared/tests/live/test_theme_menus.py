"""Whole theme, side menus and toasts (their windows are transparent: the paper, grid and art
are Big Picture's page under them, composited by gamescope, so no paper or grid minimum is
asked of their own capture): the main menu, every quick access tab (notifications,
friends with a chat open, quick settings, performance, help, soundtracks, Decky) and the
notification toasts, each checked against the contract with a screenshot.

The chat is only opened (never typed into) and closed again; test toasts are local
(NotificationStore.Test*), nothing is sent to anyone."""
import json
import time

from shared.dev.tools import names, steam
from shared.tests.live.contract import ThemeCase

TOASTS = "notificationtoasts_uid2"

# where the plates are now, and whether a finite animation is playing right now: the toast's
# 300ms slide-in plays at once, its fade-out waits out a 5s delay first and must not count
PLATES_JS = r"""JSON.stringify([[...document.querySelectorAll(%s)].map(e => {
  const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height].map(Math.round); }),
  document.getAnimations().some(a => { if (a.playState !== 'running') return false;
    const t = a.effect?.getComputedTiming?.(); if (!t || t.iterations === Infinity) return false;
    const now = a.currentTime ?? 0; return now >= t.delay && now < t.delay + t.activeDuration; })])"""


def wait_plates_still(page, plate, timeout=5.0):
    """Wait until the toast has slid in: its plates keep the same box over two reads and no
    finite animation runs. A capture taken mid slide-in shows the plates' right edges apart."""
    js = PLATES_JS % json.dumps(plate)
    last, end = None, time.time() + timeout
    while time.time() < end:
        boxes, busy = json.loads(page.eval(js))
        if boxes and not busy and boxes == last:
            return True
        last = boxes
        time.sleep(0.15)
    return False


def wait_plates_gone(page, plate, timeout=12.0):
    """Wait until no toast plate is left, so the next test toast is not queued behind one
    still on screen (the capture would catch the old plate and the new one sliding in)."""
    js = f"!document.querySelector({json.dumps(plate)})"
    end = time.time() + timeout
    while time.time() < end:
        if page.eval(js):
            return True
        time.sleep(0.3)
    return False


class MainMenuTest(ThemeCase):
    def test_main_menu(self):
        mm = self.open_main_menu()
        self.check_surface(mm, "menú principal", focus="bar", paper=0, grid=False)


class QuickAccessTest(ThemeCase):
    # Steam's tab ids: (id, name)
    TABS = ((2, "notificaciones"), (4, "configuraciones rápidas"), (5, "rendimiento"),
            (6, "ayuda"), (7, "bandas sonoras"), (999, "decky"))

    def test_every_tab(self):
        for tab, name in self.TABS:
            with self.subTest(pestaña=name):
                qam = self.open_qam_tab(tab)
                self.check_surface(qam, f"acceso rápido {name}", paper=0, grid=False)

    def test_rows_focus(self):
        qam = self.open_qam_tab(4)
        qam.key("right")
        time.sleep(0.8)
        self.check_surface(qam, "acceso rápido fila enfocada", focus="bar",
                           focus_row=".gamepaddialog_Field", paper=0, grid=False)

    def test_friends_list_and_chat(self):
        """Friends tab, then a chat opened with the first friend row (Enter only opens the
        pane; nothing is typed). The chat opened here is closed again."""
        qam = self.open_qam_tab(3)
        self.check_surface(qam, "acceso rápido amigos", paper=0, grid=False)
        # the chat column Steam marks hidden takes no room (it used to stay a 50px sliver with
        # the last chat's avatar, send button and hint wrapped a word a line)
        sliver = qam.eval("[...document.querySelectorAll('.SteamDeckChatsHidden')]"
                          ".map(e => e.getBoundingClientRect().width).filter(w => w > 1)")
        self.assertEqual(sliver, [], "la columna de chat oculta asoma al costado de la lista")
        # a chat on screen: Steam keeps the last chat window mounted, 0px wide, inside the hidden
        # chats column, and that one must not count as an open chat
        chat_js = ("[...document.querySelectorAll('.chatWindow')].some(e => "
                   "!e.closest('.SteamDeckChatsHidden') && e.getBoundingClientRect().width > 50)")
        had_chat = qam.eval(chat_js)
        if not had_chat:
            qam.key("right")
            time.sleep(0.8)
            row = qam.eval("!!document.querySelector('.gpfocus')?.closest('.friend, .favoriteElement')")
            if not row:
                self.skipTest("no hay una fila de amigo para abrir un chat")
            qam.key("enter")
            try:
                steam.wait_for(qam, chat_js, timeout=4)
            except TimeoutError:
                self.skipTest("no se abrió el chat")
        try:
            self.check_surface(qam, "acceso rápido chat abierto", paper=0, grid=False)
        finally:
            if not had_chat:
                qam.eval("document.querySelector('.FriendActionsButton')?.click()")
                time.sleep(0.8)
                qam.eval("""[...document.querySelectorAll('.contextMenuItem')]
                  .find(e => /^(cerrar chat|close chat)$/i.test(e.innerText.trim()))?.click()""")
                time.sleep(0.6)
                qam.key("esc")


class ToastsTest(ThemeCase):
    def test_test_toasts(self):
        shared = self.shared
        appid = shared.eval("collectionStore.localGamesCollection.allApps[0]?.appid ?? null")
        tests = {"TestDownloadComplete": f"({appid})", "TestAchievement": f"({appid})",
                 "TestFriendOnline": "()"}
        avail = shared.eval(f"{json.dumps(list(tests))}.filter(t => typeof NotificationStore[t] === 'function')")
        if not avail:
            self.skipTest("Steam no expone NotificationStore.Test*")
        toasts = steam.page(TOASTS)
        # the plates toasts.css dresses (Steam's classes are hashed: resolve the names)
        plate = names.selector(".shorttemplates_ShortTemplate, "
                               ".standardtemplates_StandardTemplateContainer, "
                               ".notificationcontent_LowBattery")
        for t in avail:
            with self.subTest(toast=t):
                self.assertTrue(wait_plates_gone(toasts, plate), "un toast anterior sigue en pantalla")
                shared.eval(f"Promise.resolve(NotificationStore.{t}{tests[t]}).then(() => 1)", await_promise=True)
                try:
                    steam.wait_for(toasts, f"!!document.querySelector({json.dumps(plate)})", timeout=4)
                except TimeoutError:
                    self.skipTest(f"{t}: no apareció el toast")
                self.assertTrue(wait_plates_still(toasts, plate),
                                f"{t}: el toast no terminó de entrar en 5 s")
                # the toast window is transparent around the plate: no paper minimum, no grid
                # on the window itself (the plate carries it, see test_plate_has_grid)
                self.check_surface(toasts, f"toast {t[4:]}", paper=0, grid=False, settle=0.3)
                grid = toasts.eval(f"""[...document.querySelectorAll({json.dumps(plate)})]
                  .some(e => getComputedStyle(e).backgroundImage.includes('repeating-linear-gradient')
                    || [...e.querySelectorAll('*')].some(c => getComputedStyle(c).backgroundImage
                         .includes('repeating-linear-gradient')))""")
                self.assertTrue(grid, f"{t}: la placa del toast sin cuadrícula")
        wait_plates_gone(toasts, plate)  # the last one leaves before the next test
