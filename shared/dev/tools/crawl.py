"""Coverage crawler: walks every reachable screen of Steam's Big Picture / game mode and takes
a 4K screenshot (plus a 1600 px JPG) of each, with a coverage report of what was visited and
what was deliberately left alone.

    python3 -m shared.dev.tools.crawl --out .shots/<fecha> [--privacy] [--only area1,area2] [--game APPID]

The in-game area (`juego-en-curso`) launches a game and closes it at the end, so it is opt-in:
it runs only with `--game APPID` (or NIER_CRAWL_GAME=APPID) and only if no game is already
running; otherwise it is logged as skipped with the reason. TerminateApp does not save, so
pick a game with nothing unsaved.

Safety (it is the user's real Steam): the crawler only moves focus with up/down, opens
dropdowns with Enter and closes them with Esc (checking that the shown value did not change),
opens menus/submenus with Enter/Right and closes them with Esc, and presses Enter on a button
only when `may_activate` allows it (never toggles, sliders, list rows, or anything whose text
is in BLOCKLIST). Every page's controls are snapshotted before and after; any difference is
logged as "ALERTA valor cambiado". Left/Right are never pressed inside settings content
(they would move sliders)."""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

from . import names, steam
from .cdp import CDPError, Page

# --------------------------------------------------------------------------- safety rules

# Texts of controls that must never be activated (matched as whole words, ignoring case and
# accents), in Steam's Spanish and English UI.
BLOCKLIST = (
    "Apagar", "Reiniciar", "Suspender", "Formatear", "Buscar actualizaciones", "Cerrar sesión",
    "Cambiar a Escritorio", "Desinstalar", "Eliminar", "Restablecer", "Borrar", "Reparar",
    "Salir", "Instalar", "Actualizar", "Comprar", "Aceptar", "Confirmar", "Enviar", "Activar",
    "Desactivar", "Jugar", "Detener", "Pausar", "Reanudar", "Descargar", "Desconectar",
    "Conectar", "Olvidar", "Bloquear", "Silenciar", "Quitar", "Mover", "Verificar", "Reportar",
    "Denunciar", "Invitar", "Aplicar", "Guardar", "Canjear", "Vincular", "Desvincular",
    "Emparejar", "Probar", "Iniciar", "Finalizar", "Cancelar descarga", "Limpiar", "Vaciar",
    "Agregar a favoritos", "Eliminar de favoritos", "Ocultar", "Cambiar de cuenta",
    # Steam in English
    "Shut Down", "Shutdown", "Power Off", "Restart", "Reboot", "Suspend", "Sleep", "Format",
    "Check for Updates", "Sign Out", "Log Out", "Switch to Desktop", "Exit Big Picture",
    "Uninstall", "Delete", "Remove", "Reset", "Clear", "Repair", "Exit", "Quit", "Leave",
    "Install", "Update", "Buy", "Purchase", "Add to Cart", "Accept", "Confirm", "Send",
    "Submit", "Enable", "Disable", "Activate", "Deactivate", "Turn On", "Turn Off", "Play",
    "Launch", "Start", "Stop", "Pause", "Resume", "Download", "Disconnect", "Connect", "Forget",
    "Block", "Unblock", "Mute", "Unmute", "Move", "Verify", "Report", "Invite", "Apply", "Save",
    "Redeem", "Unlink", "Pair", "Unpair", "Test", "Finish", "Cancel Download", "Wipe", "Empty",
    "Add to Favorites", "Remove from Favorites", "Hide", "Change Account", "Switch Account",
)

# Names of places, not actions, that contain a blocklisted word: removed before matching.
NOT_ACTIONS = ("Remote Play",)

# Buttons allowed to be pressed: they open a sub-page, a list or a dialog with Cancel.
SAFE_OPENERS = (
    "Ver", "Mostrar", "Administrar", "Configurar", "Ajustar", "Detalles", "Más información",
    "Abrir", "Personalizar", "Calibrar", "Editar", "Cambiar", "Seleccionar", "Elegir",
    "Agregar", "Añadir", "Propiedades", "Ver perfil", "Opciones", "Explorar",
    # Steam in English
    "View", "Show", "Manage", "Configure", "Adjust", "Details", "Learn More", "More Info",
    "Open", "Customize", "Calibrate", "Edit", "Change", "Select", "Choose", "Add",
    "Properties", "View Profile", "Options", "Browse", "Explore",
)

NEVER_ACTIVATE = {"toggle", "slider", "item", "input"}


def normalize(text):
    """Lowercase, accents stripped, whitespace collapsed."""
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().casefold()


def _has_word(text, phrase):
    return re.search(r"(?<!\w)" + re.escape(normalize(phrase)) + r"(?!\w)", normalize(text)) is not None


def is_blocklisted(text):
    """True if `text` contains any BLOCKLIST phrase as whole words (NOT_ACTIONS aside)."""
    t = normalize(text)
    for place in NOT_ACTIONS:
        t = re.sub(r"(?<!\w)" + re.escape(normalize(place)) + r"(?!\w)", " ", t)
    return any(_has_word(t, p) for p in BLOCKLIST)


def is_safe_opener(text):
    """True if `text` starts with one of SAFE_OPENERS (whole word)."""
    t = normalize(text)
    return any(re.match(re.escape(normalize(p)) + r"(?!\w)", t) for p in SAFE_OPENERS)


def may_activate(kind, text):
    """Whether the crawler may press Enter/A on a focused control.
    dropdown -> yes (it is closed again with Esc); nav (tab, plugin entry, submenu) -> yes;
    button -> only a SAFE_OPENER; toggle, slider, list row, input -> never.
    Blocklisted text always wins."""
    if is_blocklisted(text):
        return False
    if kind in NEVER_ACTIVATE:
        return False
    if kind in ("dropdown", "nav"):
        return True
    if kind == "button":
        return is_safe_opener(text)
    return False


def slug(text, limit=40):
    t = normalize(text)
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return (t[:limit].rstrip("-")) or "x"


# --------------------------------------------------------------------------- DOM helpers

def _sel(friendly):
    return names.selector(friendly)


SEL = {
    "dropdown": _sel(".gamepaddropdown_DropDownControlButton"),
    "toggle": _sel(".gamepaddialog_Toggle"),
    "on": _sel(".gamepaddialog_On"),
    "slider": _sel(".gamepadslider_SliderControlAndNotches"),
    "field": _sel(".gamepaddialog_Field"),
    "label": _sel(".gamepaddialog_FieldLabel"),
    "pagelist": _sel(".gamepadpagedsettings_PagedSettingsDialog_PageListItem"),
    "tab": _sel(".gamepadtabbedpage_Tab"),
    "qamtab": _sel(".quickaccessmenu_Tab"),
    "modal": ", ".join([_sel(".gamepaddialog_ModalPosition"), _sel(".DialogModalPosition")]),
    "key": _sel(".virtualkeyboard_KeyboardKey"),
}
MENU = ".contextMenuItem"
MENU_ROOT = ".BasicContextMenuModal, .contextMenuItem"

FOCUS_JS = """(() => {
  const S = %s;
  const el = document.querySelector('.gpfocus');
  if (!el) return null;
  let kind = 'item';
  if (el.closest(S.dropdown)) kind = 'dropdown';
  else if (el.matches(S.toggle) || el.querySelector(S.toggle)) kind = 'toggle';
  else if (el.closest(S.slider) || el.querySelector(S.slider)) kind = 'slider';
  else if (el.matches('input, textarea') || el.querySelector('input, textarea')) kind = 'input';
  else if (el.classList.contains('contextMenuItem')) kind = 'menuitem';
  else if (el.classList.contains('DialogButton')) kind = 'button';
  const field = el.closest(S.field);
  const lab = field ? (field.querySelector(S.label) || field) : null;
  const first = s => (s || '').trim().split('\\n')[0].trim();
  const same = window.__nierLast === el;
  window.__nierLast = el;
  return {kind, same, label: first(lab && lab.innerText), text: first(el.innerText),
          aria: el.getAttribute('aria-label') || '',
          disabled: el.classList.contains('Disabled') || el.getAttribute('aria-disabled') === 'true'};
})()""" % json.dumps(SEL)

STATE_JS = """(() => {
  const S = %s;
  const out = [];
  for (const t of document.querySelectorAll(S.toggle)) out.push('T' + (t.matches(S.on) ? 1 : 0));
  for (const d of document.querySelectorAll(S.dropdown)) out.push('D' + d.innerText.trim());
  for (const s of document.querySelectorAll(S.slider))
    out.push('S' + [...s.querySelectorAll('[style]')].map(e => e.getAttribute('style')).join(';'));
  return out;
})()""" % json.dumps(SEL)


# --------------------------------------------------------------------------- crawler

class Crawler:
    SETTLE = 0.5

    def __init__(self, out, privacy=False, game=None):
        self.out = Path(out)
        self.privacy = privacy
        self.game = int(game) if game else None  # opt-in appid for the in-game area
        self.visited, self.skipped, self.alerts = [], [], []
        self.counters = {}
        self.jobs = []
        self.bp = steam.page(steam.BP)
        self.qam = steam.page(steam.QAM)
        self.mm = steam.page(steam.MAINMENU)
        self.sh = steam.page(steam.SHARED)
        self.toasts = Page("^notificationtoasts_uid2$")
        css = (Path(__file__).with_name("privacy_mode.css")).read_text(encoding="utf-8")
        self.privacy_css = css
        self.game_started = None
        self.saved_patches = {}

    # ---- recording
    def shot(self, area, item, suffix="", settle=None):
        time.sleep(self.SETTLE if settle is None else settle)
        if self.privacy:
            self.inject_privacy()
        n = self.counters.get(area, 0) + 1
        self.counters[area] = n
        rel = f"{area}/{n:03d}-{slug(item)}{suffix}.png"
        path = self.out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        steam.gamescope_shot(path)
        self._thumb(path)
        self.visited.append({"area": area, "item": item, "shot": rel})
        print(f"  [{area}] {item}{suffix}", flush=True)
        return rel

    def window_shot(self, area, item, pg, settle=None):
        """Capture one Steam window through the debugger: used over a running game, where
        gamescope's screenshot only shows the game plane (the overlay is not in it)."""
        time.sleep(self.SETTLE if settle is None else settle)
        if self.privacy:
            self.inject_privacy()
        n = self.counters.get(area, 0) + 1
        self.counters[area] = n
        rel = f"{area}/{n:03d}-{slug(item)}-ventana.png"
        path = self.out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        pg.screenshot(str(path))
        self._thumb(path)
        self.visited.append({"area": area, "item": item, "shot": rel})
        print(f"  [{area}] {item} (ventana)", flush=True)
        return rel

    def _thumb(self, png):
        png = png.resolve()
        jpg = png.with_suffix(".jpg")
        if shutil.which("vipsthumbnail"):
            cmd = ["vipsthumbnail", str(png), "-s", "1600", "-o", f"{jpg}[Q=82]"]
        else:
            cmd = ["ffmpeg", "-loglevel", "error", "-y", "-i", str(png), "-vf", "scale=1600:-1",
                   "-q:v", "3", str(jpg)]
        self.jobs.append(subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))

    def skip(self, area, item, reason):
        self.skipped.append({"area": area, "item": item, "reason": reason})
        print(f"  [{area}] SALTADO {item}: {reason}", flush=True)

    def alert(self, area, item, detail):
        reason = f"ALERTA valor cambiado: {detail}"
        self.alerts.append({"area": area, "item": item, "reason": reason})
        self.skip(area, item, reason)

    # ---- privacy
    def _privacy_pages(self):
        return [self.bp, self.qam, self.mm, self.toasts]

    def inject_privacy(self):
        js = ("(() => { let s = document.getElementById('nier-privacy');"
              " if (!s) { s = document.createElement('style'); s.id = 'nier-privacy';"
              " document.head.appendChild(s); }"
              f" s.textContent = {json.dumps(self.privacy_css)}; return 1; }})()")
        for pg in self._privacy_pages():
            try:
                pg.eval(js)
            except (CDPError, OSError):
                pass

    def remove_privacy(self):
        for pg in self._privacy_pages():
            try:
                pg.eval("document.getElementById('nier-privacy')?.remove(); 1")
            except (CDPError, OSError):
                pass

    # ---- low level
    def js(self, pg, code, await_promise=False):
        return pg.eval(code, await_promise=await_promise)

    def key(self, pg, name, wait=0.35):
        pg.key(name)
        time.sleep(wait)

    def focus(self, pg):
        return self.js(pg, FOCUS_JS)

    def state(self, pg):
        return self.js(pg, STATE_JS)

    def route(self):
        return self.js(self.sh, "SteamUIStore.ActiveWindowInstance.m_locationPathname")

    def go(self, path, wait=1.3):
        steam.close_side_menus()
        time.sleep(0.3)
        steam.navigate(path)
        time.sleep(wait)

    def menu_open(self, pg):
        return self.js(pg, f"document.querySelectorAll({json.dumps(MENU)}).length")

    def modal_open(self, pg):
        return self.js(pg, f"!!document.querySelector({json.dumps(SEL['modal'])})")

    def close_menu(self, pg, area, item):
        """Esc while a menu is open in `pg` (at most 3 times); never presses Esc without one."""
        for _ in range(3):
            if not self.menu_open(pg):
                return True
            self.key(pg, "esc", 0.5)
        if self.menu_open(pg):
            self.skip(area, item, "ALERTA el menú no se cerró con Esc")
            return False
        return True

    def wait_until(self, fn, timeout=3.0, step=0.15):
        end = time.time() + timeout
        while time.time() < end:
            v = fn()
            if v:
                return v
            time.sleep(step)
        return fn()

    # ---- controls
    def open_dropdown(self, pg, area, item):
        """Enter on the focused dropdown, capture its list, Esc, check the value is unchanged."""
        before = self.focus(pg)["text"]
        state0 = self.state(pg)
        self.key(pg, "enter", 0.6)
        host = None
        for cand in (pg, self.bp, self.qam):
            if self.wait_until(lambda c=cand: self.menu_open(c), timeout=1.2):
                host = cand
                break
        if host is None:
            self.skip(area, item, "el desplegable no mostró su lista")
            return
        self.shot(area, item, "-abierto")
        self.close_menu(host, area, item)
        time.sleep(0.3)
        after = (self.focus(pg) or {}).get("text")
        if after != before or self.state(pg) != state0:
            self.alert(area, item, f"antes {before!r}, después {after!r}")
            if self.menu_open(host):
                self.key(host, "esc", 0.5)
            raise PageAlert(item)

    def press_button(self, pg, area, item):
        """Enter on an allowed button; capture what it opened and back out (Cancel or Esc)."""
        route0, state0 = self.route(), self.state(pg)
        self.key(pg, "enter", 1.0)
        if self.modal_open(pg):
            self.shot(area, item, "-abierto")
            clicked = self.js(pg, """(() => {
              const b = [...document.querySelectorAll('.DialogButton')]
                .find(b => /^(cancelar|cancel|cerrar|volver|atr[aá]s)$/i.test((b.innerText || '').trim()));
              if (b) { b.click(); return true; } return false; })()""")
            time.sleep(0.6)
            if self.modal_open(pg):
                self.key(pg, "esc", 0.6)
            if not clicked:
                self.skip(area, item, "diálogo sin botón Cancelar: cerrado con Esc")
        elif self.menu_open(pg):
            self.shot(area, item, "-abierto")
            self.close_menu(pg, area, item)
        elif self.route() != route0:
            self.shot(area, item, "-abierto", settle=0.8)
            self.key(pg, "esc", 1.0)
            if self.route() != route0:
                steam.navigate(route0)
                time.sleep(1.2)
            return "navigated"  # the page was rebuilt: the caller re-finds its place
        else:
            self.skip(area, item, "el botón no abrió nada visible")
        time.sleep(0.3)
        if self.state(pg) != state0:
            self.alert(area, item, "los controles de la página cambiaron tras el botón")
            raise PageAlert(item)

    def walk_rows(self, pg, area, prefix, max_steps=60, nav_buttons=False, recover=None):
        """Focus every row below the current focus with Down; capture each, open dropdowns,
        press allowed buttons. Stops when Down no longer moves the focus. `recover()` puts the
        focus back on the first row after a button navigated away (the walk then replays its
        Down presses to get back to where it was)."""
        seen = set()
        state0, route0 = self.state(pg), self.route()
        self.focus(pg)  # remember the starting element
        try:
            for step in range(max_steps):
                f = self.focus(pg)
                if f is None:
                    break
                text = f["text"] or f["aria"]
                name = " › ".join(x for x in (prefix, f["label"], text if text != f["label"] else "") if x)
                if name not in seen:
                    seen.add(name)
                    self.shot(area, name, "-foco")
                    kind = "nav" if (nav_buttons and f["kind"] == "button") else f["kind"]
                    if f["disabled"]:
                        pass
                    elif kind == "dropdown":
                        if may_activate("dropdown", text):
                            self.open_dropdown(pg, area, name)
                        else:
                            self.skip(area, name, "desplegable con texto de la lista negra")
                    elif kind == "button":
                        if may_activate("button", text):
                            if self.press_button(pg, area, name) == "navigated":
                                if not self._replay(pg, recover, step, text):
                                    self.skip(area, prefix + " › resto de la página",
                                              "no se pudo volver a la fila tras el botón")
                                    return
                        else:
                            why = ("texto en la lista negra" if is_blocklisted(text)
                                   else "botón de acción: no se activa (regla de seguridad)")
                            self.skip(area, name, why)
                self.key(pg, "down")
                moved = self.focus(pg)
                if moved is None or moved["same"]:
                    break
        except PageAlert:
            return
        if self.route() != route0:
            self.skip(area, prefix, f"el recorrido terminó en otra ruta ({self.route()})")
            return
        state1 = self.state(pg)
        if state1 != state0:
            diff = [f"{a}->{b}" for a, b in zip(state0, state1) if a != b] or [f"{len(state0)}->{len(state1)} controles"]
            self.alert(area, prefix, "controles distintos al terminar: " + "; ".join(diff)[:200])

    def _replay(self, pg, recover, step, text):
        if recover is None:
            return False
        recover()
        for _ in range(step):
            self.key(pg, "down", 0.25)
        time.sleep(0.3)
        f = self.focus(pg)
        return bool(f) and (f["text"] or f["aria"]) == text

    # ------------------------------------------------------------------ areas
    def area_menu_principal(self):
        a = "menu-principal"
        self.go("/library/home")
        steam.open_main_menu()
        time.sleep(1.0)
        items = self.js(self.mm, "[...document.querySelectorAll('.Focusable')].filter(e => !e.querySelector('.Focusable')).map(e => e.innerText.trim())")
        # walk to the first entry, then capture each
        for _ in range(len(items) + 1):
            f = self.focus(self.mm)
            if f and f["text"] == items[0]:
                break
            self.key(self.mm, "down")
        for _ in items:
            f = self.focus(self.mm)
            self.shot(a, f["text"] if f else "?", "-foco")
            self.key(self.mm, "down")
        steam.close_side_menus()

    def area_configuracion(self):
        a = "configuracion"
        self.go("/settings")
        pages = self.js(self.bp, f"[...document.querySelectorAll({json.dumps(SEL['pagelist'])})].map(e => e.innerText.trim())")
        routes = []
        for i, name in enumerate(pages):
            self.js(self.bp, f"document.querySelectorAll({json.dumps(SEL['pagelist'])})[{i}].click()")
            time.sleep(0.5)
            routes.append(self.route())
        for name, route in zip(pages, routes):
            self.go("/library/home", 0.8)
            self.go(route, 1.4)
            f = self.focus(self.bp)
            if not f or f["text"] != name:
                self.skip(a, name, f"el foco no quedó en la lista de páginas ({f and f['text']!r})")
                continue
            self.shot(a, name)
            self.key(self.bp, "right", 0.6)
            f = self.focus(self.bp)
            if f and f["text"] == name:
                self.skip(a, name + " › filas", "la página no tiene filas enfocables")
                continue
            def recover(route=route):
                self.go("/library/home", 0.8)
                self.go(route, 1.4)
                self.key(self.bp, "right", 0.6)
            self.walk_rows(self.bp, a, name, max_steps=70, recover=recover)

    def _qam_rail(self, index):
        """Open the QAM with the focus on rail entry `index` (0 = top)."""
        steam.close_side_menus()
        time.sleep(0.4)
        steam.open_qam()
        time.sleep(1.0)
        for _ in range(2):
            # the QAM may reopen with the focus inside a panel (e.g. on a notification): Left
            # goes back to the rail, but never on a slider (Left would move it)
            if self._on_qam_tab():
                break
            f = self.focus(self.qam)
            if not f or f["kind"] == "slider":
                break
            self.key(self.qam, "left", 0.4)
        if not self._on_qam_tab():
            raise RuntimeError("el acceso rápido no abrió con el foco en el riel")
        n = self.js(self.qam, f"document.querySelectorAll({json.dumps(SEL['qamtab'])}).length")
        for _ in range(n):
            self.key(self.qam, "up", 0.2)
        for _ in range(index):
            self.key(self.qam, "down", 0.25)
        time.sleep(0.4)
        if index == n - 1:
            self._decky_back_to_list()
        return n

    def _on_qam_tab(self):
        return self.js(self.qam, f"!!document.querySelector('.gpfocus')?.matches({json.dumps(SEL['qamtab'])})")

    def _decky_back_to_list(self):
        """Decky reopens on the last plugin shown: go back to its plugin list (UI only)."""
        self.js(self.sh, "window.DeckyPluginLoader?.deckyState?.closeActivePlugin?.(); 1")
        time.sleep(0.8)

    def _decky_plugins(self):
        return self.js(self.qam, """[...document.querySelectorAll('.DialogButton')].filter(b => {
          const r = b.getBoundingClientRect(); return r.width > 0 && r.y >= 50 && (b.innerText || '').trim(); })
          .map(b => b.innerText.trim())""")

    def _qam_title(self, i, n):
        label = self.js(self.qam, f"document.querySelectorAll({json.dumps(SEL['qamtab'])})[{i}]?.getAttribute('aria-label')")
        # the friends and Decky tabs carry no aria-label; they are always 2nd and last
        return label or ("Amigos y chat" if i == 1 else "Decky" if i == n - 1 else f"pestaña {i + 1}")

    def area_acceso_rapido(self):
        a = "acceso-rapido"
        n = self._qam_rail(0)
        titles = []
        for i in range(n):
            self._qam_rail(i)
            title = self._qam_title(i, n)
            titles.append(title)
            self.shot(a, title, "-foco")
            if i == n - 1:  # Decky: plugin list, each plugin panel
                plugins = self._decky_plugins()
                for k, plugin in enumerate(plugins):
                    self._qam_rail(i)
                    self.key(self.qam, "right", 0.6)
                    # the panel remembers its last focus: go to the top, then Down to the entry
                    for _ in range(len(plugins) + 3):
                        self.key(self.qam, "up", 0.25)
                        if self.focus(self.qam)["same"]:
                            break
                    for _ in range(len(plugins) + 3):
                        f = self.focus(self.qam)
                        if f and f["text"] == plugin:
                            break
                        self.key(self.qam, "down", 0.3)
                    if self.focus(self.qam)["text"] != plugin or not may_activate("nav", plugin):
                        self.skip(a, f"Decky › {plugin}", "no se pudo enfocar la entrada del plugin")
                        continue
                    self.key(self.qam, "enter", 1.2)
                    self.shot(a, f"Decky › {plugin}")
                    self.key(self.qam, "down", 0.4)
                    self.walk_rows(self.qam, a, f"Decky › {plugin}", max_steps=40)
            elif i == 1:
                pass  # friends: covered (read-only) by area_amigos
            else:
                self.key(self.qam, "right", 0.6)
                if self._on_qam_tab():
                    self.skip(a, title + " › filas", "el panel no tiene filas enfocables")
                else:
                    self.walk_rows(self.qam, a, title, max_steps=40)
        self._decky_back_to_list()
        steam.close_side_menus()

    def _tabs(self):
        return self.js(self.bp, f"[...document.querySelectorAll({json.dumps(SEL['tab'])})].map(e => e.innerText.trim().split('\\n')[0])")

    def _click_tab(self, i):
        self.js(self.bp, f"document.querySelectorAll({json.dumps(SEL['tab'])})[{i}].click()")
        time.sleep(1.0)

    def _walk_menu(self, pg, area, base, reopen):
        items = reopen()
        if not items:
            self.skip(area, base, "el menú contextual no se abrió")
            return
        self.shot(area, base, "-abierto")
        for k, it in enumerate(items):
            if k:
                if not reopen():
                    break
                for _ in range(k):
                    self.key(pg, "down", 0.25)
            f = self.focus(pg)
            if not f or f["text"] != it:
                self.skip(area, f"{base} › {it}", "no se pudo enfocar el elemento")
                self.close_menu(pg, area, base)
                continue
            count0 = self.menu_open(pg)
            self.key(pg, "right", 0.6)
            if self.menu_open(pg) > count0:
                self.shot(area, f"{base} › {it}", "-abierto")
            elif normalize(it).startswith("propiedades") and may_activate("button", it):
                route0 = self.route()
                self.key(pg, "enter", 1.5)
                if not self.menu_open(pg):
                    self.shot(area, f"{base} › {it}", "-abierto")
                    self.key(pg, "esc", 1.0)
                    if self.route() != route0:
                        steam.navigate(route0)
                        time.sleep(1.0)
            elif k:
                self.skip(area, f"{base} › {it}", "acción directa, no submenú: no se activa")
            self.close_menu(pg, area, base)

    def area_biblioteca(self):
        a = "biblioteca"
        self.go("/library")
        tabs = self._tabs()
        for i, t in enumerate(tabs):
            self.go("/library", 1.0)
            self._click_tab(i)
            self.shot(a, t)
            if i == 0:
                # context menu (F9) on the first game of the grid
                self.key(self.bp, "down", 0.5)
                def reopen():
                    self.close_menu(self.bp, a, "menú contextual")
                    self.key(self.bp, "f9", 0.8)
                    return self.js(self.bp, f"[...document.querySelectorAll({json.dumps(MENU)})].map(e => e.innerText.trim())")
                if self.focus(self.bp):
                    self._walk_menu(self.bp, a, "menú contextual", reopen)

    def _installed(self):
        return self.js(self.sh, "collectionStore.localGamesCollection.allApps.map(a => a.appid)") or []

    def _appid(self):
        """The game whose page is browsed (never launched here): the --game one if installed,
        otherwise the first installed game."""
        ids = self._installed()
        return self.game if self.game in ids else ids[0]

    def area_juego(self):
        a = "juego"
        appid = self._appid()
        page = f"/library/app/{appid}"
        self.go(page, 2.0)
        self.shot(a, "página de juego", "-foco")
        for i, t in enumerate(self._tabs()):
            self._click_tab(i)
            self.js(self.bp, f"document.querySelectorAll({json.dumps(SEL['tab'])})[{i}].scrollIntoView({{block: 'start'}})")
            self.shot(a, f"pestaña {t}", settle=0.8)
        self.go(page, 1.5)

        def reopen():
            self.close_menu(self.bp, a, "Administrar")
            self.js(self.bp, "document.querySelector('[aria-label=\"Administrar\"]')?.click()")
            time.sleep(0.8)
            return self.js(self.bp, f"[...document.querySelectorAll({json.dumps(MENU)})].map(e => e.innerText.trim())")
        self._walk_menu(self.bp, a, "menú Administrar", reopen)
        self.close_menu(self.bp, a, "menú Administrar")

    def _kbd(self, show=True):
        fn = "SetVirtualKeyboardVisible" if show else "SetVirtualKeyboardHidden"
        self.js(self.sh, f"SteamUIStore.ActiveWindowInstance.m_VirtualKeyboardManager.{fn}()")
        time.sleep(0.8)

    def _press_vk(self, selector_js):
        self.js(self.bp, f"""(() => {{ const k = {selector_js}; if (!k) return false;
          for (const t of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'])
            k.dispatchEvent(new PointerEvent(t, {{bubbles: true}})); return true; }})()""")
        time.sleep(0.8)

    def area_busqueda_y_teclado(self):
        a, k = "busqueda", "teclado"
        self.go("/search", 1.5)
        self.shot(a, "búsqueda")
        for i, t in enumerate(self._tabs()):
            self._click_tab(i)
            self.shot(a, f"pestaña {t}")
        self.js(self.bp, "document.querySelector('input')?.focus()")
        self._kbd(True)
        keys = json.dumps(SEL["key"])
        self.shot(k, "letras")
        self._press_vk(f"[...document.querySelectorAll({keys})].find(e => e.innerText.trim() === 'MAYÚS')")
        self.shot(k, "mayúsculas y símbolos")
        self._press_vk(f"[...document.querySelectorAll({keys})].find(e => e.innerText.trim() === 'MAYÚS')")
        self._press_vk("document.querySelector('[class*=KeyTheme_SwitchKeys_Steam]')")
        self.shot(k, "emojis y objetos de Steam")
        self._press_vk("[...document.querySelectorAll('*')].find(e => e.children.length === 0 && e.innerText?.trim() === 'ABC')")
        typed = self.js(self.bp, "document.querySelector('input')?.value || ''")
        if typed:
            self.alert(k, "campo de búsqueda", f"quedó texto escrito {typed!r}")
            self.js(self.bp, "(() => { const i = document.querySelector('input'); if (i) i.value = ''; })()")
        self.skip(k, "cambio de distribución (idioma)", "cambiaría la distribución activa del usuario")
        self._kbd(False)

    def area_multimedia_descargas(self):
        self.go("/media/grid", 1.5)
        self.shot("multimedia", "Multimedia")
        tabs = self._tabs()
        for i, t in enumerate(tabs):
            self._click_tab(i)
            self.shot("multimedia", f"pestaña {t}")
        self.go("/library/downloads", 1.5)
        self.shot("descargas", "Descargas")

    def area_amigos(self):
        """Friends panel (QAM), its filters, a chat window and the friend actions menu.
        Nothing is ever typed; the chat it opens is closed again at the end."""
        a = "amigos"
        self.go("/library/home", 0.8)
        self._qam_rail(1)
        self.shot(a, "Amigos y chat")
        title_js = "(document.querySelector('.friendlist')?.innerText || '').trim().split('\\n')[0]"
        n = self.js(self.qam, "document.querySelectorAll('.FriendsListTab').length") or 0
        for i in range(n):
            self.js(self.qam, f"document.querySelectorAll('.FriendsListTab')[{i}].click()")
            time.sleep(0.8)
            self.shot(a, f"filtro {i + 1} {self.js(self.qam, title_js)}")
        if n:
            self.js(self.qam, "document.querySelectorAll('.FriendsListTab')[0].click()")
            time.sleep(0.6)
        # the chat pane is only drawn while the focus is inside it
        chat_js = "!!document.querySelector('.SteamDeckChatsFocusWithin .chatWindow')"
        opened_chat = False
        if not self.js(self.qam, chat_js):
            # Enter on a friend row opens the chat with them (an explicit exception to "never
            # Enter on a row": it only opens a pane; the text box is never typed into)
            self.key(self.qam, "right", 0.6)
            f = self.focus(self.qam)
            row = self.js(self.qam, "!!document.querySelector('.gpfocus')?.closest('.friend, .favoriteElement')")
            if f and row and f["kind"] != "input":
                self.shot(a, "lista de amigos", "-foco")
                self.key(self.qam, "enter", 1.5)
                opened_chat = bool(self.wait_until(lambda: self.js(self.qam, chat_js), timeout=3))
        if not self.js(self.qam, chat_js):
            self.skip(a, "ventana de chat", "no se pudo abrir un chat sin escribir")
        else:
            self.shot(a, "ventana de chat")
            self.js(self.qam, "document.querySelector('.FriendActionsButton')?.click()")
            time.sleep(0.8)
            if self.menu_open(self.qam):
                self.shot(a, "menú de acciones del amigo", "-abierto")
                if opened_chat:  # leave the friends panel as it was: close the chat we opened
                    self.js(self.qam, f"""[...document.querySelectorAll({json.dumps(MENU)})]
                      .find(e => /^cerrar chat$/i.test(e.innerText.trim()))?.click()""")
                    time.sleep(0.6)
                self.close_menu(self.qam, a, "menú de acciones del amigo")
            else:
                self.skip(a, "menú de acciones del amigo", "no se encontró el botón de acciones")
        self.skip(a, "perfil del amigo", "página web de la Comunidad (steamcommunity.com): fuera de "
                  "alcance del tema y con datos del amigo")
        steam.close_side_menus()
        time.sleep(0.5)

    def area_apagado(self):
        a = "apagado"
        self.go("/library/home", 1.0)
        self.js(self.sh, "DFL.Navigation.OpenPowerMenu()")
        time.sleep(1.0)
        self.shot(a, "menú de apagado", "-abierto")
        for pg in (self.bp, self.mm, self.qam):
            if self.menu_open(pg):
                self.close_menu(pg, a, "menú de apagado")
        if self.menu_open(self.bp) or self.modal_open(self.bp):
            self.key(self.bp, "esc", 0.6)

    def area_notificaciones(self):
        a = "notificaciones"
        self.go("/library/home", 1.0)
        appid = self._appid()
        tests = {"TestDownloadComplete": f"({appid})", "TestAchievement": f"({appid})",
                 "TestFriendOnline": "()"}
        avail = self.js(self.sh, f"{json.dumps(list(tests))}.filter(t => typeof NotificationStore[t] === 'function')")
        if not avail:
            self.skip(a, "toast", "Steam no expone pruebas de notificaciones (NotificationStore.Test*)")
            return
        for t in avail:  # local test toasts: nothing is sent to anyone
            self.js(self.sh, f"Promise.resolve(NotificationStore.{t}{tests[t]}).then(() => 1)", await_promise=True)
            time.sleep(1.2)
            self.shot(a, f"toast {t[4:]}", settle=0.1)
            time.sleep(6.0)
        self._qam_rail(0)
        self.shot(a, "bandeja de notificaciones")
        steam.close_side_menus()

    def area_tienda(self):
        self.skip("tienda", "La Tienda", "página web, fuera de alcance")

    def _running(self):
        return self.js(self.sh, "SteamUIStore.RunningApps.map(a => a.appid)") or []

    def area_juego_en_curso(self):
        a = "juego-en-curso"
        if self.game is None:
            self.skip(a, "superposición", "no se lanza ningún juego sin pedirlo: "
                      "usar --game APPID o NIER_CRAWL_GAME=APPID")
            return
        appid = self.game
        if appid not in self._installed():
            self.skip(a, "superposición", f"el juego {appid} (--game) no está instalado")
            return
        if self._running():
            self.skip(a, "superposición", "ya había un juego en curso: no se toca")
            return
        self.go("/library/home", 1.0)
        self.js(self.sh, f"SteamClient.Apps.RunGame('{appid}', '', -1, 100)")
        self.game_started = appid
        if not self.wait_until(lambda: appid in self._running(), timeout=60, step=1):
            self.skip(a, "superposición", "el juego no arrancó en 60 s")
            return
        has_window = (f"SteamUIStore.ActiveWindowInstance.m_CompositionStateStore"
                      f".BHasAnyFocusableWindowsForAppID({appid})")
        self.wait_until(lambda: self.js(self.sh, has_window), timeout=150, step=2)
        time.sleep(20)  # past the splash screens
        self.shot(a, "juego en curso")
        # the Steam and "..." buttons bring the overlay up over the game; gamescope's
        # screenshot leaves the overlay out, so the overlay windows are captured directly
        self.js(self.sh, "SteamUIStore.ActiveWindowInstance.OnHomeButtonPressed()")
        time.sleep(1.5)
        self.window_shot(a, "menú principal sobre el juego", self.mm)
        steam.close_side_menus()
        time.sleep(1.0)
        self.js(self.sh, "SteamUIStore.ActiveWindowInstance.OnQuickAccessButtonPressed()")
        time.sleep(1.5)
        self.window_shot(a, "acceso rápido sobre el juego", self.qam)
        steam.close_side_menus()
        time.sleep(0.6)
        self.go(f"/library/app/{appid}", 1.8)
        self.shot(a, "página del juego en curso")
        self.stop_game()
        self.go("/library/home", 1.5)
        self.shot(a, "inicio tras cerrar el juego")

    def stop_game(self):
        if not self.game_started:
            return
        appid = self.game_started
        if appid in self._running():
            self.js(self.sh, f"SteamClient.Apps.TerminateApp('{appid}', false)")
            if not self.wait_until(lambda: appid not in self._running(), timeout=90, step=1):
                self.skip("juego-en-curso", "cerrar el juego", "ALERTA el juego sigue en curso tras 90 s")
                return
        self.game_started = None

    def theme_patches(self):
        theme = json.loads((steam.THEME_DIR / "theme.json").read_text(encoding="utf-8"))
        return {name: list(p["values"]) for name, p in theme["patches"].items()}

    def area_opciones_tema(self):
        a = "opciones-tema"
        patches = self.theme_patches()
        self.saved_patches = {n: steam.get_patch(n) for n in patches}
        for name, values in patches.items():
            for v in values:
                steam._set_patch(name, v)
                time.sleep(0.8)
                tag = f"{name} = {v}"
                self.go("/library/home", 1.5)
                self.shot(a, f"{tag} · inicio")
                steam.open_main_menu()
                time.sleep(1.0)
                self.shot(a, f"{tag} · menú")
                self.go("/settings/display", 1.4)
                self.shot(a, f"{tag} · configuración")
            steam._set_patch(name, self.saved_patches[name])
        self.restore_patches()

    def restore_patches(self):
        for name, v in self.saved_patches.items():
            if steam.get_patch(name) != v:
                steam._set_patch(name, v)

    # ------------------------------------------------------------------ run
    AREAS = {
        "menu-principal": "area_menu_principal",
        "configuracion": "area_configuracion",
        "acceso-rapido": "area_acceso_rapido",
        "biblioteca": "area_biblioteca",
        "juego": "area_juego",
        "busqueda": "area_busqueda_y_teclado",
        "multimedia": "area_multimedia_descargas",
        "amigos": "area_amigos",
        "apagado": "area_apagado",
        "notificaciones": "area_notificaciones",
        "tienda": "area_tienda",
        "juego-en-curso": "area_juego_en_curso",
        "opciones-tema": "area_opciones_tema",
    }

    def run(self, only=None):
        areas = only or list(self.AREAS)
        try:
            if self.privacy:
                self.inject_privacy()
            for name in areas:
                print(f"== {name}", flush=True)
                try:
                    getattr(self, self.AREAS[name])()
                except Exception as exc:  # one broken area must not stop the rest
                    self.skip(name, "(área)", f"error del recorrido: {exc!r}"[:300])
                    self.cleanup_ui()
        finally:
            self.cleanup()

    def cleanup_ui(self):
        for step in (lambda: self._kbd(False), steam.close_side_menus,
                     lambda: self.close_menu(self.bp, "limpieza", "menú")):
            try:
                step()
            except Exception:
                pass

    def cleanup(self):
        for step in (self.stop_game, self.cleanup_ui, self.restore_patches,
                     lambda: steam.navigate("/library/home")):
            try:
                step()
            except Exception as exc:
                self.skip("limpieza", "paso de limpieza", f"falló: {exc!r}"[:200])
        time.sleep(1.0)
        if self.privacy:
            self.remove_privacy()
        for j in self.jobs:
            j.wait()
        self.write_report()

    def write_report(self):
        self.out.mkdir(parents=True, exist_ok=True)
        data = {"visited": self.visited, "skipped": self.skipped}
        (self.out / "coverage.json").write_text(json.dumps(data, ensure_ascii=False, indent=1),
                                                encoding="utf-8")
        areas = list(dict.fromkeys([v["area"] for v in self.visited] + [s["area"] for s in self.skipped]))
        md = [f"# Cobertura del recorrido — {self.out.name}", "",
              f"Modo privacidad: {'sí' if self.privacy else 'no'}. "
              f"Visitados: {len(self.visited)}. Saltados: {len(self.skipped)}. "
              f"Alertas: {len(self.alerts)}.", "",
              "| Área | Visitados | Saltados |", "|---|---|---|"]
        for ar in areas:
            md.append(f"| {ar} | {sum(v['area'] == ar for v in self.visited)} | "
                      f"{sum(s['area'] == ar for s in self.skipped)} |")
        md += ["", "## Alertas", ""]
        md += [f"- **{x['area']}** · {x['item']}: {x['reason']}" for x in self.alerts] or ["Ninguna."]
        for ar in areas:
            md += ["", f"## {ar}", ""]
            md += [f"- {v['item']} → [`{v['shot']}`]({v['shot']})" for v in self.visited if v["area"] == ar]
            sk = [s for s in self.skipped if s["area"] == ar]
            if sk:
                md += ["", "Sin abrir:", ""]
                md += [f"- {s['item']}: {s['reason']}" for s in sk]
        (self.out / "coverage.md").write_text("\n".join(md) + "\n", encoding="utf-8")


class PageAlert(Exception):
    """A control changed value: stop crawling that page."""


def parse_args(argv=None, env=None):
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=f".shots/{datetime.date.today().isoformat()}")
    ap.add_argument("--privacy", action="store_true", help="tapa los avatares con un cuadrado de tinta")
    ap.add_argument("--only", help="áreas separadas por coma: " + ", ".join(Crawler.AREAS))
    ap.add_argument("--game", type=int, metavar="APPID",
                    default=int(env["NIER_CRAWL_GAME"]) if env.get("NIER_CRAWL_GAME") else None,
                    help="habilita el área juego-en-curso: lanza ese juego y al final lo cierra "
                         "sin guardar (también NIER_CRAWL_GAME=APPID). Sin esto el área se salta")
    args = ap.parse_args(argv)
    args.only = [x.strip() for x in args.only.split(",")] if args.only else None
    if args.only:
        bad = [x for x in args.only if x not in Crawler.AREAS]
        if bad:
            ap.error(f"áreas desconocidas: {bad}")
    return args


def main(argv=None):
    args = parse_args(argv)
    only = args.only
    c = Crawler(args.out, privacy=args.privacy, game=args.game)
    c.run(only)
    print(f"visitados {len(c.visited)}, saltados {len(c.skipped)}, alertas {len(c.alerts)}")
    return 1 if c.alerts else 0


if __name__ == "__main__":
    sys.exit(main())
