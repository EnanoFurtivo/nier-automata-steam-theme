# Store pages in Big Picture: notes

How the Steam store (store.steampowered.com) looks and behaves when Big Picture or gaming mode
opens it, and how `css/store/` themes it. Facts marked **measured** come from probes on a real
client; the rest is read from code.

## Method

- Steam rate-limits the house's public IP after a few minutes of crawling. Each page is fetched
  **once** as MHTML (through `desktop/dev/store/store_shots.py`, the only tool that talks to
  Steam, with its shared budget: one navigation at a time, at least 15 s apart, at most 40 an
  hour) and the CSS is iterated offline on those snapshots, network off.
- Big Picture snapshots must be captured **in Big Picture**: the server answers the gamepad
  user agent with other stylesheets (below), so desktop-UA snapshots do not show this site.
- Captures with an account (owned games, wishlist) show its name, avatar and friends: they stay
  in `~/.cache/nier-store-dev/snapshots/web/session/` and are never committed or shared
  unmasked.

## Measured

| | Steam Deck (Steam beta, English) | Living-room TV (Steam stable, 4K) |
|---|---|---|
| user agent | `... Valve Steam Gamepad [Steam Deck Beta]/default/<build> ...` | `... Valve Steam Gamepad ...` |
| page target | the page itself (title = page title), no overlay | same |
| viewport | 854x386 CSS px at DPR 1.5 | 1500x697 CSS px at DPR 2.56 |
| layout | responsive (`max-width: 910px` matches): mobile layout | desktop layout plus the gamepad sheets |
| `<html>` (classic pages) | `responsive client GamepadMode BasicUI gpnav_active` | same |
| `<html>` (React pages) | `GamepadMode BasicUI responsive touch` | same |
| storepages injection | (its CSS Loader copy predated the tab) | **yes**: store-assets, store and the option files bound to storepages |

- **Other stylesheets.** With the gamepad UA the server adds `store_gamepad.css`,
  `shared_gamepad.css`, `home_gamepad.css` / `search_gamepad.css` / `game_gamepad.css` and
  `shared_responsive.css`. The app page in Big Picture is a React page of its own (feature
  targets `summary-bar-top`, `purchase-options`, `interest-buttons`, `recommendation-reasons`,
  `franchise-notice`, `appreviews`...), not the desktop app page.
- **Big Picture keeps its frame**: its header with the URL bar above the page and its help strip
  below. Those belong to the `bigpicture` tab, not to `storepages`.
- **Focus is a class.** Valve's web nav (`FocusNavController`, `legacyWebFocusNavController`)
  moves it with the d-pad and marks the focused element `.gpfocus`, its ancestors
  `.gpfocuswithin`; React items also carry `.Focusable`. `document.activeElement` follows.
  No `:hover` ever matches. Valve's own marks: white faces with black text (pills, buttons,
  menus), light frames (capsules, the search field) and, on React pages, a ring: an empty div
  the nav script moves over the focused element (inline `left/top/width/height`).
- **Palettes are variables.** The gamepad sheets paint with `--gpStore*Grey`,
  `--gpSystem*Grey`, `--gpBackground-*`, `--gpColor-*`, `--gpShadow-*`,
  `--gpGradient-StoreBackground` and `--gpCorner-*`. The newer React components use a
  Radix-style design palette: `--color-<hue>-1..12` (blue is the root accent, greyneutral the
  dull tone, storegreen the buy colour), `--color-accent-*` / `--color-dull-*` pointing at a hue
  by `data-accent-color` / `data-dull-color`, and `--color-text-{body,green,yellow,red}-*`.
  Chips and labels pass them inline (`style="--background: var(--color-blue-5)"`).
- **Fixed colours remain** in hashed classes (Steam blue `#1a9fff` / `#199fff`, green
  `#59bf40`): the Deck "verified" tick, the reasons' ticks, the DLC "RECOMENDADOS" label. Hashes
  change with every deploy, so these are matched by stable feature targets or by the SVG's path.
- **Type**: Motiva Sans, 12-16px body; on the TV 13px at DPR 2.56 reads fine from the sofa.

## How `css/store/` is built

Injected on `storepages` (`~https://store.steampowered.com~`), in this order:

1. `generated/store-assets.css`, made by `store_assets.py` from `dev/src/base.css`: the six
   fonts as Latin-subset WOFF2 data URLs, base.css's tokens (without the controller filters and
   the deco), the `--nier-dpx` resolution rules, the glitch / blink keyframes and the deco as an
   inline SVG. A web page cannot load `/themes_custom/...`, so `base.css` and `controls.css` are
   not injected here. `store_assets.py --check` fails when the file is stale.
2. `store.css`, three layers:
   1. base: the font, scrollbars, selection;
   2. the web site, a copy of the desktop theme's `desktop/dev/src/store/store.css` (the commit
      is in the header) with every `:hover` state written `:is(:hover, .gpfocus)`;
   3. gamepad: the `--gp*` and `--color-*` palettes remapped to the NieR tokens, the d-pad focus
      drawn the Big Picture way (rows: the ink bar with its rules and the pod cursor; buttons,
      menus, chips: the ink bar with cream text; anything holding a picture: a paper gap and an
      ink frame, as the library's covers), Valve's focus marks off, and the fixed colours above.
3. The option files bound to storepages (pattern, glitch, scanlines, art, font, hdr).

When the desktop store CSS changes, re-copy layer 2 from it (same transform) and update the
commit in the header.

## Offline rendering: what snapshots can and cannot show

- They show the page at any viewport with any CSS, with no request to Steam. Live captures keep
  the classes Steam's scripts had set (`responsive`, `GamepadMode`, `.gpfocus`), so the layout
  is the device's.
- Scripts do not run: no carousels, no video, no hydrated state. Some React buttons match
  `:disabled` in the saved page (wishlist, follow, ignore) and render at Valve's 35% opacity.
- **The animation clock does not run**: an animation or transition stays on its first frame.
  Offline shots must force `animation-duration: 0s; transition: none`, or the glitch's first
  cut hides half of every focused element.
- Blocking URLs breaks loading styles from the archive: emulate the network offline instead.

## Open

- The ProtonDB plugin's badge floats over the app page: another plugin's, left alone.
- The d-pad traces on the TV moved only partly (the probe opened a new virtual pad for each
  press); a trace with one pad held open would confirm every focus state live.
- Steam Deck captures of the app page and the wishlist.
