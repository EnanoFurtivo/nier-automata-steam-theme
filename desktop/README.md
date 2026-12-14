# NieR:Automata for the Steam desktop client

A [CSS Loader](https://docs.deckthemes.com/) theme that dresses the **desktop** Steam client
(library, game pages, downloads, friends and chat, menus, Settings and other dialogs, and the
store pages it shows) like
the NieR:Automata menus: beige
paper with a fine square grid, the backdrop's long diagonals and arcs, ink text, translucent
option bars, and the game's focus bar (a solid ink bar with cream text, thin rules above and
below, and the NieR cursor outside it) on hover and on the selected item, with an optional
short glitch.

It is the desktop sister of the Big Picture / game mode theme in this repository and uses the
same palette and tokens. It leaves alone what the desktop client shares with Big Picture: Big
Picture itself, its store and toasts, and the in-game overlay keep their own look. The desktop's
notification toasts keep Steam's look too: each one is a window of its own, and CSS Loader
reaches a new window about 4 seconds after it opens, near the end of a toast's ~6 seconds.

This is an unofficial fan theme. It is not affiliated with or endorsed by Square Enix,
PlatinumGames or Valve, and uses no game assets: the typefaces are M PLUS 1p and Zen Kaku
Gothic New, both free under the SIL Open Font License.

## Options

Change them in CSS Loader (Big Picture quick access menu → CSS Loader → NieR:Automata Desktop,
or the CSS Loader desktop app). The option labels are in Spanish, like the Big Picture theme.

| Option | Values | Default |
|---|---|---|
| Glitch al enfocar (glitch on focus) | Yes / No | Yes |
| Cuadrícula (grid) | No / Suaves (soft) / Marcadas (strong) | Marcadas |
| Carátulas (game art) | Color original / Sepia / Paleta NieR (gradient map to the menu palette) | Sepia |
| Tipografía (typeface) | M PLUS 1p / Zen Kaku Gothic / Steam (Motiva Sans) | M PLUS 1p |

## Install

1. Install Decky Loader and, from its store, CSS Loader. On a desktop Linux distro, open Big
   Picture once to reach the Decky store; CSS Loader then also styles the desktop client.
2. The theme is not on the DeckThemes store yet. Copy this folder, with its linked fonts and
   art, to `~/homebrew/themes/NieR-Automata Desktop`. From the repository root (the same
   command updates an existing copy):

   ```sh
   cp -rL desktop/. "$HOME/homebrew/themes/NieR-Automata Desktop"
   ```
3. Turn on **NieR:Automata Desktop** in CSS Loader.

The Steam beta client is not supported yet: the theme targets the stable client.

## Turn it off

The theme only injects CSS; it does not touch Steam's or other plugins' files. Turn it off in
CSS Loader and Steam looks exactly as before.

## How it is built

- `theme.json`: the CSS Loader manifest (version 9): which CSS goes to which desktop window
  (`desktop` main window, `desktopchat` friends and chat, `menus` the menu windows, `popups`
  dialogs and find bars, `storepages` the store) and the options. `menus` and
  `popups` are the theme's own lists instead of CSS Loader's `desktopcontextmenu` and
  `desktoppopup`, which also reach windows Big Picture shares (its main menu and toasts, the
  in-game overlay).
- Big Picture shows the same store pages, marked `html.GamepadMode` (`html.DesktopUI` on the
  desktop): `dev/build.py` adds a zero-specificity `:where(:root:not(.GamepadMode) …)` guard
  to every selector of the files injected there.
- `css/`: what CSS Loader injects. **Generated**: do not edit it by hand.
- `dev/src/`: the CSS sources, one per area (`base`, `controls`, `shell`, `library`,
  `gamepage`, `friends`, `menus`, `dialogs`, `opt/` for the options and `store/` for the store
  pages), written with CSS Loader's readable class names (`steamdesktop_TitleBar`,
  `gamelistentry_Selected`, ...).
- `fonts/`, `art/`, `LICENSE`: committed symlinks to the repository's `shared/fonts`,
  `shared/art` and root `LICENSE`, so the folder works on its own as
  `/themes_custom/NieR-Automata%20Desktop/…`; the store package holds the real files.
- `dev/build.py`: checks every class name against CSS Loader's `css_translations.json` and
  writes `css/`, through the repository's shared engine (`shared/dev/build.py`).
- `dev/store/store_fonts.py`: inlines Latin subsets of the fonts and the backdrop art for the
  store pages (`dev/src/store/generated/store-assets.css`). The store's sources
  (`dev/src/store/`), output (`css/store/`) and tools (`dev/store/`) belong to the
  `storepages-desktop` branch.

From the repository root:

```sh
python3 shared/dev/link_theme.py --theme desktop   # once: ~/homebrew/themes/NieR-Automata Desktop -> desktop/
python3 desktop/dev/build.py                       # after every change in desktop/dev/src/
python3 shared/dev/package.py --theme desktop      # store package (shared/docs/STORE.md)
```

Then reload the themes in CSS Loader.

## License and credits

MIT (see `LICENSE` at the repository root).

- Typefaces: [M PLUS 1p](https://fonts.google.com/specimen/M+PLUS+1p) and
  [Zen Kaku Gothic New](https://fonts.google.com/specimen/Zen+Kaku+Gothic+New), SIL OFL 1.1
  (license files in `fonts/`, that is `shared/fonts/`).
- NieR:Automata belongs to Square Enix / PlatinumGames. This theme is not affiliated with or
  endorsed by Square Enix, PlatinumGames or Valve, and uses none of the game's assets.
