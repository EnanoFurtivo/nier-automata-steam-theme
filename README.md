# NieR:Automata for Steam's game mode

A [CSS Loader](https://docs.deckthemes.com/) (Decky) theme that dresses Steam's game mode
(Big Picture / SteamOS) as the NieR:Automata menus: beige paper with a dot pattern, faint
diagonals and a vignette, dark grey ink, option bars with a solid square in front, the focused
option inverted with NieR's cursor on its left, the dotted guard at the top and bottom, titles
with their "ghost" copy, a short glitch when moving, and a fine grid that scales with the
resolution.

It is a fan theme with no assets from the game: the typeface is M PLUS 1p (or Zen Kaku Gothic
New), both free under the SIL Open Font License and bundled in `fonts/`.

Made and tested on CachyOS Handheld Edition, with a 4K TV over HDMI.

This repository holds two CSS Loader themes and their shared tooling:

- `bigpicture/`: this theme, **NieR-Automata** (game mode / Big Picture, target System-Wide).
- `desktop/`: **NieR-Automata Desktop**, its sister theme for the desktop Steam client
  (see [desktop/README.md](desktop/README.md)).
- `shared/`: the build engine, dev tools, tests, docs, and the canonical `fonts/` and `art/`
  (each theme folder links to them).
- `audio/`: Audio Loader pack templates (no audio).

## What it covers

Main menu, quick access (Decky included), home, library, game page, settings, on-screen
keyboard, search, context menus and dialogs.

## Screenshots

Taken on a 4K TV in privacy mode (avatars are ink squares and the display model is hidden).

| | |
|---|---|
| ![Home](screenshots/01-inicio.jpg) Home | ![Library](screenshots/02-biblioteca.jpg) Library |
| ![Game page](screenshots/03-juego.jpg) Game page | ![Main menu](screenshots/04-menu.jpg) Main menu |
| ![Settings › Display](screenshots/05-configuracion.jpg) Settings › Display | ![Quick access](screenshots/06-acceso-rapido.jpg) Quick access |
| ![Context menu](screenshots/07-menu-contextual.jpg) Context menu | ![Game properties](screenshots/08-propiedades.jpg) Game properties |
| ![On-screen keyboard](screenshots/09-teclado.jpg) On-screen keyboard | ![Notification](screenshots/10-toast.jpg) Notification (detail) |

![Covers: Original colour, Sepia and NieR palette](screenshots/11-caratulas.jpg)
The Carátulas (covers) option: Original colour, Sepia and NieR palette.

## Options

All of them are changed from CSS Loader (quick access menu → CSS Loader → NieR:Automata). The
option names are in Spanish, as in the theme's manifest:

| Option | Values | Default |
|---|---|---|
| Trama de fondo (background pattern) | Yes / No | No |
| Glitch al enfocar (glitch on focus) | Yes / No | Yes |
| Cuadrícula (grid) | No / Suaves (soft) / Marcadas (strong): a fine grid (horizontal and vertical lines) over the screen; line width and spacing scale with the screen height | Marcadas |
| Carátulas (covers) | Color original / Sepia / Paleta NieR (a gradient map brings every image into the menu palette: ink in the shadows, paper in the highlights). Applies to every game image and avatar, on every screen, the quick access menu and the in-game overlay, focused ones too | Sepia |
| Íconos del menú (menu icons) | Cuadrados (squares) / Íconos de Steam (Steam's icons) | Cuadrados |
| Tipografía (typeface) | M PLUS 1p / Zen Kaku Gothic / Steam (Motiva Sans) | M PLUS 1p |
| Ajuste para HDR (HDR adjustment) | No / Suave / Medio / Fuerte (soft / medium / strong): for Steam with HDR on, where gamescope's SDR→HDR conversion leaves the paper washed out and whiter. Darkens and desaturates the paper family (≈ −6 %, −12 % and −18 % lightness; Medio and Fuerte also −15 % and −25 % saturation) keeping the hue and the contrast with the ink. Only the theme's colours change: covers are left alone | No |

## Install

1. Install Decky Loader and, from its store, CSS Loader.
2. Copy the `bigpicture/` folder, with its linked fonts and art, to
   `~/homebrew/themes/NieR-Automata`: `cp -rL bigpicture ~/homebrew/themes/NieR-Automata`
   (for development, link it instead: `python3 shared/dev/link_theme.py --theme bigpicture`).
3. Quick access menu (`…` button) → plug icon → CSS Loader → turn on **NieR:Automata**.

## Turning it off (or if something breaks)

The theme only injects CSS: it does not touch Steam's files or any other plugin's.

- **Normally:** CSS Loader → turn **NieR:Automata** off. Steam looks as always, instantly.
- **If you cannot reach the menu:** switch to desktop mode, open
  `~/homebrew/themes/NieR-Automata/config_USER.json` and set `"active": false`,
  or move the `NieR-Automata` folder out of `~/homebrew/themes/`. Go back to game mode.
- **Last resort:** disable CSS Loader in Decky (Decky settings → Plugins).

## How it is made

Everything below runs from the repo root. In `bigpicture/` (the desktop theme has the same shape):

- `theme.json`: CSS Loader manifest (version 9): which CSS goes to which window, and the options.
- `css/`: what CSS Loader injects. **Generated**, never edited by hand.
- `fonts/`, `art/`, `LICENSE`: committed symlinks to `shared/fonts`, `shared/art` and the
  root `LICENSE`, so the folder works on its own as `/themes_custom/NieR-Automata/…`.
- `dev/src/`: the CSS sources, one per area (`base`, `shell`, `mainmenu`, `qam`, `controls`,
  `library`, `gamepage`, `settings`, `keyboard`, `dialogs`, `toasts`, and `opt/` for the options).
- `dev/build.py`: generates `css/` from `dev/src/` through the shared engine
  (`shared/dev/build.py`). It uses CSS Loader's stable class names (`mainmenu_Item`,
  `gamepaddialog_Field`, …), so the theme survives Steam updates. If the installed Steam
  still uses a class's previous hash, it adds that hash as a fallback
  (`:is(.name, [class~='previousHash'])`) only for the classes listed in
  `bigpicture/dev/prev_hash_needed.txt` (the fallback on every class made style recalculation
  4-7 times slower); after a Steam update: `python3 bigpicture/dev/build.py --detect-prev-hash`.

The builds read CSS Loader's `css_translations.json` from `~/homebrew/themes/` (or
`NIER_TRANSLATIONS=<path>`). After editing a theme's `dev/src/`:

```sh
python3 bigpicture/dev/build.py    # or: python3 desktop/dev/build.py
python3 shared/dev/link_theme.py --theme bigpicture   # once: ~/homebrew/themes/NieR-Automata -> bigpicture/
```

and reload the themes from CSS Loader. Store packages: `python3 shared/dev/package.py --theme
bigpicture|desktop` (see [shared/docs/STORE.md](shared/docs/STORE.md)). Branches and the
`main` automation: [shared/docs/DEVELOPMENT.md](shared/docs/DEVELOPMENT.md).

## Tests

Standard library `unittest` (the live tests also use Pillow, and the virtual pad
python-evdev). From the repo root:

```sh
# offline: both builds, generated CSS, manifests, packages, tools (a few seconds, no Steam needed)
python3 -m unittest discover -s shared/tests -t .

# live: against the real Steam (game mode running, CEF debugger on 127.0.0.1:8080)
NIER_LIVE=1 python3 -m unittest discover -s shared/tests/live -t .

# only the whole-theme surface suite, or one part of it
NIER_LIVE=1 python3 -m unittest shared.tests.live.test_theme_bigpicture shared.tests.live.test_theme_menus
NIER_LIVE=1 python3 -m unittest shared.tests.live.test_theme_ingame
```

`NIER_CDP=host:port` points the live tests and tools at another debugger, e.g. the living-room
PC through `ssh -L 18080:localhost:8080 <host>` and `NIER_CDP=127.0.0.1:18080`.

Without `NIER_LIVE=1`, or with Steam's debugger unreachable, the live tests are skipped. They
need the theme active in CSS Loader and take the screen while they run; every test leaves
Steam as it found it: menus closed, back on Home, keyboard hidden, no game running, virtual
pad removed, theme options restored. They work with Steam in Spanish or in English.

`shared/tests/live/test_theme_*.py` walk every surface the theme dresses: home and its tabs, every
library tab, the game page (top, tabs, scrolled, play strip, ProtonDB / compatibility /
family badges, Manage menu), every Settings and game Properties page, controller
configuration and "no controllers connected", search and its tabs, the on-screen keyboard,
Downloads, Media, context menus, modals, the power menu, the main menu, every quick access
tab (with a friend chat open), notification toasts, the game launch splash and, with The
Binding of Isaac: Rebirth (appid 250900) running, the in-game menus (main menu, quick access,
Achievements, Guides, Notes, Game recording, controller configuration) at native and at low
resolution. On each one they check the theme's contract (`shared/tests/live/contract.py`): no element
painted Steam blue or navy and no blue pixels outside images, enough paper on screen, the
theme's typeface on every text, no text without contrast against its background, no label cut
vertically, the Cuadrícula grid present and the focus drawn as the ink bar with cream text.
Each surface leaves a scale-1 screenshot (privacy mode: avatars as ink squares) in
`.shots/live/<date>/`, which git ignores; `NIER_LIVE_OUT=<dir>` changes the folder.

The in-game tests launch Isaac and quit it through Steam's "Exit game"; they are skipped if
the game is not installed or another game is already running. While the game runs, input goes
only through Steam's APIs or the virtual pad (`shared/dev/tools/gamepad.py`), never the keyboard.

### Regenerating the gallery

```sh
python3 -m shared.dev.tools.gallery --dry-run      # list the steps, touch nothing
python3 -m shared.dev.tools.gallery [--only toast] # rewrite screenshots/*.jpg (or one of them)
```

It saves your option values, switches every option to its default, turns privacy mode on
(avatars as ink squares, account and friends' names covered, checked before each capture),
takes 4K gamescope screenshots and writes 1920 px JPEGs under 1 MiB with the privacy marker.
At the end it always puts your options back, turns privacy mode off and returns home. No game
is launched (the game page is Isaac's) and no key is sent while a game is running.

## Privacy

The repository is public. Before every `git push`, from the repo root:

```sh
python3 -m shared.dev.tools.privacy_check
```

It must end with `limpio` (clean, exit code 0); otherwise do not publish. It checks the files
that would be committed, the whole history (`git log -p --all`, messages included) and the
author and committer signatures. It looks for `config_USER.json`, audio, real machine paths
(`/home/<user>/…`, `/tmp/claude-<uid>/…`), e-mails that are not noreply, and JPEG screenshots
without the privacy-mode marker (`Comment=nier-privacy`).

Your personal data (e-mail, name, your own paths) goes in `shared/dev/tools/privacy_denylist.local`,
one per line (`#` for comments). Git ignores that file and the check never prints its
contents: it only says where each item appeared and a masked hint. Without that file it only
checks the generic patterns and warns.

## License

MIT (see `LICENSE`). The typefaces keep their SIL OFL 1.1 license.

## Credits

- Typefaces: [M PLUS 1p](https://fonts.google.com/specimen/M+PLUS+1p) and
  [Zen Kaku Gothic New](https://fonts.google.com/specimen/Zen+Kaku+Gothic+New), SIL OFL 1.1
  (licenses in `shared/fonts/`).
- NieR:Automata belongs to Square Enix / PlatinumGames. This theme is not affiliated with them
  and uses no assets from the game.

## Audio (optional)

Sounds and menu music come from the [Audio Loader](https://github.com/DeckThemes/SDH-AudioLoader)
Decky plugin, not from this theme, and this repository contains no audio. Recommended setup:
the [NieR Perfect YoRHa OS Sound FX](https://deckthemes.com/themes/view?themeId=622f7fe1-9984-4383-9964-03e3177c5b7c)
pack by Who!#6464, plus City Ruins as menu music from a file you own, installed with
`python3 -m shared.dev.tools.audio_pack --music <your-file>` (music volume 0.15). Details and known
issues: [shared/docs/AUDIO.md](shared/docs/AUDIO.md).
