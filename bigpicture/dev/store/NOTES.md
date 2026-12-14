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
- Pages no device has opened yet can be fetched with the Deck's user agent
  (`store_shots.py fetch --ua "Mozilla/5.0 (X11; Linux x86_64; Valve Steam Gamepad [Steam Deck
  Stable]/default/<build>) ..." --width 854 --height 410 --lang english --lane store-bigpicture`):
  the server answers with the Big Picture site (`GamepadMode`, the gamepad sheets, the React
  pages). They are renamed `bpfetch-<page>-...` in `snapshots/web/`, so the desktop lane never
  takes them for its own.
- Captures with an account (owned games, wishlist) show its name, avatar and friends: they stay
  in `~/.cache/nier-store-dev/snapshots/web/session/` and are never committed or shared
  unmasked.

## Measured

| | Steam Deck (English) | Living-room TV (Steam stable, 4K) |
|---|---|---|
| user agent | `... Valve Steam Gamepad [Steam Deck Stable]/default/<build> ...` (`[Steam Deck Beta]` on beta) | `... Valve Steam Gamepad ...` |
| page target | the page itself (title = page title), no overlay | same |
| viewport | 854x410 CSS px at DPR 1.5 (stable, nothing else on screen; 854x386 on beta, 854x376 with other UI up) | 1500x697 CSS px at DPR 2.56 |
| layout | responsive (`max-width: 910px` matches): mobile layout | desktop layout plus the gamepad sheets |
| `<html>` (classic pages) | `responsive client GamepadMode BasicUI gpnav_active` | same |
| `<html>` (React pages) | `GamepadMode BasicUI responsive touch` | same |
| storepages injection | **yes** (stable): the same seven styles | **yes**: store-assets, store and the option files bound to storepages (7 styles) |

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

### What CSS Loader changes when it injects

CSS Loader does not inject the file as written (`css_inject.py` in the plugin):

- every `.name` and every `[class~="name"]` (also `*=`, `^=`, `|=`, double quotes only) whose
  name is an *older* value in `css_translations.json` becomes the client's latest hash. Some
  store names are old client names (`StoreSaleDiscountBox`, `StoreSalePriceWidgetContainer`,
  `SaleSectionCtn`, `WidgetHeaderCtn`, `AppVideoCtn`, `subtitle`, ...): written that way they
  stop matching on the store. The store source writes those as class attribute selectors with
  single quotes, which it leaves alone;
- every backslash is doubled, so a CSS escape (`content: "\25B8"`) shows as text. Write the
  character itself.

`store_assets.py --check` fails on a double-quoted class selector or a backslash in
`src/store/store.css`, and on a `.name` that the translations file maps (when the build finds
that file). Offline renders that inject the built file directly do not show this; mapping it
the same way first does.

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
- A page saved while the theme was loaded carries the theme's CSS as `cid:` stylesheets. To try
  new CSS on it, disable those sheets first (any sheet whose rules mention `--nier-`), or the
  old rules still win.
- Lazy React sections (the home page's personal calendar) are empty in a saved page unless they
  were scrolled into view before saving.

## Live checks

- 2026-12-14, Steam Deck (stable), theme main 5ff251c: no Steam blue or green left; rows, chips,
  the cart and the app page's blocks take the ink bar; capsules the paper gap and frame. Fixed
  after it: the player's control layer and the wide home banner were drawn as ink bars over their
  picture; the home calendar's capsules were faded by layer 2's charts rule; trailers played
  unprinted; focused classic buttons (`.btn_*`) are white with black text in Valve's sheet.
- 2026-12-14, living-room TV (stable, latam), the same build, 0 console errors: the same two ink
  bars over the player and the banner, the calendar faded, and the bundle discounts green: CSS
  Loader had rewritten the `[class~="..."]` selectors (above). Fixed with them. Also fixed: a
  focused calendar day swaps in a trailer or screenshot that played unprinted, and a bundle's
  purchase card (it holds its items' icons) took the picture frame instead of the ink bar.
  Left: the ProtonDB Badges plugin's badge over the app page (another plugin); one oversized
  first frame in the cart, gone on the next press (not the theme: its glitch only shifts).
- 2026-12-14, living-room TV, main 44d36cf (83ab264 + 9444224): player and banner framed, bundle
  cards the ink bar, every discount salmon, calendar media printed, 0 console errors. Fixed after
  it: a focused calendar day had no frame on screen (computed, but covered): Valve zooms its
  picture 5% on focus, past the day's edge; the zoom is now clipped to the day.
- 2026-12-14, TV (4K), main 5125cd9 (ae5cb01): the family page's open tab keeps its ink rule
  and the others the faint one at rest and as focus walks down the page; the focused tab the ink
  bar; one mark per step, 0 off-palette.
- 2026-12-14, TV (4K), main 46914f2 (7456d8a), the family management page: the "Me" chip,
  the role icons in ink (on focused tiles too), the avatars without shadow, the side menu's
  active item (ink bar focused, a 2px ink rule at rest, no blue); one mark per step down the
  tiles, 0 off-palette. Changed after it: the tabs all wore the same line, so the open one was
  unmarked once focus left the strip: a faint rule under the others, ink under the open one.
- 2026-12-14, Steam Deck (stable), main 9dd077c (5a39d5f): the signed-in recommendations'
  title is the client's title, the offline frames muted ink, the section headings unchanged;
  0 off-palette (the checks now count the mint and the salmon as the palette's).
- 2026-12-14, Steam Deck (stable), main e7cb739 (fa20006): the recommendations' pointer gone,
  the friends' online and in-game frames mint, about's dots mint squares. Changed after it:
  the signed-in title "Recommended for ..." (an h2.pageheader straight in the page_content,
  no page header) takes the client's title; the offline frames (Steam's dark grey) are the
  muted ink.
- 2026-12-14, Steam Deck (stable), main 742cef2 (17071d9, the third coverage set), 0
  off-palette, one mark per step: the labs' logo, headings and buttons at rest; the gift
  cards' title and mark; the recommendations' section headings (18px, not the title); about's
  marks, icons and illustrations. Changed after it: the recommendations' pointer touched the
  smaller heading's letters: none; the friends' avatars kept Steam's blue and green status
  frames: mint, as the client's friends list; about's "Online" and "Playing now" dots had
  been cleared: mint squares. Not seen: a labs experiment button focused (the pad walks the
  cards' column; offline it is the ink bar).
- 2026-12-14, TV (4K), main 8c25364 (9a7883c): the curators' heading reads "MENTORES
  RECOMENDADOS" (the bold word bold), hairline and More as before.
- 2026-12-14, TV (4K), main a1ef9ce (01aa3fb): the category's DLC section at full ink (its
  art does not show there: the gradient-and-picture rule clears it), its heading link focused
  cream on the ink bar (the pad still skips that link: given the class by script); the
  curators' heading with its hairline to More, More's label ink at rest, the ink bar focused.
  Changed after it: in Spanish the curators' bold word is the second ("MENTORES
  RECOMENDADOS") and the space before it was lost as well: the bold word has no box of its
  own now, so the heading's text is one flex item in every language.
- 2026-12-14, TV (4K), main 2e1f356 (93ee0df), recheck of the TV look: the report flag is the
  ink bar only; the right column's panels framed on all four sides; "DLC para tus juegos"
  with its hairline to "Ver todo"; the specials headings beside a subtitle with theirs, and
  its title as the category's. Changed after it: that heading link focused (the pad does not
  reach it there; given the focus by script) was ink on ink: a heading in a focused link, and
  the specials' event heading links, take the bar's cream; the DLC section was faded whole
  (its wrapper holds the hub's art and the section): only art layers with nothing in them are
  faded; art behind content is printed in the paper's hue and washed with paper.
- 2026-12-14, Steam Deck (stable), main 40b2d41 (0b3ce62, the second coverage set), 0
  off-palette, one mark per step: New Releases' and the curators' titles and headings, the
  Steam Deck hub's tables (the line). Changed after it: the curators' More button sat against
  the heading with the hairline after it: the button goes to the row's end. Its focus (ink bar
  and frame at once) was the report flag's case, fixed in 93ee0df. Kept: the Steam Deck hub's
  "Top Played Games" has no hairline: its row is as wide as its carousel and the title fills
  it. Not seen: the search filters' side panel: on the Deck the filters are inline and the ☰
  beside the count opens the content preferences, so the local menu rule is for other widths.
- 2026-12-14, TV (4K, scale 2.56, Spanish), main 8695492 (61bed62, before the coverage
  passes): home, the app page, the RPG category and the specials hub, 0 off-palette. Passed:
  the menu's guard, one heading style with its hairline, the tabs, the list rows, the calendar,
  the app's name and About This Game, the category's title and tabs, the queue's paper fade,
  the subtitles. Changed after it: the app page's report flag (a classic button holding its
  icon as a picture) was the ink bar and the frame at once: buttons take the ink bar only; the
  right column's panels lost their frame's sides to the column's clip: it clips with a margin;
  a hub's heading that is a link ("DLC para tus juegos", "Ver todo" beside it) had no hairline:
  it runs on after the link. The headings beside a subtitle and the specials title were
  already fixed in main (9ea9109, a8289bf). Kept: the sale pages' headings are smaller than
  the home's (18 and 24px): Steam's sizes per page, the same style.
- 2026-12-14, Steam Deck (stable), main 4e814da: Portal 2's soundtrack (app 323180), its
  "Downloadable Soundtrack" notice a strip with ink text (was crimson), the tag chips strips, 0
  off-palette, one mark per step.
- 2026-12-14, Steam Deck (stable), main ec9d594: Portal 2's DLC (app 104600) shows the
  features' icons printed in ink and one mark per step, but no "Downloadable Content" notice
  (it names no base game); the creator hub's Follow focused is the ink bar with cream text.
- 2026-12-14, Steam Deck (stable), main ed7b823 (a8289bf, the coverage pages), 0 off-palette
  and one mark per step on /specials/, /developer/valve and /points/shop: the specials title
  with the ghost copy, its headings and opaque subtitles; the creator header on paper with ink
  marks and Follow a strip with rules (the buy buttons' rest look); no black band. The DLC and
  the package (NieR, rated 17+) stopped at the age check (themed), so they were not seen.
  Changed after it: a sale heading with its subtitle beside it had no hairline (the heading is
  shrink-wrapped in that row): the hairline runs on after the subtitle. Kept: on the Deck's
  signed-in specials an event section is a "Recommended sale event" heading with the event's
  name under it, mixed case: the name is the card's title, as a game's name is.
- 2026-12-14, Steam Deck (stable), main 3c80770 (61bed62), 0 off-palette: one ring or ink
  bar at each step of the app page's walk (both columns) and of the home calendar. From the
  report button on, div#FeatureTarget_points-shop-items keeps .gpfocus and draws nothing (box
  shadow none, no background). The home calendar's root did not take .gpfocus in that walk.
- 2026-12-14, Steam Deck (stable), main ae21886 (f9438ec), 0 off-palette: the closed section
  tabs' faint ink rule (pixels 184,179,159, no grey) and the open tab's ink one following A;
  the hairlines to the row's end (home and category); About This Game framed while the d-pad
  scrolls it. The accessibility features' rows, opened by script (the pad cannot reach the
  <details>: the Features panel is one focus stop, Steam's navigation), are strip bars. Changed
  after it: a second frame in the app page's right column. The page's older navigation marks a
  React section's root (div#FeatureTarget_..., data-react-nav-root, no class of its own) .gpfocus
  when the focus leaves it for one of the page's own controls (the report button) and never
  takes it back; the roots are left out of the focus rules (the home calendar's too). Kept: the
  "Includes 2 Achievement Sets" label stays an ink label, as IN LIBRARY and Early Access are
  (status labels on Steam's solid accent; a 16px label, not a bar).
- 2026-12-14, Steam Deck (stable), main 8e35cd2 (the design pass, ddbad4d), 0 off-palette on
  home, Portal 2 and the RPG category, never two ink bars at once (none at load): the menu's
  guard, the headings' one style, the home list tabs' rules, the hub title and the app's name
  with the ghost copy, the discovery queue on paper. Changed after it:
  - the closed section tabs' rule was still Steam's grey: Steam's browser drops a relative
    colour from currentColor (`rgb(from currentColor ...)`), so the fallback drew the grey.
    The rule is now the tab's own underline (its ::after, filled with --SaleTabActiveColor on
    the open tab only, transparent on the others) with a faint ink layer over it on every tab.
  - the hairline only on two headings: the others were shrink-wrapped (a grid's first column,
    a flex row's first item, the calendar's column); they span their row now.
  - the focused About This Game was one ink block 1326px tall with cream text (the d-pad
    scrolls it and keeps the focus): it is framed as pictures are.
- 2026-12-14, Steam Deck (stable), main ae6108a (ffc285f), 0 off-palette on home, Portal 2 and the
  RPG category: the calendar day framed all round (its link a block, one box), on the first day
  and one further right; the bundle card's salmon chip; the ink line over "About This Game";
  the full trailer's label cream on black; the open tab's rule follows a tab opened with A.
  Changed after it: the closed tabs' rule was Steam's light grey (a hashed rule sets it); it is
  now ink at a fifth, derived from that grey by a relative colour (the open tab's ink stays
  whole). Not drawn on the Deck (see the next look).
- 2026-12-14, Steam Deck (stable), main d2bab1d (the batched look: home, Portal 2, wishlist, the
  RPG category), 0 theme console errors: every deal discount and "Up to" a salmon chip; capsule,
  banner and player frames; calendar media printed; the achievements, Early Access and demo
  chips; the open tab's rule and the focused tab. Fixed after it:
  - the calendar day's frame, still two ticks at its left corners. Valve focuses the day's
    link, an inline `a` around a block picture, so the frame went round the two empty bits of
    line before and after it (the zoom was not the cause). Plain Focusable links that wrap a
    block picture are blocks now; two more on the app page (recommendation, creator avatar).
  - a focused purchase card turned its discount cream; it keeps the salmon chip, as rows do.
  - "About This Game" and the other gamepad headings: Valve's rule over them from
    `--section-divider` (Steam blue), now the theme's line.
  - the category page's trailer label ("Trailer Preview | Dota 2") was ink, unreadable on the
    full trailer Steam swaps in once the focus moves (black until it plays): cream with a halo,
    as the app page's player. The black box is Steam's player.
  A focused wishlist row takes the picture frame (it holds the capsule), not the ink bar: as
  meant; the Early Access label and the chips inside stay readable.
- 2026-12-14, Steam Deck (stable), main 7ad3843 (with the CSS Loader fix): bundle discounts
  salmon, banner and player framed, calendar whole. Fixed after it: the Discounts & Events deal
  discounts (React price block, no readable class) had no chip; the player's title and time were
  ink on the film.

## Offline scan

Every saved page (Deck 854x410, TV 1500x697: home, app pages owned and not, search, cart, tag,
age gate, wishlist) rendered with the built CSS, mapped as CSS Loader maps it, and every visible
element checked for colours off the NieR palette (saturated and far from every token) and text
under 2.6:1 against the first solid background behind it. Without the theme it lists Steam's
green chips, blue review texts and pink capsule labels; with it, 2026-12-14, it found three:
the Deck's "Includes 2 Achievement Sets" (cream text, its ink bar emptied by the gamepad
sheet), the wishlist's "Early Access" chip (Steam blue) and the franchise notice (cream on its
art: a false positive, the art is a sibling). A look at each page found two more: the tag
page's section subtitle (Steam's half opacity) and its tabs: the open one was unmarked, since
Steam marks it only by its colour (the container's `--SaleTabActiveColor`, allowed by the
package check's `STEAM_VARS`). That colour, remapped to ink, now draws a rule under each tab.

## Design pass (2026-12-14)

A critique of the Big Picture store against the client theme, from the Deck's and the TV's
saved pages. What held up: the paper, the sepia art, the salmon chips, the list rows' bar and
pod, the picture frames. What did not feel like NieR or broke the pad's reading, ranked:

1. Two focus marks. The home lists' first row kept Steam's desktop `.focus` (the previewed
   row) and with it the ink bar and pod, while the pad's focus was elsewhere; the open home
   list tab was the ink bar too. `.focus` counts only off the pad now (layer 2), and the home
   tabs are marked like the section tabs (an ink rule under the open one).
2. Section headings in four styles (sentence case at 600, caps at 0.14em, 18px medium, 26px
   bold). They take the client's group heading: a small ink square, caps, regular weight,
   wide tracking, and a hairline to the end of the row where the heading spans it.
3. Page titles without the client's title: a hub's title (`ContentHubTitle`) and the app's
   name in its summary (12px bold) take its colour, weight, tracking and ghost copy.
4. The discovery queue's text was ink on its screenshots (Steam's purple gradient under it is
   dropped): a paper gradient in its place.
5. Faint Steam-blue tints that the palette scan did not count (alpha 8-12%): the home
   capsules' tags, the home list tabs, the accessibility features' rows. Strip chips and bars.
6. The client's guard (its rule and hanging blocks) under the store's menu bar, in the 8px
   below its buttons, as under Big Picture's top bar.

Left: the gamepad app page's own section headings (REVIEWS, FEATURES ...) have no readable
hook (hashed spans at varied depths); they are caps with a rule already. Capsule "LIVE"
labels are faint on bright art. The recommendation carousels' tag lines are loose.

## Coverage (2026-12-14)

Pages first seen in Big Picture, fetched once each with the Deck's user agent (8 loads) and
themed offline:

- `/specials/` (a React content hub): its title (an h1 in the sale background) takes the
  client's title; the event capsule sections' headings (links) the group heading; the section
  subtitles are soft ink.
- `sub/339705`, `bundle/87489` (classic pages): Add to Cart was the ink bar at rest, beside the
  focused item row (two marks): a strip with the NieR rules at rest, the ink bar when focused.
- `app/580600` (a DLC; the React app page): the "Downloadable Content" notice was purple
  (`--color-purple-7`): purple is remapped as blue, and a notice filled with step 7 is a strip.
  The features' icons (white PNGs) are printed in ink.
- `developer/valve` (a creator hub): a black background group under a picture Steam never set
  (`url("undefined")`) is the paper; the header art, black under the name and the follow
  controls, has a paper fade under them; its social marks are ink; Follow is a strip.
- `charts/topselling/global` (React): fine.
- `points/shop`: fine (the nav tab inked in the snapshot is the focus at load).
- `sale/thegameawards2026`: the hero, the tabs and the custom headings fine; the deferred
  sections below did not load in the snapshot.

A second set, the same way (7 loads), with Portal 2's soundtrack (app 323180) as a DLC that
names its base game and is not behind the age check:

- `app/323180`: its "Downloadable Soundtrack" notice is crimson-7: each kind of item has its
  hue, so the notice rule takes step 7 of any hue as a strip.
- `explore/new`, `curators` (classic pages): the page header (`h2.pageheader`) takes the
  client's title, in caps; New Releases' bucket and list headings and the curators' section
  heading take the group heading (the curators' bold first word keeps its space).
- `search/?...` with its filters open (the page's local menu, a side panel): the clear
  backgrounds let the results show through it: paper with an ink rule on its edge, the page
  under it washed with paper.
- `steamdeck`: the spec tables' faint white rules are the line. The hero video and the
  marketing art are Valve's.
- `genre/Free to Play`: fine (the trailer's poster did not load offline).
- `news`: fine, but for the "See all upcoming" count badge, a slate box Steam paints by hashed
  classes only (left as is). Sign In there is dimmed because it is disabled when signed out.

A third set (6 loads): `digitalgiftcards`, `labs`, `recommended`, `vr`, `about`, and
`explore` (signed out it lands on the login page, left alone):

- `h2.pageheader` is a page title only in a page header (`.page_header_ctn`): the
  recommendations page sets it on its sections, which take the group heading (18px).
- gift cards: the title takes the client's title, the white Steam mark above it is ink.
- labs: the headings (h1s) take the group heading; the experiments' buttons, floating on a
  black shadow, are strips at rest; the blue Steam Labs logo is ink.
- recommendations: the highlight's blue pointer up to its heading is the line.
- about: the white Steam and Steamworks marks and the platform icons are ink, the navy
  illustrations printed as the store's other art.
- vr: fine (a genre-like hub; the trailer's poster did not load offline).

The family management page (`/account/familymanagement/`, opened from Settings › Family),
from the TV's coverage capture (signed in, kept local; no fetch): its classes are hashed, so
the members' tiles go by place under `#FeatureTarget_family-management` (the row holding an
avatar). The "Me" badge (Steam green) is the client's paper-light chip, the role icon's white
paths the row's ink, the avatars lose Steam's black shadow. The account pages' side menu
marked the active item with a 2px Steam-blue bar (a pseudo-element, missed by the scan): ink.
Its tabs mark the open one as the store's section tabs do (an ink rule; the others faint).
Not seen: Steam's yellow-bordered tile badge (`.G57tn4BJPXw- .AlTotQVWTmI-` on 2026-12-14,
likely a pending invite), absent from the capture.

Not seen in Big Picture: the login page (it needs a signed-out session, and the session
profile stays signed in), the discovery queue's landing (signed in only).

## Open

- The ProtonDB plugin's badge floats over the app page: another plugin's, left alone.
- The d-pad traces on the TV moved only partly (the probe opened a new virtual pad for each
  press); a trace with one pad held open would confirm every focus state live.
- Not seen live yet: the bundle and sub pages' Add to Cart (the same rule as Follow, seen),
  the charts and sale pages, Steam's 5% zoom on a focused day (not seen to fire), the app
  page's recommendation and creator links framed. (The section subtitles, a tag page's too,
  were seen on the specials hub: soft ink, opaque.)
