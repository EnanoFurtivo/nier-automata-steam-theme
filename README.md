# NieR:Automata for Steam's game mode

**NieR-Automata** is a [CSS Loader](https://docs.deckthemes.com/) theme that dresses Steam's game
mode as the NieR:Automata menus. That covers Big Picture, SteamOS game mode and the Steam Deck.
CSS Loader is a [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) plugin.

You get beige paper with a fine grid, faint diagonals and a vignette, and dark grey ink. Options
sit on bars with a solid square in front, and the focused one turns into an ink bar with cream
text and NieR's cursor on its left. Dotted guards run along the top and bottom of the screen.
Titles carry a faint "ghost" copy, and a short glitch plays when the focus moves.

The theme only injects CSS. It never touches Steam's files or any plugin's, and turning it off
in CSS Loader brings Steam's own look back straight away. It is an unofficial fan theme with no
game assets (see [Licence and credits](#licence-and-credits)).

A sister theme for the desktop client, **NieR-Automata Desktop**, lives in
[`desktop/`](desktop/) (see [below](#nier-automata-desktop)).

## Screenshots

These were taken on a 4K TV with every option at its default. They were taken in privacy mode,
so avatars are ink squares and account and friends' names are covered.

<!-- Gallery: `python3 -m shared.dev.tools.gallery` rewrites these files under the same names.
     Captions follow its SHOTS list (shared/dev/tools/gallery.py). Every screenshots/NN-*.jpg must
     stay referenced here (shared/tests/test_gallery.py). -->

| | |
|---|---|
| ![Home](screenshots/01-inicio.jpg)<br>Home | ![Library](screenshots/02-biblioteca.jpg)<br>Library |
| ![Game page](screenshots/03-juego.jpg)<br>Game page | ![Main menu](screenshots/04-menu.jpg)<br>Main menu |
| ![Settings › Display](screenshots/05-configuracion.jpg)<br>Settings › Display | ![Quick access](screenshots/06-acceso-rapido.jpg)<br>Quick access |
| ![Context menu](screenshots/07-menu-contextual.jpg)<br>Context menu | ![Game properties](screenshots/08-propiedades.jpg)<br>Game properties |
| ![On-screen keyboard](screenshots/09-teclado.jpg)<br>On-screen keyboard | ![Notification (detail)](screenshots/10-toast.jpg)<br>Notification (detail) |

![Covers: Original colour, Sepia and NieR palette](screenshots/11-caratulas.jpg)
The Carátulas (covers) option: Color original, Sepia and Paleta NieR.

## What it covers

- **Big Picture:**
  - home and its tabs, and every library tab;
  - game pages, with the ProtonDB, compatibility and family badges and the Manage menu;
  - every Settings page, a game's Properties and controller configuration;
  - search, the on-screen keyboard, Downloads and Media;
  - context menus, dialogs, the power menu and the game launch splash.
- **Side menus:** the main menu and the quick access menu, with Decky's panel and its plugins
  (see [Compatibility](#compatibility)).
- **Notification toasts.**
- **While a game runs:** Steam's in-game menus (main menu, quick access, Achievements, Guides,
  Notes, Game recording and controller configuration).
- **The Steam Deck** (see below).
- **Store pages** (see below).

Steam Community pages opened inside Big Picture (profiles, friends' activity) are not themed in
this version; they keep Steam's own dark look.

### On the Steam Deck

The Deck shows Big Picture at 1280×800 (16:10). Its adjustments ship in the same theme, so there
is nothing extra to install:

- the guards above and below the page are smaller, and so are the help strip's labels, so more
  of the page fits;
- the main menu fits the screen, with or without a game running, and so does the running game's
  own column;
- quick access and the page's paper layers are sized for a 16:10 screen;
- a fix for the on-screen keyboard (under the Teclado en pantalla option).

These rules follow the screen's size, not the device: a Deck docked to a TV gets the TV look.

### Store pages

The theme also dresses the Steam store (store.steampowered.com) when Big Picture opens it,
through CSS Loader's `storepages` tab. There is no separate switch for it: it comes on with the
theme.

- It follows Steam's gamepad layout of the store, and the narrow layout on the Steam Deck.
- The d-pad focus is drawn the Big Picture way: the ink bar on rows, buttons and menus, and a
  paper gap with an ink frame around pictures.
- Every option except Íconos del menú and Teclado en pantalla applies there too.

## Requirements

- [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader), with **CSS Loader**
  installed from the Decky store.
- The **stable** Steam client. **The Steam beta client is not supported yet.** The beta's new
  build changed every class name in Steam's UI. Until CSS Loader's translations cover it, the
  theme matches almost nothing there. That work is tracked in
  [DEVELOPMENT.md](shared/docs/DEVELOPMENT.md#beta-lane).

Tested on a 4K TV, a Steam Deck and a desktop PC.

## Install

The theme is **not on the DeckThemes store yet**. Install it by hand:

1. Install Decky Loader and, from its store, CSS Loader.
2. Get this repository. Either clone it:

   ```sh
   git clone https://github.com/EnanoFurtivo/nier-automata-steam-theme.git
   cd nier-automata-steam-theme
   ```

   or download it from GitHub (**Code → Download ZIP**) and extract it with a tool that keeps
   symbolic links, such as `unzip`. The theme folder links to `shared/fonts`, `shared/art` and
   `LICENSE`, so keep the whole repository together.
3. From the repository root, copy the theme into CSS Loader's themes folder. The `-L` flag
   copies the linked fonts and art as real files.

   ```sh
   cp -rL bigpicture/. ~/homebrew/themes/NieR-Automata
   ```

   Keep the folder name `NieR-Automata` exactly as shown. The CSS loads its fonts and art from
   `/themes_custom/NieR-Automata/`.
4. Open the quick access menu (`…` button), then the plug icon, then **CSS Loader**, and turn on
   **NieR:Automata**. If it isn't listed, reload the themes in CSS Loader.

To follow the repository with `git pull` instead of copying, link the folder:
`python3 shared/dev/link_theme.py --theme bigpicture`. This makes `~/homebrew/themes/NieR-Automata`
a link to `bigpicture/` in your clone. It leaves an existing real folder alone, so move a copied
install out of the way first.

### Updating

Get the new version (`git pull`, or a fresh zip), run the same `cp` command again, then reload
the themes in CSS Loader. Copying over the old folder keeps your option choices, which CSS
Loader stores in `config_USER.json` inside the theme folder. With a linked install, `git pull`
and a reload are enough.

### Turning it off (or if something breaks)

- **Normally:** turn **NieR:Automata** off in CSS Loader. Steam looks as it always does,
  straight away.
- **If you can't reach the menu:** switch to desktop mode and open
  `~/homebrew/themes/NieR-Automata/config_USER.json`. Set `"active": false` there, or move the
  `NieR-Automata` folder out of `~/homebrew/themes/`. Then go back to game mode.
- **Last resort:** disable CSS Loader in Decky (Decky settings → Plugins).

## Options

You change the options in CSS Loader: quick access menu → CSS Loader → NieR:Automata. The option
labels are in Spanish on purpose, as in the theme's manifest. The English gloss is in brackets.

| Option | Values | Default | What it does |
|---|---|---|---|
| Trama de fondo (background pattern) | Yes / No | No | Adds a dot pattern to every paper surface. |
| Glitch al enfocar (glitch on focus) | Yes / No | Yes | Plays a short tear and colour split when the focus moves. |
| Cuadrícula (grid) | No / Suaves (soft) / Marcadas (strong) | Marcadas | Draws a fine grid of horizontal and vertical lines on the paper. It has 170 cells per screen height, so it looks the same at 800p and on a 4K TV. It never rules over covers, avatars or screenshots. |
| Carátulas (covers) | Color original / Sepia / Paleta NieR (NieR palette) | Sepia | Prints every game image and avatar in sepia, or through a gradient map into the menu palette (ink in the shadows, paper in the highlights). This covers focused images too, on every screen, in quick access and in the in-game menus. Color original leaves them as Steam shows them. |
| Íconos del menú (menu icons) | Cuadrados (squares) / Íconos de Steam (Steam's icons) | Cuadrados | Shows squares or Steam's own icons in the main menu and in the Settings page list. |
| Teclado en pantalla (on-screen keyboard) | Yes / No | Yes | Dresses Steam's on-screen keyboard, with the Steam Deck fix. No leaves Steam's own keyboard. |
| Tipografía (typeface) | M PLUS 1p / Zen Kaku Gothic / Steam (Motiva Sans) | M PLUS 1p | Sets the typeface for all text. |
| Ajuste para HDR (HDR adjustment) | No / Suave (soft) / Medio (medium) / Fuerte (strong) | No | Darkens the paper for Steam with HDR on. See [HDR](#hdr). |

Every option except Íconos del menú and Teclado en pantalla also applies to the store pages.

## Compatibility

### Decky plugins

Steam's own controls that a plugin uses (quick access rows, toggles, dropdowns, buttons,
dialogs, context menus and toasts) follow the theme everywhere, so most plugins look at home
without any special rule. Two plugins draw parts of their UI themselves, and those parts have
extra rules:

| Plugin | Version checked | What is dressed |
|---|---|---|
| [ProtonDB Badges](https://github.com/bschelst/protondb-decky) | 1.3.4 | The tier badge and buttons on the game page, the tier chip on library capsules and the analysis dialog. Its badge on the store page is left alone. |
| [EmuDecky](https://github.com/EmuDeck/EmuDecky) | 1.0.2-1 | The quick access panel, the cheat sheet pages and the CloudSync toasts. These rules were written from the plugin's source and have not been checked live yet. |

Plugin files are never touched, and turning the theme off gives each plugin its own look back.
Details are in [shared/docs/COMPATIBILITY.md](shared/docs/COMPATIBILITY.md).

### Audio (optional)

The theme is CSS only, and **this repository contains no audio files**. NieR's sounds come from
the [Audio Loader](https://github.com/DeckThemes/SDH-AudioLoader) Decky plugin, with two packs:

- **Sound effects:** the NieR Perfect YoRHa OS Sound FX pack, another author's work on the
  DeckThemes store.
- **Menu music:** City Ruins, from a file you own. Install it with
  `python3 -m shared.dev.tools.audio_pack --music <your-file>`. It installs the pack from the
  template in [`audio/menu-music/`](audio/menu-music/pack.json) together with your file.

The recommended music volume is 0.15. One known issue: Audio Loader also plays the menu music in
the desktop session when Steam is open there. Setup and details are in
[shared/docs/AUDIO.md](shared/docs/AUDIO.md).

### HDR

With HDR on in game mode, gamescope's SDR→HDR conversion leaves the paper washed out, whiter
and flatter. The **Ajuste para HDR** option darkens the paper and keeps its hue and its contrast
with the ink:

| Value | Paper lightness | Saturation |
|---|---|---|
| Suave | about 6 % darker | unchanged |
| Medio | about 12 % darker | 15 % less |
| Fuerte | about 18 % darker | 25 % less |

Only the theme's colours change: covers are left alone.

## Troubleshooting

- **Steam looks wrong and you want it back to normal.** See
  [Turning it off](#turning-it-off-or-if-something-breaks).
- **The theme barely changes anything.** Check that Steam is on the stable client. The beta
  client isn't supported yet. The channel is under Settings › System › Steam Client Update
  Channel.
- **Text shows in a fallback font, or the backdrop art is missing.** The theme folder in
  `~/homebrew/themes/` must be named exactly `NieR-Automata`, and it must hold real `fonts/` and
  `art/` folders. Install with `cp -rL` as shown above.
- **An update doesn't show.** Reload the themes in CSS Loader after copying.
- **The paper looks washed out with HDR on.** Try Ajuste para HDR (Suave, Medio or Fuerte).
- **You want Steam's own on-screen keyboard.** Set Teclado en pantalla to No.
- **Menu music plays on the desktop.** This is a known Audio Loader issue. Set its music volume
  to 0 or its Music Pack to None. See [AUDIO.md](shared/docs/AUDIO.md).
- **A Decky plugin shows Steam blue, white text on paper, or rounded corners.**
  [Open an issue](https://github.com/EnanoFurtivo/nier-automata-steam-theme/issues) with the
  plugin's name and version and a screenshot.

## NieR-Automata Desktop

**NieR-Automata Desktop** (`desktop/`, shown as NieR:Automata Desktop, CSS Loader target
Desktop) is the sister theme for the **desktop** Steam client. It uses the same palette,
typefaces and focus bar.

**Status:**

- It is at **v1.0.0**.
- It is not on the DeckThemes store yet.
- As with the main theme, the Steam beta client isn't supported yet.

| ![Library](screenshots/desktop/01-biblioteca.jpg)<br>Library | ![Game page](screenshots/desktop/02-juego.jpg)<br>Game page |
|---|---|
| ![Context menu](screenshots/desktop/03-menu-contextual.jpg)<br>Context menu | ![Settings › In Game](screenshots/desktop/04-configuracion.jpg)<br>Settings › In Game |

![Covers: Original colour, Sepia and NieR palette](screenshots/desktop/05-caratulas.jpg)

**What it dresses:**

- the main window: the title bar with Steam's menus, the top navigation, the URL bar and the
  bottom bar;
- the library: the game list, the library home and game pages;
- the friends list and chat;
- Steam's menus;
- Settings, a game's Properties and other dialogs;
- store pages opened in the desktop client. There, Steam's panels and gradients are dropped so
  the paper shows through, and buttons become option strips.

Rows and buttons turn into the ink focus bar on hover and on keyboard selection. It has no
Decky plugin rules, since the desktop client runs no Decky plugins.

**Install.** You need Decky Loader with CSS Loader, as above. On a desktop Linux system, open
Big Picture once to reach the Decky store; CSS Loader then also styles the desktop client.

1. From the repository root, run:

   ```sh
   cp -rL desktop/. "$HOME/homebrew/themes/NieR-Automata Desktop"
   ```

   Keep that folder name exactly as shown.
2. Turn on **NieR:Automata Desktop** in CSS Loader.

You can also link it instead of copying, with
`python3 shared/dev/link_theme.py --theme desktop`. Change its options from Big Picture's quick
access menu (CSS Loader → NieR:Automata Desktop) or from the CSS Loader desktop app.

| Option | Values | Default | What it does |
|---|---|---|---|
| Glitch al enfocar (glitch on focus) | Yes / No | Yes | Plays a short tear and colour split on hover and on keyboard selection. |
| Cuadrícula (grid) | No / Suaves (soft) / Marcadas (strong) | Marcadas | Draws a fine grid of horizontal and vertical lines on the paper. |
| Carátulas (covers) | Color original / Sepia / Paleta NieR (NieR palette) | Sepia | Prints game art and avatars in sepia or in the menu palette. Color original leaves them as Steam shows them. |
| Tipografía (typeface) | M PLUS 1p / Zen Kaku Gothic / Steam (Motiva Sans) | M PLUS 1p | Sets the typeface for all text. |

All four options also apply to the store pages. The desktop theme has no background pattern,
menu icon, keyboard or HDR option. More detail is in [desktop/README.md](desktop/README.md).

## Contributing

Pull requests go against `main`. [CONTRIBUTING.md](CONTRIBUTING.md) explains how to propose a
change. [shared/docs/DEVELOPMENT.md](shared/docs/DEVELOPMENT.md) covers:

- the repository layout;
- the build and test commands;
- how the Steam Deck, store-page and beta work is organised.

Publishing to DeckThemes is covered in [shared/docs/STORE.md](shared/docs/STORE.md) and
[shared/docs/COMPLIANCE.md](shared/docs/COMPLIANCE.md).

<details>
<summary>Development quick reference</summary>

| Folder | What |
|---|---|
| `bigpicture/` | NieR-Automata (game mode) |
| `desktop/` | NieR-Automata Desktop |
| `shared/` | Build engine and tools (`dev/`), tests, docs, and the canonical `fonts/` and `art/` |
| `audio/` | Audio Loader pack templates (never audio files) |
| `screenshots/` | The galleries above (`desktop/` for the desktop theme): the only screenshots the repository publishes |

Each theme folder has:

- `theme.json`, the CSS Loader manifest (version 9);
- `css/`, **generated** from `dev/src/` and never edited by hand;
- `fonts/`, `art/` and `LICENSE`, which are committed symlinks into `shared/` and the root.

The sources use CSS Loader's readable class names (`mainmenu_Item`, ...), which survive Steam
updates. The builds read CSS Loader's `css_translations.json` from `~/homebrew/themes/`, or the
file named in `NIER_TRANSLATIONS=<path>`.

From the repository root:

```sh
python3 bigpicture/dev/build.py                      # or desktop/dev/build.py: regenerate css/
python3 shared/dev/link_theme.py --theme bigpicture  # once: link the folder into ~/homebrew/themes/
python3 -m unittest discover -s shared/tests -t .    # offline tests: a few seconds, no Steam needed
NIER_LIVE=1 python3 -m unittest discover -s shared/tests/live -t .  # live tests against a running Steam
python3 bigpicture/dev/build.py --detect-prev-hash   # after a Steam update (prev_hash_needed.txt)
python3 -m shared.dev.tools.gallery --dry-run        # gallery steps; without --dry-run it rewrites screenshots/
python3 shared/dev/package.py --theme bigpicture --check  # store package checks (or --theme desktop)
python3 -m shared.dev.tools.privacy_check            # before every push: must end with "limpio"
```

- **Tests:** the tests use the standard library's `unittest`. The live tests also need Pillow
  and python-evdev, the theme turned on, and Steam's CEF debugger on `127.0.0.1:8080`
  (`NIER_CDP=host:port` for another machine).
  - Without `NIER_LIVE=1` they are skipped.
  - They take over the screen while they run, and leave Steam as they found it.
  - They walk every surface the theme dresses and check the theme's contract on each one.
    The contract is in `shared/tests/live/contract.py`.
  - The desktop suite is described in
    [shared/tests/live/desktop/README.md](shared/tests/live/desktop/README.md).
- **Gallery:** the gallery tool first saves your option values. It then sets every option to
  its default, turns privacy mode on and takes 4K screenshots, which it writes as 1920 px JPEGs
  with the privacy marker. At the end it always restores your options and turns privacy mode
  off.
- **Privacy:** the repository is public. `privacy_check` scans the files about to be committed,
  the whole history and the commit signatures. Put your own personal data in
  `shared/dev/tools/privacy_denylist.local`, one item per line. Git ignores that file, and the
  check never prints its contents.

</details>

## Licence and credits

- **Code:** MIT. See [LICENSE](LICENSE).
- **Typefaces:**
  - [M PLUS 1p](https://fonts.google.com/specimen/M+PLUS+1p), copyright 2016 The M+ Project
    Authors.
  - [Zen Kaku Gothic New](https://fonts.google.com/specimen/Zen+Kaku+Gothic+New), copyright
    2022 The Zen Kaku Gothic Project Authors.

  Both are under the SIL Open Font License 1.1, and both ship as lossless WOFF2 repackagings
  of the upstream files. Licence texts:
  [OFL-MPLUS1p.txt](shared/fonts/OFL-MPLUS1p.txt) and
  [OFL-ZenKakuGothicNew.txt](shared/fonts/OFL-ZenKakuGothicNew.txt). Each theme's
  `NOTICE.txt` lists them too ([bigpicture/NOTICE.txt](bigpicture/NOTICE.txt),
  [desktop/NOTICE.txt](desktop/NOTICE.txt)).
- **Artwork:** the backdrop ([shared/art/backdrop.svg](shared/art/backdrop.svg)) is original.
  Every other shape, pattern and colour is drawn in CSS.

**Disclaimer.** This is an unofficial, fan-made project. It is not affiliated with or endorsed
by Square Enix, PlatinumGames or Valve, and it contains no game assets. NieR:Automata is a
trademark of Square Enix; the game was developed by PlatinumGames. Steam is a trademark of
Valve. All trademarks belong to their respective owners.
