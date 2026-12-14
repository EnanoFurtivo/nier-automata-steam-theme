# Desktop theme live tests

Live tests for **NieR-Automata Desktop**, the desktop Steam client theme in `desktop/`. They sit
next to the Big Picture suite (`shared/tests/live/`) and reuse its `base.py` and `contract.py`.
Commands run from the repository root.

## Offline

```sh
python3 -m unittest shared.tests.test_desktop_glitch_rules
```

The offline check reads the built CSS (`desktop/css/`) with `glitch_rules.py` and checks where
the glitch runs:

- the tear never runs on the element that holds `:hover`, which would move its hit area and make
  the hover flicker;
- it never runs on the mouse alone: keyboard selection starts it too.

Findings already reported to the theme's author are listed in `KNOWN`, so the check fails only on
new ones.

## Live

The live suite drives the running desktop client through its CEF debugger (`127.0.0.1:8080`;
override with `NIER_CDP=host:port`).

It is skipped unless `NIER_LIVE=1`. It is also skipped where Steam runs only Big Picture (no
desktop main window), and where the theme is not installed. It fails at once if the theme is
installed but turned off in CSS Loader.

```sh
NIER_LIVE=1 python3 -m unittest discover -s shared/tests/live/desktop -t . -v
NIER_LIVE=1 python3 -m unittest shared.tests.live.desktop.test_theme_menus -v   # one surface
```

Every surface test calls `DesktopCase.check_surface()` (`contract.py`). It takes a scale-1
screenshot into `.shots/live/<date>/desktop/` (gitignored; avatars become ink squares),
then asserts the theme's contract on what is visible:

- no Steam blue, by computed style (background, text, border, shadow, SVG paint, native control
  accents) and by pixel;
- the NieR typeface on every text;
- paper on screen, and the Cuadrícula grid while that option is on;
- contrast: no text lost on its background, and secondary text at least as readable as
  `--nier-ink-soft`;
- no icon or text left in Steam's greys or white;
- no unwanted outline;
- no label cut vertically.

Hover and keyboard checks add:

- the focus bar: ink background, cream text;
- the glitch on a child of the row (or its `::before`), never on the row itself, both on hover
  and on keyboard selection;
- the glitch rules Steam actually loaded in each window.

| File | Windows |
|---|---|
| `test_theme_main.py` | main window: shell, top nav, library home and game list, game page |
| `test_theme_friends.py` | friends list, chat |
| `test_theme_menus.py` | title-bar menus, Supernav, account and notification menus, game context menu |
| `test_theme_dialogs.py` | Settings and game Properties |
| `test_theme_store.py` | store web view (store.steampowered.com) |
| `test_theme_glitch.py` | glitch keyframes, timing, and the option turned off |

`driver.py` finds the windows by what they are, never by their translated titles, and drives
the mouse and keyboard through CDP.

Rules the suite keeps:

- Options change only through CSS Loader's API, and are restored.
- Every window the suite opens is closed again, and the main window returns to its route.
- Nothing is typed into a chat or sent.
- No menu item or setting is activated.
