"""The shared screenshot library: one folder of captures for every dev and tester session,
never on GitHub (shared/docs/DEVELOPMENT.md, "Screenshots").

    python3 -m shared.dev.tools.shots capture --screen SCREEN (--title REGEX | --url TEXT) [...]
    python3 -m shared.dev.tools.shots import FILE|living:/path|deck:/path... --screen SCREEN [...]
    python3 -m shared.dev.tools.shots find [--theme T] [--screen S] [--machine M] [--lane L] [--since DATE] [--until DATE] [--tag TAG]
    python3 -m shared.dev.tools.shots latest [same filters]
    python3 -m shared.dev.tools.shots compare SCREEN [--across theme|lane|machine] [--grid] [filters]
    python3 -m shared.dev.tools.shots gallery
    python3 -m shared.dev.tools.shots mask FILE --rect X,Y,W,H [--rect ...]
    python3 -m shared.dev.tools.shots migrate DIR [--theme T]
    python3 -m shared.dev.tools.shots screens | root

Where: <main checkout>/shared/shots/, the main checkout being the parent of
`git rev-parse --git-common-dir`, so every worktree of the repo writes into the same folder;
NIER_SHOTS=<dir> overrides it. On first use the folder gets mode 700 and a .gitignore with `*`
(git ignores everything in it, the .gitignore too). privacy_check fails on any file under
shared/shots/ that git tracks or would add.

Layout: <theme>/<screen>/<YYYYmmdd-HHMMSS>_<machine>_<lane>_<rand>.png, with a .json sidecar
and a .thumb.jpg next to it. themes: bigpicture, desktop, ref (NieR:Automata references),
other. Screens come from shots_screens.json (`unsorted` only for imports). Machines are generic
labels (pc, living, deck), never host or user names. Lanes: stable, beta, store.

Several sessions write at once: names are unique (time plus random), every file is written to a
temporary name and then linked or renamed into place, and the sidecar comes last (an image
without its sidecar is not in the library yet). There is no shared index: find, latest,
compare and gallery read the sidecars every time.

capture goes through cdp.py (NIER_CDP=host:port, default this PC's Steam): it clips the
visible viewport at the scroll position at CDP scale 1 (never below 1: Steam re-renders the
window small) and shrinks only the thumbnail. Steam build and UI language come from Steam's
SharedJSContext when there is one, theme options from CSS Loader's get_themes (read only), both
best effort."""
import argparse
import dataclasses
import datetime
import hashlib
import html
import io
import json
import math
import os
import re
import secrets
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SCREENS_FILE = Path(__file__).with_name("shots_screens.json")
SCHEMA = 1

THEMES = ("bigpicture", "desktop", "ref", "other")
LANES = ("stable", "beta", "store")
MACHINES = ("pc", "living", "deck")
CHANNELS = ("stable", "beta")
UNSORTED = "unsorted"
COMPARE_DIR = "_compare"
THUMB = (480, 480)
KEEP_FORMATS = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}  # stored as they are
REMOTE_RX = re.compile(r"^(living|deck):(.+)$")
NAME_RX = re.compile(r"^(\d{8}-\d{6})_(pc|living|deck)_(stable|beta|store)_([0-9a-f]{6})"
                     r"\.(png|jpg|webp)$")
SCREEN_RX = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
# CSS Loader names of the themes whose options a capture records
THEME_JSON = {"bigpicture": REPO / "bigpicture" / "theme.json",
              "desktop": REPO / "desktop" / "theme.json"}

# Steam facts for the sidecar, read in SharedJSContext. Only these scalars are kept: the
# system info object also holds things like the machine's name, which never go in a sidecar.
STEAM_INFO_JS = """(async () => {
  const out = {build: null, build_date: null, language: null, bundler: null};
  try {
    const i = await SteamClient.System.GetSystemInfo();
    out.build = i.nSteamVersion ?? null; out.build_date = i.sSteamBuildDate ?? null;
  } catch (e) {}
  try { out.language = document.documentElement.lang || navigator.language || null; } catch (e) {}
  try { out.bundler = typeof window.webpackChunksteamui !== 'undefined' ? 'webpack' : 'vite'; } catch (e) {}
  return out;
})()"""
PAGE_LANGUAGE_JS = "document.documentElement.lang || navigator.language || null"
CSS_LOADER_THEMES_JS = ("DeckyBackend.call('loader/call_legacy_plugin_method', 'CSS Loader', "
                        "'get_themes', {})")


class ShotsError(Exception):
    pass


# ------------------------------------------------------------------ library folder
def library_root(environ=None, repo=REPO):
    """<main checkout>/shared/shots, or NIER_SHOTS."""
    environ = os.environ if environ is None else environ
    if environ.get("NIER_SHOTS"):
        return Path(environ["NIER_SHOTS"]).expanduser().resolve()
    r = subprocess.run(["git", "-C", str(repo), "rev-parse", "--path-format=absolute",
                        "--git-common-dir"], capture_output=True, text=True)
    if r.returncode or not r.stdout.strip():
        raise ShotsError(f"{repo} is not a git checkout: set NIER_SHOTS=<folder>")
    return Path(r.stdout.strip()).parent / "shared" / "shots"


def ensure_root(root):
    """Create the library folder (mode 700) with its .gitignore (`*`) if missing."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    ignore = root / ".gitignore"
    if not ignore.exists():
        atomic_write(ignore, b"*\n")
    return root


def atomic_write(path, data):
    """Write to a temporary file in the same folder, then rename it over `path`."""
    path = Path(path)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    try:
        with open(tmp, "xb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def publish_new(path, data):
    """Write `data` as `path`, which must not exist yet: a temporary file hard-linked into
    place (fails with FileExistsError instead of overwriting another session's file)."""
    path = Path(path)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    with open(tmp, "xb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    try:
        try:
            os.link(tmp, path)
        except FileExistsError:
            raise
        except OSError:  # no hard links on this file system: exclusive create instead
            with open(path, "xb") as fh:
                fh.write(data)
    finally:
        tmp.unlink()


# ------------------------------------------------------------------ names and screens
def load_screens(path=SCREENS_FILE):
    """{name: {"themes": [...], "title": ...}} in file order."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {s["name"]: s for s in data["screens"]}


def check_screen(screen, theme, screens=None, allow_unsorted=False):
    screens = load_screens() if screens is None else screens
    if screen == UNSORTED and allow_unsorted:
        return
    if screen not in screens:
        import difflib
        near = difflib.get_close_matches(screen, list(screens), n=4, cutoff=0.5)
        hint = f" (did you mean {', '.join(near)}?)" if near else ""
        raise ShotsError(f"unknown screen {screen!r}{hint}: names come from "
                         f"{SCREENS_FILE.name} (`shots screens` lists them)")
    if theme != "other" and theme not in screens[screen]["themes"]:
        raise ShotsError(f"screen {screen!r} is listed for {', '.join(screens[screen]['themes'])},"
                         f" not {theme}: add the theme to {SCREENS_FILE.name} (shared branch)")


def entry_name(when, machine, lane, ext="png", rand=None):
    """<YYYYmmdd-HHMMSS>_<machine>_<lane>_<rand>.<ext>"""
    if machine not in MACHINES:
        raise ShotsError(f"machine {machine!r}: use one of {', '.join(MACHINES)}")
    if lane not in LANES:
        raise ShotsError(f"lane {lane!r}: use one of {', '.join(LANES)}")
    return f"{when:%Y%m%d-%H%M%S}_{machine}_{lane}_{rand or secrets.token_hex(3)}.{ext}"


def thumb_path(image):
    image = Path(image)
    return image.with_name(image.name.rsplit(".", 1)[0] + ".thumb.jpg")


def sidecar_path(image):
    image = Path(image)
    return image.with_name(image.name.rsplit(".", 1)[0] + ".json")


def now():
    return datetime.datetime.now().astimezone()


def iso(dt):
    return dt.isoformat(timespec="seconds")


def validate(meta, screens=None):
    """Problems with a sidecar (empty list when it is fine)."""
    out = []
    required = {"schema": int, "file": str, "theme": str, "screen": str, "lane": str,
                "machine": str, "captured_at": str, "added_at": str, "steam": dict, "repo": dict,
                "viewport": (dict, type(None)), "image": dict, "personal": bool, "masked": list,
                "tags": list, "notes": str, "source": str, "sha256": str}
    for key, kind in required.items():
        if key not in meta:
            out.append(f"missing {key}")
        elif not isinstance(meta[key], kind):
            out.append(f"{key} has the wrong type")
    if out:
        return out
    if meta["theme"] not in THEMES:
        out.append(f"theme {meta['theme']!r}")
    if meta["lane"] not in LANES:
        out.append(f"lane {meta['lane']!r}")
    if meta["machine"] not in MACHINES:
        out.append(f"machine {meta['machine']!r}")
    if meta["source"] not in ("capture", "import"):
        out.append(f"source {meta['source']!r}")
    if not NAME_RX.match(meta["file"]):
        out.append(f"file name {meta['file']!r}")
    if meta["steam"].get("channel") not in (None,) + CHANNELS:
        out.append(f"channel {meta['steam'].get('channel')!r}")
    for key in ("theme_options", "original_path", "masked_from"):
        if key not in meta:
            out.append(f"missing {key}")
    for r in meta["masked"]:
        if not (isinstance(r, list) and len(r) == 4 and all(isinstance(v, int) for v in r)):
            out.append(f"masked region {r!r}")
    try:
        datetime.datetime.fromisoformat(meta["captured_at"])
    except ValueError:
        out.append("captured_at is not ISO 8601")
    if screens is not None and meta["screen"] != UNSORTED and meta["screen"] not in screens:
        out.append(f"screen {meta['screen']!r} is not in {SCREENS_FILE.name}")
    return out


# ------------------------------------------------------------------ git and defaults
def _git(*args, repo=REPO):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


def repo_info(repo=REPO):
    return {"branch": _git("rev-parse", "--abbrev-ref", "HEAD", repo=repo),
            "commit": _git("rev-parse", "HEAD", repo=repo)}


def default_lane(branch):
    branch = branch or ""
    if branch.startswith("beta-"):
        return "beta"
    if branch.startswith("storepages-"):
        return "store"
    return "stable"


def default_theme(branch):
    """bigpicture or desktop when the branch name names exactly one of them (the deck lane's
    branches are Big Picture's)."""
    branch = branch or ""
    if branch == "deck" or branch.startswith("deck-"):
        return "bigpicture"
    found = [t for t in ("bigpicture", "desktop") if t in branch]
    return found[0] if len(found) == 1 else None


def default_machine(environ=None):
    """NIER_MACHINE, else pc when NIER_CDP is this PC's Steam (the default endpoint)."""
    environ = os.environ if environ is None else environ
    if environ.get("NIER_MACHINE"):
        return environ["NIER_MACHINE"]
    from . import cdp
    if cdp.endpoint(environ) == ("127.0.0.1", 8080):
        return "pc"
    return None


# ------------------------------------------------------------------ images
def image_info(data):
    """(PIL format, width, height) of image bytes, or ShotsError."""
    from PIL import Image, UnidentifiedImageError
    try:
        with Image.open(io.BytesIO(data)) as im:
            return im.format, im.width, im.height
    except (UnidentifiedImageError, OSError) as exc:
        raise ShotsError(f"not an image: {exc}") from None


def normalize(data):
    """(bytes, ext): PNG, JPEG and WebP stay as they are, anything else becomes PNG."""
    fmt, _, _ = image_info(data)
    if fmt in KEEP_FORMATS:
        return data, KEEP_FORMATS[fmt]
    from PIL import Image
    with Image.open(io.BytesIO(data)) as im:
        buf = io.BytesIO()
        im.save(buf, "PNG")
    return buf.getvalue(), "png"


def make_thumb(data):
    from PIL import Image
    with Image.open(io.BytesIO(data)) as im:
        im = im.convert("RGB")
        im.thumbnail(THUMB)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80)
    return buf.getvalue()


# ------------------------------------------------------------------ writing entries
def add_entry(root, data, meta, when):
    """Store image bytes with their thumbnail and sidecar; returns the image path.

    meta: the sidecar without file, image, sha256 and added_at (filled in here)."""
    root = ensure_root(root)
    data, ext = normalize(data)
    _, width, height = image_info(data)
    folder = root / meta["theme"] / meta["screen"]
    folder.mkdir(parents=True, exist_ok=True)
    for _ in range(50):
        image = folder / entry_name(when, meta["machine"], meta["lane"], ext)
        try:
            publish_new(image, data)
            break
        except FileExistsError:
            continue
    else:
        raise ShotsError(f"could not find a free name in {folder}")
    atomic_write(thumb_path(image), make_thumb(data))
    meta = dict({"schema": SCHEMA, "file": image.name}, **meta, added_at=iso(now()),
                image={"width": width, "height": height, "bytes": len(data)},
                sha256=hashlib.sha256(data).hexdigest())
    atomic_write(sidecar_path(image), (json.dumps(meta, indent=1, ensure_ascii=False) + "\n")
                 .encode("utf-8"))
    return image


def base_meta(theme, screen, lane, machine, when, *, source, personal, tags=(), notes="",
              steam=None, repo=None, viewport=None, theme_options=None, original_path=None,
              masked=(), masked_from=None):
    steam = dict({"channel": None, "build": None, "build_date": None, "language": None,
                  "bundler": None}, **(steam or {}))
    return {
        "theme": theme, "screen": screen, "lane": lane, "machine": machine,
        "captured_at": iso(when), "steam": steam,
        "repo": repo if repo is not None else repo_info(),
        "theme_options": theme_options, "viewport": viewport, "personal": bool(personal),
        "masked": [list(r) for r in masked], "masked_from": masked_from,
        "tags": sorted(set(tags)), "notes": notes or "", "source": source,
        "original_path": original_path,
    }


# ------------------------------------------------------------------ reading the library
@dataclasses.dataclass
class Entry:
    image: Path
    meta: dict

    @property
    def when(self):
        return datetime.datetime.fromisoformat(self.meta["captured_at"])

    def key(self):
        return (self.when.timestamp(), self.image.name)


def entries(root):
    """Every complete entry (image plus sidecar), oldest first."""
    root = Path(root)
    out = []
    if not root.is_dir():
        return out
    for side in root.glob("*/*/*.json"):
        if side.name.startswith(".") or side.parts[-3] == COMPARE_DIR:
            continue
        try:
            meta = json.loads(side.read_text(encoding="utf-8"))
            image = side.with_name(meta["file"])
            datetime.datetime.fromisoformat(meta["captured_at"])
        except (OSError, ValueError, KeyError, TypeError):
            print(f"shots: skipping unreadable sidecar {side}", file=sys.stderr)
            continue
        if image.is_file():
            out.append(Entry(image, meta))
    return sorted(out, key=Entry.key)


def parse_day(text):
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    raise ShotsError(f"date {text!r}: use YYYY-MM-DD")


def select(items, theme=None, screen=None, machine=None, lane=None, since=None, until=None,
           tags=(), personal=None):
    out = []
    for e in items:
        m = e.meta
        if theme and m["theme"] != theme or screen and m["screen"] != screen:
            continue
        if machine and m["machine"] != machine or lane and m["lane"] != lane:
            continue
        day = e.when.date()
        if since and day < since or until and day > until:
            continue
        if any(t not in m.get("tags", []) for t in tags):
            continue
        if personal is not None and m.get("personal") != personal:
            continue
        out.append(e)
    return out


def latest(items):
    """The newest entry per (theme, screen, machine, lane)."""
    best = {}
    for e in items:
        k = (e.meta["theme"], e.meta["screen"], e.meta["machine"], e.meta["lane"])
        if k not in best or e.key() > best[k].key():
            best[k] = e
    return sorted(best.values(), key=lambda e: (e.meta["theme"], e.meta["screen"],
                                                e.meta["machine"], e.meta["lane"]))


def find_sha(items, sha):
    return next((e for e in items if e.meta.get("sha256") == sha), None)


# ------------------------------------------------------------------ capture
def steam_probe(host, port, page):
    """Steam build, language and bundler from SharedJSContext, else the page's language."""
    from . import cdp
    info = {}
    shared = cdp.Page("^SharedJSContext$", host, port)
    try:
        got = shared.eval(STEAM_INFO_JS, await_promise=True) or {}
        info = {k: got.get(k) for k in ("build", "build_date", "language", "bundler")
                if isinstance(got.get(k), (str, int)) and len(str(got.get(k))) <= 64}
    except (cdp.CDPError, OSError):
        info = {}
    finally:
        shared.close()
    if not info.get("language"):
        try:
            lang = page.eval(PAGE_LANGUAGE_JS)
            if isinstance(lang, str) and len(lang) <= 32:
                info["language"] = lang
        except (cdp.CDPError, OSError):
            pass
    return info


def read_theme_options(host, port, theme):
    """{option: value} of the theme from CSS Loader's get_themes (read only), or None."""
    from . import cdp
    if theme not in THEME_JSON:
        return None
    name = json.loads(THEME_JSON[theme].read_text(encoding="utf-8"))["name"]
    shared = cdp.Page("^SharedJSContext$", host, port)
    try:
        reply = shared.eval(CSS_LOADER_THEMES_JS, await_promise=True) or {}
    except (cdp.CDPError, OSError):
        return None
    finally:
        shared.close()
    for t in (reply.get("result") or []) if isinstance(reply, dict) else []:
        if isinstance(t, dict) and t.get("name") == name:
            return {p["name"]: p.get("value") for p in t.get("patches", []) if "name" in p}
    return None


def capture(root, *, theme, screen, lane, machine, page, full_page=False, channel=None,
            steam=None, theme_options=None, personal=True, tags=(), notes="", when=None):
    """Capture `page` (a cdp.Page or anything with capture()) into the library."""
    when = when or now()
    data, m = page.capture(full_page=full_page)
    steam = dict(steam or {})
    if channel:
        steam["channel"] = channel
    elif lane == "beta":
        steam["channel"] = "beta"
    elif steam.get("bundler") in ("webpack", "vite") and steam.get("build"):
        steam["channel"] = "stable" if steam["bundler"] == "webpack" else "beta"
    viewport = {"width": m.get("w"), "height": m.get("h"), "dpr": m.get("dpr"),
                "full_page": bool(full_page)}
    meta = base_meta(theme, screen, lane, machine, when, source="capture",
                     personal=personal, tags=tags, notes=notes, steam=steam,
                     viewport=viewport, theme_options=theme_options)
    return add_entry(root, data, meta, when)


# ------------------------------------------------------------------ import and migrate
def scp_fetch(spec, dest, run=subprocess.run):
    """Copy living:/path or deck:/path (globs allowed) into `dest` with scp (keeps mtimes)."""
    host, path = REMOTE_RX.match(spec).groups()
    r = run(["scp", "-q", "-p", "-o", "BatchMode=yes", f"{host}:{path}", str(dest) + "/"],
            capture_output=True, text=True)
    if r.returncode:
        raise ShotsError(f"scp {host}:{path} failed: {(r.stderr or '').strip()[:200]}")
    return host


def import_file(root, path, *, theme, screen, lane, machine, personal, tags=(), notes="",
                original=None, steam=None, known=None, force=False, when=None):
    """Import one image file; returns (image path, False) or (existing path, True) when the
    same bytes are already in the library."""
    path = Path(path)
    data = path.read_bytes()
    data_n, _ = normalize(data)
    sha = hashlib.sha256(data_n).hexdigest()
    if not force:
        dup = find_sha(entries(root) if known is None else known, sha)
        if dup:
            return dup.image, True
    when = when or datetime.datetime.fromtimestamp(path.stat().st_mtime).astimezone()
    meta = base_meta(theme, screen, lane, machine, when, source="import", personal=personal,
                     tags=tags, notes=notes, steam=steam,
                     original_path=original or str(path.resolve()))
    image = add_entry(root, data_n, meta, when)
    if known is not None:
        known.append(Entry(image, json.loads(sidecar_path(image).read_text(encoding="utf-8"))))
    return image, False


def import_sources(root, sources, *, theme, screen, lane, machine=None, personal=True,
                   tags=(), notes="", steam=None, force=False, run=subprocess.run, log=print):
    known = entries(root)
    done = []
    for spec in sources:
        if REMOTE_RX.match(spec):
            with tempfile.TemporaryDirectory(prefix="nier-shots-") as tmp:
                host = scp_fetch(spec, tmp, run=run)
                folder = os.path.dirname(REMOTE_RX.match(spec).group(2))
                for f in sorted(Path(tmp).iterdir()):
                    done.append(import_file(
                        root, f, theme=theme, screen=screen, lane=lane, machine=machine or host,
                        personal=personal, tags=tags, notes=notes, steam=steam, known=known,
                        force=force, original=f"{host}:{os.path.join(folder, f.name)}"))
        else:
            p = Path(spec)
            if not p.is_file():
                raise ShotsError(f"{spec}: not a file (a folder of old shots: use migrate)")
            done.append(import_file(root, p, theme=theme, screen=screen, lane=lane,
                                    machine=machine or "pc", personal=personal, tags=tags,
                                    notes=notes, steam=steam, known=known, force=force))
    for image, dup in done:
        log(("already there: " if dup else "") + str(image))
    return done


# Screens of old shots, from their path relative to the migrated folder (lower case): the
# crawler's areas (<date>/<area>/NNN-...), the live suites' <class>--<check>.png, then the
# names the desktop session used. First match wins; anything else is `unsorted`.
MIGRATE_RULES = tuple((re.compile(rx), screen) for rx, screen in (
    (r"(^|/)ref/nier-(start|menu|map|skills|items|settings|hud)\b", r"nier-\2"),
    (r"(^|/)menu-principal/", "main-menu"), (r"(^|/)configuracion/", "settings"),
    (r"(^|/)acceso-rapido/", "quick-access"), (r"(^|/)biblioteca/", "library"),
    (r"(^|/)juego-en-curso/", "in-game-overlay"), (r"(^|/)juego/", "game-page"),
    (r"(^|/)busqueda/", "search"), (r"(^|/)teclado/", "keyboard"),
    (r"(^|/)multimedia/", "media"), (r"(^|/)descargas/", "downloads"),
    (r"(^|/)amigos/", "friends-list"), (r"(^|/)apagado/", "power-menu"),
    (r"(^|/)notificaciones/", "notifications"), (r"(^|/)opciones-tema/", "theme-options"),
    (r"(^|/)(libraryhometest|hometest)--", "library-home"), (r"(^|/)librarytest--", "library"),
    (r"(^|/)gamepagetest--", "game-page"), (r"(^|/)gamelisttest--", "game-list"),
    (r"(^|/)shelltest--", "shell"), (r"(^|/)propertiestest--", "properties"),
    (r"(^|/)settingstest--", "settings"), (r"(^|/)searchkeyboardtest--", "search"),
    (r"(^|/)downloadsmediatest--", "downloads"), (r"(^|/)controllertest--", "controller-config"),
    (r"(^|/)friendslisttest--", "friends-list"), (r"(^|/)groupchatlisttest--", "group-chat"),
    (r"(^|/)chatwindowtest--", "chat"), (r"(^|/)(quickaccesstest|quickaccesstitletest)--", "quick-access"),
    (r"(^|/)(mainmenutest|menustest)--", "main-menu"), (r"(^|/)(toaststest|toastswindowtest)--", "toast"),
    (r"(^|/)ingametest--", "in-game-overlay"), (r"(^|/)storehometest--", "store-home"),
    (r"(^|/)storeapppagetest--", "store-app"), (r"(^|/)storesearchtest--", "store-search"),
    (r"(^|/)gamecontextmenutest--", "context-menu-game"),
    # desktop session names
    (r"(^|/)st-home", "store-home"), (r"(^|/)st-(app|dlc)", "store-app"),
    (r"(^|/)st-cart", "store-cart"), (r"(^|/)st-search", "store-search"),
    (r"(^|/)st-specials", "store-specials"), (r"(^|/)st-wishlist", "store-wishlist"),
    (r"(^|/)store-app", "store-app"),
    (r"(^|/)m_view", "menu-view"), (r"(^|/)es-m-view", "menu-view"),
    (r"(^|/)m_friends", "menu-friends"), (r"(^|/)m_help", "menu-help"),
    (r"(^|/)m_account", "menu-account"), (r"(^|/)m_notif", "menu-notifications"),
    (r"(^|/)m_store", "supernav-store"), (r"(^|/)m_gamectx", "context-menu-game"),
    (r"(^|/)(en|es)\d?-ctx-", "context-menu-game"),
    (r"(^|/)dlg-\d+-accessibility", "settings-accessibility"),
    (r"(^|/)dlg-\d+-account", "settings-account"),
    (r"(^|/)dlg-\d+-friendschat", "settings-friends"),
    (r"(^|/)dlg-\d+-storage", "settings-storage"), (r"(^|/)dlg-\d+-kbd", "settings-keyboard"),
    (r"(^|/)dlg-\d+-betas", "properties-betas"), (r"(^|/)dlg-\d+-updates", "properties-updates"),
    (r"(^|/)dlg-\d+-rec\b", "settings-gamerecording"),
    (r"(^|/)dlg-final-recording", "settings-gamerecording"),
    (r"(^|/)dlg-(\d+-props|final-properties)", "properties"),
    (r"(^|/)dlg-final-settings", "settings"),
    (r"(^|/)(en|es)\d?-(pl-)?prop", "properties"), (r"(^|/)(en|es)\d?-(pl-)?set", "settings"),
    (r"(^|/)(en|es)\d?-friends", "friends-list"), (r"(^|/)friends-", "friends-list"),
    (r"(^|/)(en|es)\d?-groupchat", "group-chat"), (r"(^|/)chat-", "chat"),
    (r"(^|/)(en|es)\d?-home", "library-home"), (r"(^|/)(en|es)\d?-collection", "library-collections"),
    (r"(^|/)(en|es)\d?-modal-newcoll", "new-collection"), (r"(^|/)(en|es)\d?-list-status", "game-list"),
    (r"(^|/)(en|es)\d?-(alerts|notif)", "notifications"),
    (r"(^|/)desktop-game-", "game-page"), (r"(^|/)desktop-library", "library"),
))
LANGUAGE_RX = re.compile(r"(^|/)(en|es)\d?-")


def infer_screen(rel):
    low = rel.lower()
    for rx, screen in MIGRATE_RULES:
        m = rx.search(low)
        if m:
            return m.expand(screen) if "\\" in screen else screen
    return UNSORTED


def infer_theme(rel, default):
    """ref/ -> ref; the live suites' <date>/desktop/ -> desktop, other live and crawler
    <date>/ folders -> bigpicture; anything else `default`."""
    low = rel.lower()
    if low.startswith("ref/") or "/ref/" in low:
        return "ref"
    if re.search(r"(^|/)live/\d{4}-\d{2}-\d{2}/desktop/", low):
        return "desktop"
    if re.search(r"(^|/)(live/)?\d{4}-\d{2}-\d{2}/", low):
        return "bigpicture"
    return default


def migrate(root, src, *, theme="other", machine="pc", lane="stable", log=print):
    """Copy every image under `src` into the library (originals untouched); a crawler's .jpg
    preview next to a .png of the same name is skipped, and bytes already in the library are
    not imported twice. Returns {"imported": n, "duplicates": n, "screens": {...}}."""
    src = Path(src)
    if not src.is_dir():
        raise ShotsError(f"{src}: not a folder")
    known = entries(root)
    stats = {"imported": 0, "duplicates": 0, "screens": {}}
    exts = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")
    for path in sorted(p for p in src.rglob("*") if p.is_file()):
        low = path.name.lower()
        if not low.endswith(exts) or low.endswith(".thumb.jpg"):
            continue
        if low.endswith((".jpg", ".jpeg")) and path.with_suffix(".png").exists():
            continue  # crawl.py's preview of the PNG next to it
        rel = path.relative_to(src).as_posix()
        t = infer_theme(rel, theme)
        screen = infer_screen(rel)
        lang = LANGUAGE_RX.search(rel.lower())
        try:
            image, dup = import_file(
                root, path, theme=t, screen=screen, lane=lane, machine=machine,
                personal=(t != "ref"), tags=["migrated"], known=known,
                steam={"language": lang.group(2)} if lang else None)
        except ShotsError as exc:
            log(f"skipped {rel}: {exc}")
            continue
        stats["duplicates" if dup else "imported"] += 1
        if not dup:
            key = f"{t}/{screen}"
            stats["screens"][key] = stats["screens"].get(key, 0) + 1
    return stats


# ------------------------------------------------------------------ mask
def mask(root, image, rects, personal=None, notes=None):
    """A copy of `image` with `rects` ((x, y, w, h), image pixels) painted black, as a new
    entry next to it; the original stays. Returns the new image path."""
    from PIL import Image, ImageDraw
    image = Path(image)
    meta = json.loads(sidecar_path(image).read_text(encoding="utf-8"))
    with Image.open(image) as im:
        im = im.convert("RGB")
        draw = ImageDraw.Draw(im)
        clipped = []
        for x, y, w, h in rects:
            x0, y0 = max(0, x), max(0, y)
            x1, y1 = min(im.width, x + w), min(im.height, y + h)
            if x1 <= x0 or y1 <= y0:
                raise ShotsError(f"region {x},{y},{w},{h} is outside the {im.width}x{im.height} image")
            draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=(0, 0, 0))
            clipped.append((x0, y0, x1 - x0, y1 - y0))
        buf = io.BytesIO()
        im.save(buf, "PNG")
    keep = ("theme", "screen", "lane", "machine", "captured_at", "steam", "repo", "theme_options",
            "viewport", "tags", "source", "original_path")
    new = {k: meta.get(k) for k in keep}
    new.update(personal=meta.get("personal", True) if personal is None else bool(personal),
               masked=[list(r) for r in meta.get("masked", [])] + [list(r) for r in clipped],
               masked_from=meta["file"], notes=meta.get("notes", "") if notes is None else notes)
    when = datetime.datetime.fromisoformat(meta["captured_at"])
    return add_entry(root, buf.getvalue(), new, when)


# ------------------------------------------------------------------ compare
def label(e):
    m = e.meta
    return f"{m['theme']} · {m['lane']} · {m['machine']} · {e.when:%Y-%m-%d %H:%M}"


def _font(size):
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def compose(images, labels, grid=False, height=None, gutter=12, header=34,
            ink=(78, 75, 66), paper=(233, 228, 208)):
    """Images side by side (or in a grid), scaled to one height, each with a label above."""
    from PIL import Image, ImageDraw
    h = height or min(1080, min(im.height for im in images))
    scaled = [im.convert("RGB").resize((max(1, round(im.width * h / im.height)), h))
              for im in images]
    font = _font(18)
    # every cell is at least as wide as its label
    need = [max(im.width, math.ceil(ImageDraw.Draw(im).textlength(t, font=font)) + 8)
            for im, t in zip(scaled, labels)]
    n = len(scaled)
    cols = math.ceil(math.sqrt(n)) if grid else n
    rows = math.ceil(n / cols)
    widths = [max(need)] * cols if grid else need
    W = sum(widths) + gutter * (cols + 1)
    H = rows * (h + header) + gutter * (rows + 1)
    out = Image.new("RGB", (W, H), ink)
    draw = ImageDraw.Draw(out)
    for i, (im, text) in enumerate(zip(scaled, labels)):
        r, c = divmod(i, cols)
        x = gutter + sum(widths[:c]) + gutter * c
        y = gutter + r * (h + header + gutter)
        draw.text((x + 4, y + 7), text, fill=paper, font=font)
        out.paste(im, (x, y + header))
    return out


def compare(root, screen, across="theme", grid=False, **filters):
    """The newest capture of `screen` per value of `across`, composed into
    _compare/<screen>__<across>__<time>_<rand>.png; returns its path."""
    from PIL import Image
    if across not in ("theme", "lane", "machine"):
        raise ShotsError("--across: theme, lane or machine")
    pool = select(entries(root), screen=screen, **filters)
    order = {"theme": THEMES, "lane": LANES, "machine": MACHINES}[across]
    best = {}
    for e in pool:
        k = e.meta[across]
        if k not in best or e.key() > best[k].key():
            best[k] = e
    picked = [best[k] for k in order if k in best]
    if len(picked) < 2:
        raise ShotsError(f"compare needs captures of {screen!r} for two {across}s at least "
                         f"(found {', '.join(best) or 'none'})")
    ims = []
    for e in picked:
        with Image.open(e.image) as im:
            ims.append(im.convert("RGB"))
    out = compose(ims, [label(e) for e in picked], grid=grid)
    folder = ensure_root(root) / COMPARE_DIR
    folder.mkdir(exist_ok=True)
    buf = io.BytesIO()
    out.save(buf, "PNG")
    path = folder / f"{screen}__{across}__{now():%Y%m%d-%H%M%S}_{secrets.token_hex(3)}.png"
    publish_new(path, buf.getvalue())
    return path


# ------------------------------------------------------------------ gallery
GALLERY_CSS = """
body{background:#d2ccb5;color:#4e4b42;font:14px/1.4 sans-serif;margin:24px}
h1{font-weight:400;letter-spacing:.1em} h2{font-weight:400;margin:28px 0 6px;border-bottom:2px solid #4e4b42}
h2 small{font-size:12px;color:#7a7566}
table{border-collapse:collapse;width:100%;table-layout:fixed} th{text-align:left;font-weight:600;padding:4px}
td{vertical-align:top;padding:4px;border-left:1px solid #b9b29a}
figure{display:inline-block;margin:0 6px 10px 0;width:240px} img{max-width:240px;max-height:240px;display:block;border:1px solid #4e4b42}
nav a{margin-right:10px;white-space:nowrap}
figcaption{font-size:11px} .b{display:inline-block;padding:0 5px;margin-right:3px;font-size:10px;color:#ece6d2}
.personal{background:#a33b2b} .masked{background:#4e4b42} .beta{background:#6b5b95} .store{background:#3b6b5b}
details summary{cursor:pointer;font-size:12px}
"""


def gallery(root, screens=None, recent=6):
    """Write <root>/index.html: one section per screen, one column per theme, newest first,
    a badge on personal captures. Links are relative, so it opens with file://."""
    root = ensure_root(root)
    screens = load_screens() if screens is None else screens
    items = entries(root)
    by = {}
    for e in reversed(items):
        by.setdefault(e.meta["screen"], {}).setdefault(e.meta["theme"], []).append(e)
    order = [s for s in screens if s in by] + sorted(s for s in by if s not in screens)

    def fig(e):
        m = e.meta
        rel = e.image.relative_to(root).as_posix()
        thumb = thumb_path(e.image)
        src = thumb.relative_to(root).as_posix() if thumb.exists() else rel
        badges = "".join(f'<span class="b {c}">{t}</span>' for c, t, on in (
            ("personal", "personal", m.get("personal")), ("masked", "masked", m.get("masked_from")),
            ("beta", "beta", m["lane"] == "beta"), ("store", "store", m["lane"] == "store")) if on)
        tags = " ".join(f"#{t}" for t in m.get("tags", []))
        title = html.escape(m.get("notes") or "", quote=True)
        caption = html.escape(f"{e.when:%Y-%m-%d %H:%M} {m['machine']} {tags}".strip())
        return (f'<figure><a href="{urllib.parse.quote(rel)}"><img loading="lazy" '
                f'src="{urllib.parse.quote(src)}" title="{title}" alt=""></a>'
                f'<figcaption>{badges}{caption}</figcaption></figure>')

    parts = ["<!doctype html><html><head><meta charset='utf-8'><title>NieR shots</title>",
             f"<style>{GALLERY_CSS}</style></head><body><h1>NieR shots</h1>",
             f"<p>{len(items)} captures, {len(order)} screens. Generated "
             f"{html.escape(iso(now()))} by shared/dev/tools/shots.py gallery. "
             "<span class='b personal'>personal</span> shows account data: never share it.</p>",
             "<nav>" + "".join(f"<a href='#{html.escape(sc)}'>{html.escape(sc)}</a>" for sc in order)
             + "</nav>"]
    for screen in order:
        title = screens.get(screen, {}).get("title", "")
        parts.append(f"<h2 id='{html.escape(screen)}'>{html.escape(screen)} "
                     f"<small>{html.escape(title)}</small></h2><table><tr>")
        parts += [f"<th>{t}</th>" for t in THEMES]
        parts.append("</tr><tr>")
        for t in THEMES:
            cell = by[screen].get(t, [])
            first, rest = cell[:recent], cell[recent:]
            parts.append("<td>" + "".join(fig(e) for e in first))
            if rest:
                parts.append(f"<details><summary>{len(rest)} older</summary>"
                             + "".join(fig(e) for e in rest) + "</details>")
            parts.append("</td>")
        parts.append("</tr></table>")
    parts.append("</body></html>\n")
    path = root / "index.html"
    atomic_write(path, "".join(parts).encode("utf-8"))
    return path


# ------------------------------------------------------------------ command line
def rect(text):
    try:
        vals = [int(v) for v in text.split(",")]
    except ValueError:
        vals = []
    if len(vals) != 4 or vals[2] <= 0 or vals[3] <= 0:
        raise argparse.ArgumentTypeError(f"{text!r}: expected X,Y,W,H in image pixels")
    return tuple(vals)


def add_filters(p, screen=True):
    p.add_argument("--theme", choices=THEMES)
    if screen:
        p.add_argument("--screen")
    p.add_argument("--machine", choices=MACHINES)
    p.add_argument("--lane", choices=LANES)
    p.add_argument("--since", type=parse_day, help="YYYY-MM-DD (inclusive)")
    p.add_argument("--until", type=parse_day, help="YYYY-MM-DD (inclusive)")
    p.add_argument("--tag", action="append", default=[], help="repeatable: all must match")


def add_entry_args(p):
    p.add_argument("--theme", choices=THEMES, help="default: from the branch name")
    p.add_argument("--screen", required=True, help="a name from shots_screens.json")
    p.add_argument("--lane", choices=LANES, help="default: from the branch (beta-*, storepages-*)")
    p.add_argument("--machine", choices=MACHINES)
    p.add_argument("--channel", choices=CHANNELS, help="Steam client channel")
    p.add_argument("--lang", help="Steam UI language")
    p.add_argument("--tag", action="append", default=[], help="repeatable")
    p.add_argument("--notes", default="")
    p.add_argument("--no-personal", dest="personal", action="store_false",
                   help="no account data visible (default: assume there is)")


def parse_args(argv=None):
    ap = argparse.ArgumentParser(prog="shots", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("capture", help="screenshot of a CDP target into the library")
    add_entry_args(p)
    p.add_argument("--title", help="target title (regex)")
    p.add_argument("--url", help="text the target URL contains")
    p.add_argument("--full-page", action="store_true", help="the whole scrollable document")
    p.add_argument("--build", help="Steam build, if the probe cannot read it")
    p.add_argument("--no-options", dest="options", action="store_false",
                   help="do not read the theme options from CSS Loader")
    p = sub.add_parser("import", help="add image files (local, living:/path, deck:/path)")
    add_entry_args(p)
    p.add_argument("sources", nargs="+")
    p.add_argument("--force", action="store_true", help="import even if the bytes are there")
    for name, text in (("find", "captures matching the filters"),
                       ("latest", "newest capture per theme, screen, machine and lane")):
        p = sub.add_parser(name, help=text)
        add_filters(p)
        p.add_argument("--long", action="store_true", help="details, not just paths")
        p.add_argument("--json", action="store_true", help="the sidecars, with their path")
    p = sub.add_parser("compare", help="one screen across themes, lanes or machines")
    p.add_argument("screen")
    p.add_argument("--across", choices=("theme", "lane", "machine"), default="theme")
    p.add_argument("--grid", action="store_true")
    add_filters(p, screen=False)
    sub.add_parser("gallery", help="write index.html")
    p = sub.add_parser("mask", help="black out regions into a new masked copy")
    p.add_argument("image")
    p.add_argument("--rect", type=rect, action="append", required=True, help="X,Y,W,H")
    p.add_argument("--personal", choices=("keep", "yes", "no"), default="keep")
    p = sub.add_parser("migrate", help="copy a folder of old shots into the library")
    p.add_argument("src")
    p.add_argument("--theme", choices=THEMES, default="other",
                   help="for files whose folder does not say (ref/ and live/ folders do)")
    p.add_argument("--machine", choices=MACHINES, default="pc")
    p.add_argument("--lane", choices=LANES, default="stable")
    sub.add_parser("screens", help="list the screen names")
    sub.add_parser("root", help="print the library folder")
    return ap.parse_args(argv)


def show(items, root, long=False, as_json=False):
    if as_json:
        print(json.dumps([dict(e.meta, path=str(e.image)) for e in items], indent=1,
                         ensure_ascii=False))
        return
    for e in items:
        if long:
            m = e.meta
            print(f"{e.image}  {m['theme']}/{m['screen']} {m['machine']} {m['lane']} "
                  f"{e.when:%Y-%m-%d %H:%M}{' personal' if m.get('personal') else ''}"
                  f"{' ' + ','.join(m['tags']) if m.get('tags') else ''}")
        else:
            print(e.image)


def resolve_entry_defaults(args, info, require_machine=True):
    theme = args.theme or default_theme(info["branch"])
    if not theme:
        raise ShotsError(f"say which theme (--theme {'|'.join(THEMES)}): the branch "
                         f"{info['branch']!r} does not name one")
    lane = args.lane or default_lane(info["branch"])
    machine = args.machine or default_machine()
    if require_machine and not machine:
        raise ShotsError("say which machine (--machine pc|living|deck or NIER_MACHINE): "
                         "NIER_CDP is not this PC's Steam")
    if machine and machine not in MACHINES:
        raise ShotsError(f"NIER_MACHINE={machine!r}: use one of {', '.join(MACHINES)}")
    return theme, lane, machine


def main(argv=None):
    args = parse_args(argv)
    try:
        root = library_root()
        if args.cmd == "root":
            print(root)
        elif args.cmd == "screens":
            for name, s in load_screens().items():
                print(f"{name:28} {','.join(s['themes']):20} {s['title']}")
        elif args.cmd == "capture":
            from . import cdp
            if not (args.title or args.url):
                raise ShotsError("pick the target with --title REGEX and/or --url TEXT")
            info = repo_info()
            theme, lane, machine = resolve_entry_defaults(args, info)
            check_screen(args.screen, theme)
            host, port = cdp.endpoint()
            page = cdp.Page(args.title, host, port, url=args.url)
            try:
                steam = steam_probe(host, port, page)
                if args.lang:
                    steam["language"] = args.lang
                if args.build:
                    steam["build"] = args.build
                options = read_theme_options(host, port, theme) if args.options else None
                image = capture(root, theme=theme, screen=args.screen, lane=lane, machine=machine,
                                page=page, full_page=args.full_page, channel=args.channel,
                                steam=steam, theme_options=options, personal=args.personal,
                                tags=args.tag, notes=args.notes)
            finally:
                page.close()
            print(image)
        elif args.cmd == "import":
            info = repo_info()
            theme, lane, machine = resolve_entry_defaults(args, info, require_machine=False)
            check_screen(args.screen, theme, allow_unsorted=True)
            steam = {k: v for k, v in (("channel", args.channel), ("language", args.lang)) if v}
            import_sources(root, args.sources, theme=theme, screen=args.screen, lane=lane,
                           machine=args.machine or os.environ.get("NIER_MACHINE"),
                           personal=args.personal, tags=args.tag, notes=args.notes,
                           steam=steam, force=args.force)
        elif args.cmd in ("find", "latest"):
            items = select(entries(root), theme=args.theme, screen=args.screen,
                           machine=args.machine, lane=args.lane, since=args.since,
                           until=args.until, tags=args.tag)
            show(latest(items) if args.cmd == "latest" else items, root, args.long, args.json)
        elif args.cmd == "compare":
            print(compare(root, args.screen, args.across, args.grid, theme=args.theme,
                          machine=args.machine, lane=args.lane, since=args.since,
                          until=args.until, tags=args.tag))
        elif args.cmd == "gallery":
            print(gallery(root))
        elif args.cmd == "mask":
            personal = {"keep": None, "yes": True, "no": False}[args.personal]
            print(mask(root, args.image, args.rect, personal=personal))
        elif args.cmd == "migrate":
            stats = migrate(root, args.src, theme=args.theme, machine=args.machine, lane=args.lane)
            for key, n in sorted(stats["screens"].items()):
                print(f"  {key}: {n}")
            print(f"migrated {stats['imported']} shots ({stats['duplicates']} already there) "
                  f"into {root}")
    except ShotsError as exc:
        print(f"shots: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
