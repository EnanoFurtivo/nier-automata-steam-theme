# Publishing to the CSS Loader store (DeckThemes)

CSS Loader's store is [deckthemes.com](https://deckthemes.com). This repo has two themes, each
submitted on its own:

| `--theme` | Folder | Store name | Target | Store branch |
|---|---|---|---|---|
| `bigpicture` | `bigpicture/` | NieR-Automata (shown as NieR:Automata) | System-Wide | `store-bigpicture` |
| `desktop` | `desktop/` | NieR-Automata Desktop (shown as NieR:Automata Desktop) | Desktop | `store-desktop` |

Every requirement, with its source and the evidence, is in [COMPLIANCE.md](COMPLIANCE.md)
(audited for the Big Picture theme). In short: unpacked theme and zip ≤ 10 MiB each (both
themes are ~5 MiB: fonts are WOFF2), manifest 9 with a single valid target, every injected
file exists and is CSS, custom properties prefixed `--nier-` (or Steam's own), the keyboard
styling of the System-Wide theme behind a checkbox, 1-5 JPG/PNG images ≤ 1 MiB each, no game
assets. Nothing here is submitted automatically: you submit with your own account.

Both themes have their store images and store texts (below). Still open: the Steam beta
channel (COMPLIANCE.md row 4). The themes reach Steam's classes through CSS Loader's name
translations, so they work on a beta build once CSS Loader has translations for it.

## Known gaps (store pages inside the client)

- **Desktop, cart with items:** not verified. No saved cart-line markup exists (every saved
  cart is empty), and the test policy forbids adding items to an account's cart. The cart's
  empty state, totals and buttons are themed and checked.

## Building the package

From the repo root:

```sh
python3 bigpicture/dev/build.py                    # after changing bigpicture/dev/src/
python3 shared/dev/package.py --theme bigpicture   # checks everything, writes dist/bigpicture/
python3 shared/dev/package.py --theme desktop --check   # checks only, writes nothing
```

It writes `dist/<theme>/<name>-<version>.zip` with the theme at the root of the zip
(`theme.json`, `css/`, `fonts/`, `art/`, `LICENSE`, `NOTICE.txt`; the symlinked `fonts/`, `art/`
and `LICENSE` go in as real files) and, for a theme with store images, `dist/<theme>/imagenes/`
numbered in upload order. Git ignores `dist/`. On any problem it exits 1 and says what.

## Submitting (Git method, with the store branch)

The store clones the repo when you submit and takes one folder. Each theme has its own
branch whose root is exactly that theme's package (the same files as the zip, no `dev/`, no
tests, no `config_USER.json`). `shared/dev/store_branch.py` builds it with git plumbing: it
never touches your working tree or current branch, and each store commit's only parent is the
previous commit of that store branch.

1. With everything committed (the script refuses otherwise):

   ```sh
   python3 -m unittest discover -s shared/tests -t .
   python3 shared/dev/store_branch.py --theme bigpicture --version v1.1.0   # first time: no --version
   ```

   `--version` writes the version into the theme's `theme.json` and commits it ("Versión
   v1.1.0"); it must be greater than the current one (the store rejects an update with the
   same version). Then it runs the package checks, updates `store-bigpicture` ("Tienda:
   v1.1.0") and prints the three values to paste. `--dry-run` lists what would go in and
   changes nothing.
2. `python3 -m shared.dev.tools.privacy_check` must say `limpio`. Then push the branch:
   `git push origin store-bigpicture`.
3. On [deckthemes.com/submit](https://deckthemes.com/submit) (account through Discord) pick
   **CSS Loader** and **Git**, and paste:
   - **Repo URL:** `https://github.com/EnanoFurtivo/nier-automata-steam-theme`
   - **Commit ID:** the SHA the script printed (without it the store would use `main`)
   - **Subfolder:** empty
4. Metadata: **Theme Target** `Use JSON Value`; **Images**: the ones in
   `dist/<theme>/imagenes/`, in order (the first is the cover); **Description**: always paste
   that theme's text from the sections below (left empty, the store replaces the long one with
   `theme.json`'s short one).
5. Read the terms, wait the 10 seconds, tick the box and submit. The submission waits for
   manual review (updates too); up to 2 can be pending, and resubmitting the same name
   replaces the pending one.

The **Zip** method works too: same steps, uploading `dist/<theme>/<name>-<version>.zip`
instead of the three values. Store help: its [Discord](https://discord.gg/HsU72Kfnpf).

## Store texts (Big Picture theme)

**Display name:** NieR:Automata (`display_name`; the folder stays `NieR-Automata`).

**Target:** System-Wide.

**Description** (the store accepts up to 1000 characters; this one has 984):

```
Paper, ink and squares: Steam's game mode dressed as the NieR:Automata menus.

Beige paper with a fine grid, dark ink, option bars with a solid square, the focused option inverted with the NieR cursor, dotted borders, ghosted titles and a short glitch as you move. Covers the main menu, Quick Access (Decky included), home, library, game pages, settings, on-screen keyboard, search, context menus, dialogs and notifications. Steam store pages included. Adapted to the Steam Deck's screen.

Options: background pattern, focus glitch, grid (off / soft / strong), artwork (original / sepia / NieR palette), menu icons (squares or Steam's), on-screen keyboard on/off, typeface (M PLUS 1p / Zen Kaku Gothic / Motiva Sans) and an HDR adjustment.

Unofficial fan theme. NieR:Automata belongs to Square Enix; this theme is not affiliated with them and uses no game assets. Fonts: M PLUS 1p and Zen Kaku Gothic New (SIL OFL 1.1). Source (MIT): github.com/EnanoFurtivo/nier-automata-steam-theme
```

**Images** (in this order): main menu, home, library, quick access and the Carátulas option
comparison.

## Store texts (desktop theme)

**Display name:** NieR:Automata Desktop (`display_name`; the folder stays `NieR-Automata Desktop`).

**Target:** Desktop.

**Description** (the store accepts up to 1000 characters; this one has 878):

```
Paper, ink and squares: the Steam desktop client dressed as the NieR:Automata menus.

Beige paper with a fine grid and the backdrop's long diagonals and arcs, dark ink, translucent option bars, the hovered or selected item as a solid ink bar with the NieR cursor, headings that run on as a hairline and a short glitch as you move. Covers the library, game pages, friends and chat, menus, dialogs, Settings and the store pages the client shows.

Options: focus glitch, grid (off / soft / strong), artwork (original / sepia / NieR palette) and typeface (M PLUS 1p / Zen Kaku Gothic / Motiva Sans).

Unofficial fan theme. NieR:Automata belongs to Square Enix; this theme is not affiliated with or endorsed by Square Enix, PlatinumGames or Valve; no game assets. Fonts: M PLUS 1p and Zen Kaku Gothic New (SIL OFL 1.1). Source (MIT): github.com/EnanoFurtivo/nier-automata-steam-theme
```

**Images** (in this order): library home, a game page, a context menu, Settings and the
Carátulas option comparison, from `screenshots/desktop/`.
