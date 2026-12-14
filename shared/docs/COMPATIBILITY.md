# Plugin compatibility

These rules are in the Big Picture theme (NieR-Automata). The desktop theme does not run Decky
plugins.

The theme restyles a few popular Decky plugins so they read as part of the NieR menus:
paper, ink and squares, no Steam blue. Everything is done from the theme's own CSS; the
plugins' files are never touched, and turning the theme off in CSS Loader gives each
plugin its original look back.

Steam's own controls that a plugin uses (quick access rows, toggles, dropdowns, buttons,
dialogs, context menus, toasts) follow the theme everywhere, so most plugins look at home
without any special rule. The plugins below draw parts of their UI by themselves; those
parts have dedicated rules.

| Plugin | Version checked | Rules |
| --- | --- | --- |
| [ProtonDB Badges](https://github.com/bschelst/protondb-decky) | 1.3.4 | `bigpicture/dev/src/gamepage.css`, `bigpicture/dev/src/library.css`, `bigpicture/dev/src/plugins.css` |
| [EmuDecky](https://github.com/EmuDeck/EmuDecky) (official EmuDeck plugin) | 1.0.2-1 | `bigpicture/dev/src/plugins.css` |

Both are in the Decky store (Decky menu › store icon).

## ProtonDB Badges

| Surface | How it looks with the theme |
| --- | --- |
| Tier badge, analysis button and report button over the game page art | A cut-out of the page: paper with the grid and backdrop lines lined up with the screen, ink text and icons, an ink hairline; focus turns them into an ink block with cream text (and the glitch, if enabled). They sit just below the top guard. |
| Tier dot on library capsules | A 22px square paper chip with the page grid and an ink atom; red for "borked", muted ink when unknown. Steam's controller / Steam Deck icons and the family "N copies" chip beside it get the same chip. |
| Analysis dialog (chart button) | Theme dialog; the plugin's light-on-dark text, blue tab rule and chart colours are mapped to ink, soft ink and the theme's red. |
| Settings in quick access | Standard theme rows and toggles. |
| Badge on the Steam store page | Left as the plugin draws it: the theme styles the store pages (its `storepages` tab) but has no rule for the badge. |

## EmuDecky

These rules were written from the plugin's source and are not checked live yet.

| Surface | How it looks with the theme |
| --- | --- |
| Quick access panel (Hotkeys, Quick Settings, Aspect Ratios) | Standard theme rows, toggles and dropdown; the current aspect ratios are ink lines aligned with the rows. |
| "Open Cheatsheet" menu | Theme context menu. |
| Cheat sheet pages (per system: Controls / Hotkeys / Expert) | The sheet is printed in ink straight onto the page, like the theme's controller drawings: the navy background disappears, the Steam Deck outline and the labels stay. The tab buttons are theme buttons. |
| CloudSync toasts | Theme toast; the blue Steam Deck logo becomes an ink mark. |

## Reporting a plugin

If a plugin shows Steam blue, white-on-paper text or rounded corners with the theme on,
open an issue with the plugin's name and version and a screenshot.
