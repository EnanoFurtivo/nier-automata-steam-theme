#!/usr/bin/env python3
"""Build the DeckThemes store zip for one of the repo's themes.

    python3 shared/dev/package.py --theme bigpicture          # check + write dist/bigpicture/<name>-<version>.zip and dist/bigpicture/imagenes/
    python3 shared/dev/package.py --theme desktop --check     # only run the checks, write nothing

The zip holds only what CSS Loader loads from the theme folder (theme.json, css/, fonts/,
art/) plus LICENSE and NOTICE.txt, at the root of the archive (the layout the DeckThemes zip
upload expects). fonts/, art/ and LICENSE are committed symlinks to the shared copies
(../shared/fonts, ../shared/art, ../LICENSE): the zip holds the real files. Everything else
(dev/, shared/, tests, docs, screenshots/, README, config_USER.json, ...) stays out.

The checks mirror the DeckThemes backend (github.com/DeckThemes/CssLoader-ThemeApi:
ValidateCssThemeTask, CssManifestV1..V9Validator, FolderSizeConstraintTask, appsettings):
manifest 1-9, name without "/", field lengths, valid targets, patches with "values" and a
default among them, inject files that exist and end in .css, the 10 MiB limit on the
unpacked theme and on the uploaded zip, and the store images (max 5, JPG/PNG, max 1 MiB).
It also checks that every /themes_custom/<name>/... URL in the CSS is in the zip, and two of
the submission terms that can be checked mechanically (docs.deckthemes.com/Submission): a
single target (the site enforces one), every custom property the theme declares is either
prefixed --nier- or one of Steam's own variables that the theme overrides, and the on-screen
keyboard styling of this System-Wide theme sits only behind a checkbox option. The full list
of requirements and how each one is met is in shared/docs/COMPLIANCE.md.
"""
import argparse
import io
import json
import os
import re
import shutil
import sys
import urllib.parse
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# The repo's themes, by --theme id: folder, manifest name, store branch (shared/dev/store_branch.py)
# and store preview images (repo-relative, in upload order: the first one is the cover).
THEMES = {
    "bigpicture": {
        "dir": "bigpicture", "name": "NieR-Automata", "branch": "store-bigpicture",
        "images": [
            "screenshots/04-menu.jpg",
            "screenshots/01-inicio.jpg",
            "screenshots/02-biblioteca.jpg",
            "screenshots/06-acceso-rapido.jpg",
            "screenshots/11-caratulas.jpg",
        ],
    },
    "desktop": {"dir": "desktop", "name": "NieR-Automata Desktop", "branch": "store-desktop",
                "images": [
                    "screenshots/desktop/01-biblioteca.jpg",
                    "screenshots/desktop/02-juego.jpg",
                    "screenshots/desktop/03-menu-contextual.jpg",
                    "screenshots/desktop/04-configuracion.jpg",
                    "screenshots/desktop/05-caratulas.jpg",
                ]},
}
THEME = os.path.join(REPO, THEMES["bigpicture"]["dir"])  # default theme folder


def theme_dir(theme):
    return os.path.join(REPO, THEMES[theme]["dir"])

# What gets shipped: files and whole folders, relative to the theme root.
SHIP_FILES = ["theme.json", "LICENSE", "NOTICE.txt"]
SHIP_DIRS = ["css", "fonts", "art"]
# Never shipped, even if it sits inside a shipped folder.
EXCLUDE_NAMES = {"config_USER.json", "config_ROOT.json", "__pycache__", ".DS_Store"}
EXCLUDE_SUFFIXES = (".pyc", ".mp3", ".ogg", ".wav", ".flac", ".local", ".ttf", ".woff")

# Limits from DeckThemes (appsettings.example.json and the submit page).
MAX_THEME_BYTES = 10 * 1024 * 1024      # MaxCssThemeSize: unpacked folder
MAX_ZIP_BYTES = 10 * 1024 * 1024        # MaxUploadFileSizes zip
MAX_IMAGE_BYTES = 1024 * 1024           # MaxUploadFileSizes jpg/png
MAX_IMAGES = 5                          # MaxImagesPerSubmission
MAX_NAME, MAX_AUTHOR, MAX_VERSION, MAX_DESCRIPTION = 100, 100, 16, 1000
PATCH_TYPES = {"dropdown", "checkbox", "slider", "none"}
# CSS targets the store accepts (api.deckthemes.com/themes/filters?type=CSS), without the
# "Profile"/"Preset" targets that are not user-pickable.
VALID_TARGETS = {
    "Background", "Desktop", "Desktop-Friends", "Desktop-Library", "Desktop-Store",
    "Desktop-Tweak", "Downloads", "Friends and Chat", "Home", "Keyboard", "Library",
    "Lock Screen", "Media", "Other", "Settings", "Snippet", "Store", "System-Wide", "Tweak",
}

# Store preview images of the Big Picture theme (repo-relative).
STORE_IMAGES = THEMES["bigpicture"]["images"]

FIXED_DATE = (1980, 1, 1, 0, 0, 0)  # reproducible zips


def load_manifest(root=THEME):
    with open(os.path.join(root, "theme.json"), encoding="utf-8") as fh:
        return json.load(fh)


def _excluded(name):
    return name in EXCLUDE_NAMES or name.endswith(EXCLUDE_SUFFIXES) or name.startswith(".")


def collect_files(root=THEME):
    """Sorted list of theme-relative paths (with "/") that go into the zip."""
    files = []
    for rel in SHIP_FILES:
        if os.path.isfile(os.path.join(root, rel)):
            files.append(rel)
    for top in SHIP_DIRS:
        base = os.path.join(root, top)
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if not _excluded(d))
            for name in filenames:
                if _excluded(name):
                    continue
                full = os.path.join(dirpath, name)
                files.append(os.path.relpath(full, root).replace(os.sep, "/"))
    return sorted(set(files))


def _patch_injects(manifest):
    for name, patch in manifest.get("patches", {}).items():
        for value, injects in (patch.get("values") or {}).items():
            yield f"{name}={value}", injects


def validate_manifest(manifest, files):
    """Return a list of problems the DeckThemes validator (or CSS Loader) would reject."""
    errors = []
    shipped = set(files)
    mv = manifest.get("manifest_version", 1)
    if not isinstance(mv, int) or not 1 <= mv <= 9:
        errors.append(f"manifest_version {mv!r} no es 1-9")
    name = manifest.get("name")
    if not isinstance(name, str) or not name:
        errors.append("falta name")
        name = ""
    if "/" in name:
        errors.append("name no puede tener '/'")
    if len(name) > MAX_NAME:
        errors.append(f"name supera {MAX_NAME} caracteres")
    if "display_name" in manifest and mv < 9:
        errors.append("display_name necesita manifest_version 9")
    for key, limit in (("author", MAX_AUTHOR), ("version", MAX_VERSION), ("description", MAX_DESCRIPTION)):
        value = manifest.get(key, "")
        if not isinstance(value, str):
            errors.append(f"{key} no es texto")
        elif len(value) > limit:
            errors.append(f"{key} supera {limit} caracteres")
    if not manifest.get("author"):
        errors.append("falta author")
    target = manifest.get("target")
    targets = target if isinstance(target, list) else [target]
    if isinstance(target, list):
        # Manifest 9 allows a list, but "On the DeckThemes site it has always been enforced
        # that a theme could only use a single target" (docs.deckthemes.com/CSSLoader/Features).
        errors.append("target tiene que ser uno solo (la tienda no acepta varios)")
    for t in targets:
        if t not in VALID_TARGETS:
            errors.append(f"target {t!r} no es válido en DeckThemes")

    def check_inject(where, rel, tabs):
        if not rel.endswith(".css"):
            errors.append(f"{where}: {rel} no es .css")
        if rel not in shipped:
            errors.append(f"{where}: {rel} no está en el zip")
        if not isinstance(tabs, list):
            errors.append(f"{where}: las pestañas de {rel} no son una lista")

    injects = manifest.get("inject", {})
    if not isinstance(injects, dict):
        errors.append("inject no es un diccionario")
        injects = {}
    for rel, tabs in injects.items():
        check_inject("inject", rel, tabs)
    for name_, patch in manifest.get("patches", {}).items():
        values = patch.get("values")
        if not isinstance(values, dict):
            errors.append(f"opción {name_}: falta values")
            continue
        if "default" in patch and patch["default"] not in values:
            errors.append(f"opción {name_}: el default no está en values")
        if "type" in patch and patch["type"] not in PATCH_TYPES:
            errors.append(f"opción {name_}: tipo {patch['type']!r} no válido")
    for where, files_map in _patch_injects(manifest):
        if not isinstance(files_map, dict):
            errors.append(f"{where}: no es un diccionario")
            continue
        for rel, tabs in files_map.items():
            if rel.startswith("--"):
                continue
            check_inject(where, rel, tabs)
    tabs_map = manifest.get("tabs", {})
    if not isinstance(tabs_map, dict) or not all(isinstance(v, list) for v in tabs_map.values()):
        errors.append("tabs tiene que ser un diccionario de listas")
    if "dependencies" in manifest:
        errors.append("dependencies: el tema no debería depender de otros temas")
    return errors


URL_RE = re.compile(r"""url\(\s*["']?/themes_custom/([^/"')]+)/([^"')?#]+)""")


def check_asset_urls(manifest, files, root=THEME):
    """Every /themes_custom/<name>/<path> referenced from shipped CSS must be shipped."""
    errors = []
    shipped = set(files)
    for rel in files:
        if not rel.endswith(".css"):
            continue
        with open(os.path.join(root, rel), encoding="utf-8") as fh:
            css = fh.read()
        for folder, path in URL_RE.findall(css):
            folder, path = urllib.parse.unquote(folder), urllib.parse.unquote(path)
            if folder != manifest["name"]:
                errors.append(f"{rel}: url apunta a /themes_custom/{folder}/ (no es {manifest['name']})")
            elif path not in shipped:
                errors.append(f"{rel}: falta {path} en el zip")
    return errors


# Steam's own custom properties that the theme overrides (it never declares new ones under
# these names). Anything else the theme declares must start with CSS_VAR_PREFIX
# ("This theme prefixes any CSS variables with a unique identifier").
CSS_VAR_PREFIX = "--nier-"
STEAM_VARS = {
    "--gamepadui-current-footer-height", "--basicui-header-height", "--font-family",
    "--keycap-fg", "--keycap-bg", "--radius-sm", "--radius-md", "--radius-lg",
    "--color-accent-contrast", "--color-text-light-title", "--color-text-light-subtitle",
    "--color-text-light-note", "--color-text-light-description", "--color-text-light-body",
    "--box-shadow-elevation-1", "--box-shadow-elevation-2", "--box-shadow-elevation--1",
    # desktop client: the design system's blue scale and its meters' inline --background
    "--color-blue-7", "--color-blue-8", "--color-blue-9", "--color-blue-10", "--color-blue-11",
    "--background",
    # store sale pages: the active tag tab's colour
    "--SaleTabActiveColor",
    # achievements table (library page and in-game): the rows' global % bars and the rare text
    "--color-achievements-global-progress-common", "--color-achievements-global-progress-rare",
    "--color-rare",
}
# Steam store pages: the theme overrides Valve's own palettes there, the store's gamepad
# variables (--gp*) and the React design system's colour scale (--color-*). Only these two
# Valve namespaces are accepted by pattern; anything new the theme declares stays --nier-*.
STEAM_VAR_PATTERNS = re.compile(
    r"^--gp(?:(?:Store|System)\w*Grey|(?:Background|Color|Shadow|Gradient|Corner)-[A-Za-z-]+)$"
    r"|^--color-(?:[a-z]+-\d{1,2}|text-[a-z]+-[a-z]+)$"
)
VAR_DECL_RE = re.compile(r"(?<![\w(-])(--[A-Za-z0-9_-]+)\s*:")
KEYBOARD_SELECTOR = "virtualkeyboard_"


def _css_texts(files, root):
    for rel in files:
        if rel.endswith(".css"):
            with open(os.path.join(root, rel), encoding="utf-8") as fh:
                yield rel, fh.read()


def check_css_variables(files, root=THEME):
    """Every custom property declared in shipped CSS is --nier-* or a Steam variable."""
    errors = []
    for rel, css in _css_texts(files, root):
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        for var in sorted(set(VAR_DECL_RE.findall(css))):
            if (not var.startswith(CSS_VAR_PREFIX) and var not in STEAM_VARS
                    and not STEAM_VAR_PATTERNS.match(var)):
                errors.append(f"{rel}: la variable {var} no lleva el prefijo {CSS_VAR_PREFIX}")
    return errors


def check_keyboard_toggle(manifest, files, root=THEME):
    """A System-Wide theme that styles the on-screen keyboard must let it be turned off:
    every CSS file with virtualkeyboard_ selectors is injected only by a checkbox option."""
    errors = []
    always = set(manifest.get("inject", {}))
    toggled = set()
    for patch in manifest.get("patches", {}).values():
        if patch.get("type") == "checkbox":
            for injects in (patch.get("values") or {}).values():
                toggled.update(injects or {})
    for rel, css in _css_texts(files, root):
        if KEYBOARD_SELECTOR not in css:
            continue
        if rel in always:
            errors.append(f"{rel}: estiliza el teclado y se inyecta siempre (tiene que poder apagarse)")
        elif rel not in toggled:
            errors.append(f"{rel}: estiliza el teclado fuera de una opción checkbox")
    return errors


def images_for(manifest):
    """Store images configured for the theme with this manifest name (repo-relative)."""
    for cfg in THEMES.values():
        if cfg["name"] == manifest.get("name"):
            return list(cfg["images"])
    return []


def check_images(images=STORE_IMAGES, root=REPO):
    errors = []
    if not 1 <= len(images) <= MAX_IMAGES:
        errors.append(f"hacen falta entre 1 y {MAX_IMAGES} imágenes")
    for rel in images:
        full = os.path.join(root, rel)
        if not rel.lower().endswith((".jpg", ".jpeg", ".png")):
            errors.append(f"{rel}: solo JPG o PNG")
        if not os.path.isfile(full):
            errors.append(f"{rel}: no existe")
        elif os.path.getsize(full) > MAX_IMAGE_BYTES:
            errors.append(f"{rel}: pesa más de 1 MiB")
    return errors


def build_zip(files, root=THEME):
    """Return the zip bytes: files at the archive root, fixed dates, sorted, deflated."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for rel in files:
            info = zipfile.ZipInfo(rel, FIXED_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with open(os.path.join(root, rel), "rb") as fh:
                zf.writestr(info, fh.read(), compresslevel=9)
    return buf.getvalue()


def run(root=THEME, out_dir=None, check_only=False, images=None, log=print):
    """Check the theme in `root` and (unless check_only) write the zip and the images.

    images: repo-relative store images; default the ones configured for the theme. With
    none, the package is still checked and written, with a warning.
    Returns (errors, zip_path or None)."""
    manifest = load_manifest(root)
    if images is None:
        images = images_for(manifest)
    files = collect_files(root)
    errors = validate_manifest(manifest, files)
    errors += check_asset_urls(manifest, files, root)
    errors += check_css_variables(files, root)
    if "System-Wide" in (manifest.get("target") if isinstance(manifest.get("target"), list) else [manifest.get("target")]):
        errors += check_keyboard_toggle(manifest, files, root)
    if images:
        errors += check_images(images, REPO)
    else:
        log(f"AVISO: {manifest.get('name')} no tiene imágenes para la tienda todavía")
    raw = sum(os.path.getsize(os.path.join(root, f)) for f in files)
    if raw > MAX_THEME_BYTES:
        errors.append(f"el tema descomprimido pesa {raw} bytes (máximo {MAX_THEME_BYTES})")
    data = build_zip(files, root)
    if len(data) > MAX_ZIP_BYTES:
        errors.append(f"el zip pesa {len(data)} bytes (máximo {MAX_ZIP_BYTES})")
    log(f"{len(files)} archivos, {raw / 2**20:.2f} MiB descomprimido, zip {len(data) / 2**20:.2f} MiB "
        f"(límite 10 MiB cada uno)")
    if errors:
        for e in errors:
            log(f"ERROR: {e}")
        return errors, None
    if check_only:
        log("ok (sin escribir nada)")
        return errors, None
    out_dir = out_dir or os.path.join(REPO, "dist", os.path.basename(os.path.normpath(root)))
    os.makedirs(out_dir, exist_ok=True)
    zip_path = os.path.join(out_dir, f"{manifest['name']}-{manifest.get('version', 'v1.0')}.zip")
    with open(zip_path, "wb") as fh:
        fh.write(data)
    log(f"zip: {os.path.relpath(zip_path)}")
    img_dir = os.path.join(out_dir, "imagenes")
    shutil.rmtree(img_dir, ignore_errors=True)
    if images:
        os.makedirs(img_dir)
        for i, rel in enumerate(images, 1):
            shutil.copyfile(os.path.join(REPO, rel), os.path.join(img_dir, f"{i}-{os.path.basename(rel)}"))
        log(f"imágenes (subirlas en este orden): {os.path.relpath(img_dir)}/")
    return errors, zip_path


def main(argv=None):
    ap = argparse.ArgumentParser(description="Arma el zip para la tienda DeckThemes.")
    ap.add_argument("--theme", required=True, choices=sorted(THEMES), help="qué tema empaquetar")
    ap.add_argument("--check", action="store_true", help="solo revisar, no escribir dist/")
    ap.add_argument("--out", help="carpeta de salida (por defecto dist/<tema>/)")
    args = ap.parse_args(argv)
    errors, _ = run(theme_dir(args.theme), out_dir=args.out, check_only=args.check)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
