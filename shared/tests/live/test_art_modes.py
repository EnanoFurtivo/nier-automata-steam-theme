"""Option "Carátulas": every game image (capsules, heroes, logos, game icons, news art) and every
profile avatar follows the mode everywhere: "Paleta NieR" maps it into the menu palette with an
SVG gradient map, "Sepia" prints it in sepia, "Color original" leaves Steam's own look. The
focused item keeps the same print as the rest (it is marked by its frame, not by colour).

Each family below is a (screen, page, selector) where Steam draws game art or avatars; the
required ones must be on screen in any library, the others depend on the account (friends in
game, avatar frames, news) and are checked when present."""
import json
import os
import time
import unittest

from shared.dev.tools import names, steam
from shared.tests.live.base import LiveTestCase
from shared.tests.live.test_screens import first_installed_appid

ART = "Carátulas"
PALETTE, SEPIA, ORIGINAL = "Paleta NieR", "Sepia", "Color original"
SVG_MAP = 'url("data:image/svg+xml'

# (family, screen, page title, selector, required)
FAMILIES = [
    ("inicio: carátulas recientes", "home", steam.BP, ".appportrait_LibraryItemBox .libraryassetimage_Image", True),
    ("inicio: amigos en recientes", "home", steam.BP, ".appportrait_FriendsBar img", False),
    ("inicio: novedades", "home", steam.BP, ".gamepadhomewhatsnew_LibraryHomeWhatsNew img", True),
    ("inicio: cápsulas de recomendados", "home", steam.BP, ".gamecapsule_GameCapsule .libraryassetimage_Image", True),
    ("inicio: amigos en cápsulas", "home", steam.BP, ".gamecapsule_Avatar img", False),
    ("cabecera: avatar propio", "home", steam.BP, ".header_Avatar img", True),
    ("biblioteca: grilla", "library", steam.BP, ".appportrait_LibraryItemBox .libraryassetimage_Image", True),
    ("colecciones", "collections", steam.BP,
     ".allcollections_CollectionBG img, .allcollections_CapsuleImage img", True),
    ("búsqueda: resultados", "search", steam.BP, ".gamepadsearch_LibraryImageWithName img", True),
    ("juego: logo", "app", steam.BP, ".sharedappdetailsheader_TitleLogo", True),
    ("juego: ícono de la barra", "app", steam.BP, ".appdetailsplaysection_PlayBarGameIcon img", True),
    ("juego: logros", "app", steam.BP, ".achievementiconbase_Icon", False),
    ("juego: avatares de actividad", "app", steam.BP, ".appactivityday_EventActorAvatar img", False),
    ("juego: imágenes de actividad", "app", steam.BP, ".appactivityday_MediumImageContainer img", False),
    ("amigos: avatares", "chat", steam.BP, "img.steamavatar_avatar", True),
    ("amigos: juego en curso", "chat", steam.BP, "img.gameIcon, img.groupIcon", False),
    ("amigos: marcos de avatar", "chat", steam.BP, ".steamavatar_avatarFrameImg", False),
    ("amigos: avatares de grupos", "chat", steam.BP, "img[class~='ChatRoomGroupAvatar_Avatar']", False),
    ("menú rápido: avatares", "qam", steam.QAM, "img.steamavatar_avatar", True),
    ("menú rápido: juego en curso", "qam", steam.QAM, "img.gameIcon, img.groupIcon", False),
]
HERO = ("juego: cabecera", "app", steam.BP, ".sharedappdetailsheader_ImgSrc", True)

# screens where the first focused element holds game art
FOCUS_SCREENS = ("home", "library", "collections")

COLLECT_JS = """(() => [...document.querySelectorAll(%s)].filter(e => e.complete !== false && e.currentSrc)
  .map(e => ({filter: getComputedStyle(e).filter, focused: !!e.closest('.gpfocus'),
              src: e.currentSrc.replace(/[?#].*/, '').slice(-60)})))()"""


# a focused item holding game art that has loaded (right after a Steam restart the covers are
# still loading, and COLLECT_JS leaves out images without a currentSrc)
FOCUSED_IMG_JS = "!!document.querySelector('.gpfocus img')"
FOCUSED_ART_JS = ("[...document.querySelectorAll('.gpfocus img')]"
                  ".some(i => i.complete && !!i.currentSrc)")
ACHIEVEMENTS_JS = "!!document.querySelector(%s)" % json.dumps(names.selector(".achievementiconbase_Icon"))
# installed games with Steam achievements (store category 22); their page may show achievement icons
ACHIEVEMENT_APPS_JS = ("collectionStore.localGamesCollection.allApps"
                       ".filter(a => a.store_category && a.store_category.includes(22)).map(a => a.appid)")


def open_game_page():
    """Page of an installed game, preferring one that shows achievement icons."""
    shared = steam.page(steam.SHARED)
    for appid in shared.eval(ACHIEVEMENT_APPS_JS) or [first_installed_appid()]:
        steam.navigate(f"/library/app/{appid}")
        time.sleep(3)
        if steam.page(steam.BP).eval(ACHIEVEMENTS_JS):
            return


def open_screen(screen):
    steam.close_side_menus()
    shared = steam.page(steam.SHARED)
    if screen == "home":
        steam.navigate("/library/home")
    elif screen == "library":
        shared.eval('DFL.Navigation.NavigateToLibraryTab("AllGames")')
    elif screen == "collections":
        steam.navigate("/library/collections")
    elif screen == "search":
        steam.navigate("/search")
    elif screen == "app":
        open_game_page()
    elif screen == "chat":
        steam.navigate("/chat")
    elif screen == "qam":
        steam.navigate("/library/home")
        shared.eval("DFL.Navigation.OpenQuickAccessMenu(3)")  # friends tab
    time.sleep(3)
    if screen in FOCUS_SCREENS:
        bp = steam.page(steam.BP)
        if not bp.eval(FOCUSED_IMG_JS):
            bp.key("up")  # home re-entered after Esc has no focus; Up lands on the first capsule
            time.sleep(1)
            if not bp.eval(FOCUSED_IMG_JS):
                bp.key("down")  # right after a Steam restart Up lands on the header's search box
        try:
            steam.wait_for(bp, FOCUSED_ART_JS, timeout=15)
        except TimeoutError:
            pass  # test_focused_card_keeps_filter reports it


def snapshot(mode, families):
    """{family: [{filter, focused, src}]} for every family, with the option set to `mode`."""
    out = {}
    with steam.patch(ART, mode):
        for screen in dict.fromkeys(f[1] for f in families):
            open_screen(screen)
            for fam, scr, title, sel, _ in families:
                if scr == screen:
                    js = COLLECT_JS % json.dumps(names.selector(sel))
                    out[fam] = steam.page(title).eval(js)
    return out


class ArtModesTest(LiveTestCase):
    _snaps = {}

    def snap(self, mode):
        if mode not in self._snaps:
            type(self)._snaps[mode] = snapshot(mode, FAMILIES + [HERO])
        return self._snaps[mode]

    def check(self, mode, ok, what):
        snap = self.snap(mode)
        for fam, _, _, _, required in FAMILIES:
            items = snap[fam]
            if required:
                self.assertTrue(snap[fam], f"{fam}: ninguna imagen en pantalla")
            for i in items:
                self.assertTrue(ok(i["filter"]), f"{mode} / {fam}: {i['src']} tiene filter {i['filter']!r}, "
                                                 f"se esperaba {what}")

    def test_palette_filter_applied(self):
        self.check(PALETTE, lambda f: f.startswith(SVG_MAP), "el mapa de gradiente SVG")

    def test_sepia_filter_applied(self):
        self.check(SEPIA, lambda f: "sepia(" in f and "url(" not in f, "sepia")

    def test_original_has_no_filter(self):
        self.check(ORIGINAL, lambda f: "url(" not in f and "sepia(" not in f, "ningún filtro del tema")

    def test_focused_card_keeps_filter(self):
        for mode, ok in ((PALETTE, lambda f: f.startswith(SVG_MAP)), (SEPIA, lambda f: "sepia(" in f)):
            snap = self.snap(mode)
            for screen in FOCUS_SCREENS:
                focused = [(fam, i) for fam, scr, *_ in FAMILIES if scr == screen
                           for i in snap[fam] if i["focused"]]
                self.assertTrue(focused, f"{mode} / {screen}: ninguna carátula enfocada")
                for fam, i in focused:
                    self.assertTrue(ok(i["filter"]), f"{mode} / {fam}: carátula enfocada {i['src']} "
                                                     f"con filter {i['filter']!r}")

    def test_hero_follows_mode(self):
        fam = HERO[0]
        for mode, ok in ((PALETTE, lambda f: f.startswith(SVG_MAP)),
                         (SEPIA, lambda f: "sepia(" in f),
                         (ORIGINAL, lambda f: "url(" not in f and "sepia(" not in f)):  # Steam's own saturate(1)
            heroes = self.snap(mode)[fam]
            self.assertTrue(heroes, "la página del juego no muestra cabecera")
            for h in heroes:
                self.assertTrue(ok(h["filter"]), f"{mode}: cabecera con filter {h['filter']!r}")


@unittest.skipUnless(os.environ.get("NIER_LIVE_GAME"),
                     "overlay dentro del juego: definir NIER_LIVE_GAME=<appid> (lanza ese juego y lo cierra)")
class OverlayArtTest(LiveTestCase):
    """With a game running, the Steam overlay (Big Picture drawn over the game) and its quick
    access menu print the art in the same mode. Navigating while the game runs opens the overlay,
    as the Steam button does."""

    OVERLAY = [f for f in FAMILIES if f[1] in ("home", "qam")]

    def test_overlay_follows_mode(self):
        appid = int(os.environ["NIER_LIVE_GAME"])
        shared = steam.page(steam.SHARED)
        running = f"SteamUIStore.RunningApps.some(a => a.appid == {appid})"
        try:
            shared.eval(f"SteamClient.Apps.RunGame('{appid}', '', -1, 100)")
            steam.wait_for(shared, running, timeout=120)
            time.sleep(40)  # let the game reach its own menu and take the screen
            for mode, ok in ((PALETTE, lambda f: f.startswith(SVG_MAP)),
                             (SEPIA, lambda f: "sepia(" in f and "url(" not in f),
                             (ORIGINAL, lambda f: "url(" not in f and "sepia(" not in f)):
                snap = snapshot(mode, self.OVERLAY)
                self.assertTrue(shared.eval(running), "el juego se cerró durante la prueba")
                for fam, _, _, _, required in self.OVERLAY:
                    if required:
                        self.assertTrue(snap[fam], f"overlay {mode} / {fam}: ninguna imagen")
                    for i in snap[fam]:
                        self.assertTrue(ok(i["filter"]), f"overlay {mode} / {fam}: {i['src']} {i['filter']!r}")
        finally:
            shared.eval(f"SteamClient.Apps.TerminateApp('{appid}', false)")
            steam.wait_for(shared, f"!({running})", timeout=60)
