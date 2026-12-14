# Development

How the repository is laid out, built, checked and merged. To send a change, start with
[CONTRIBUTING.md](../../CONTRIBUTING.md): it is the short path, and this page has the details.
Maintainers merge pull requests into `main`, work on the area branches and promote the beta
branches.

## Layout

| Folder | What |
|---|---|
| `bigpicture/` | Theme **NieR-Automata** (game mode / Big Picture, target System-Wide) |
| `desktop/` | Theme **NieR-Automata Desktop** (desktop client, target Desktop) |
| `shared/` | Build engine and tools (`dev/`), tests, docs, the canonical `fonts/` and `art/` |
| `audio/` | Audio Loader pack templates (never audio files) |

Each theme folder works on its own as a CSS Loader theme: `fonts/`, `art/` and `LICENSE` in it
are committed symlinks to `shared/fonts`, `shared/art` and the root `LICENSE`. Its `css/` is
generated from its `dev/src/`; never edit `css/` by hand.

## Commands (from the repo root)

```sh
python3 bigpicture/dev/build.py                          # or desktop/dev/build.py
python3 -m unittest discover -s shared/tests -t .        # offline tests (live ones skip)
python3 -m shared.dev.tools.privacy_check                # must say "limpio"
python3 shared/dev/package.py --theme bigpicture --check # or --theme desktop; without --check writes dist/<theme>/
python3 shared/dev/area_check.py AREA origin/main        # the branch changes only AREA's paths
python3 shared/dev/link_theme.py --theme desktop         # once: ~/homebrew/themes/<name> -> the theme folder
```

They need Python 3 (CI uses 3.13) and Pillow, which the offline tests import; everything else
is the standard library (the live tests' virtual pad also needs python-evdev).

The builds read `css_translations.json` from `~/homebrew/themes/` (CSS Loader's copy), or
`NIER_TRANSLATIONS=<path>`. Live tests and tools talk to Steam's CEF debugger at
`NIER_CDP=host:port` (default `127.0.0.1:8080`); for Steam on another machine:
`ssh -L 18080:localhost:8080 <host>` and `NIER_CDP=127.0.0.1:18080`.

### Class names and translations

The sources, and the generated `css/`, use CSS Loader's readable class names (`module_Class`:
`mainmenu_Item`, `gamepaddialog_Field`, ...), never Steam's hashes, so the themes survive Steam
updates: CSS Loader rewrites each name to Steam's current hashed class when it injects the CSS,
from its `css_translations.json`, a copy of DeckThemes' `stable.json` (`beta.json` while the
Steam beta is active). The builds check every name against that file and exit 1 on a name it
does not list; the Big Picture build also adds the previous hash as a fallback for the names in
`bigpicture/dev/prev_hash_needed.txt` (see `shared/dev/build.py`).

CSS Loader's copy can lag behind DeckThemes'. Without CSS Loader, or to build with what CI uses:

```sh
curl -fsSL -o /tmp/stable.json https://api.deckthemes.com/stable.json
NIER_TRANSLATIONS=/tmp/stable.json python3 bigpicture/dev/build.py    # or desktop/dev/build.py
```

## Pull requests

Outside contributors open pull requests against `main`, from a fork or a feature branch
(CONTRIBUTING.md); a fix that only the Steam beta client needs goes to its beta branch (Beta
lane, below). A pull request may touch several areas (the table under "Area branches").
`.github/CODEOWNERS` asks for a review by area with the same paths as `area_check.py`
(`shared/tests/test_codeowners.py` keeps them in sync). Maintainers merge pull requests.

`.github/workflows/pr.yml` runs on pull requests to `main`, to the area branches and to the beta
branches, with the `pull_request` event (a read-only token, no secrets; nothing is pushed and no
label is set), on the pull request merged into its base branch:

- **to `main`:** a notice and a summary line with the areas it touches
  (`git diff --name-only origin/main...HEAD | python shared/dev/area_check.py --owners`), then
  combine.yml's checks: the privacy check, the offline tests, both package checks and a rebuild
  of both themes with `stable.json`. A mismatching `css/` file fails if one of the touched areas
  owns it and is a warning otherwise; class names missing from `stable.json` fail if a touched
  area builds part of that theme.
- **to an area branch** (rare): the same, plus `area_check.py <base> origin/main`, and the
  checks run after a local merge into `main`, as combine.yml does after the merge. `area_check`
  compares with `origin/main`, not with the base branch: it lists `git diff BASE...HEAD`, and
  the area branches trail `main`, so against its base branch a pull request started from `main`
  would be charged with every commit of `main` that the area branch has not merged yet.
- **to a beta branch:** beta.yml's checks for a push to that branch (Beta lane), before the
  merge. A beta branch never goes into `main` through `combine.yml`, so there is no merge into
  `main` here.

Every check runs even if an earlier one failed (those after the merge need the merge), so one
push reports all of them. `shared/tests/test_pr_workflow.py` keeps pr.yml's branch list equal to
`main` plus combine.yml's area branches and beta.yml's beta branches, and checks that the
workflow stays read-only.

## Area branches (the maintainers' lane)

Until the themes are published, the maintainers also work on one long-lived branch per area,
pushed directly and merged into `main` by `combine.yml`. Contributors don't use them (pull
requests go to `main`, above), and the maintainers keep them in sync with `main`.
`area_check.py --owners` prints the area that owns each path read on stdin. Each branch owns one
area:

| Branch | Owns |
|---|---|
| `bigpicture` | `bigpicture/**`, except its store and deck paths (`theme.json` included) |
| `desktop` | `desktop/**`, except its store paths (`theme.json` included) |
| `storepages-bigpicture` | `bigpicture/dev/src/store/**`, `bigpicture/css/store/**`, `bigpicture/dev/store/**` |
| `storepages-desktop` | `desktop/dev/src/store/**`, `desktop/css/store/**`, `desktop/dev/store/**` |
| `deck` | `bigpicture/dev/src/deck/**`, `bigpicture/css/deck/**`, `bigpicture/dev/deck/**` |
| `audio` | `audio/**` |
| `shared` | `shared/**` and everything outside the folders above: `README.md`, `LICENSE`, `.gitignore`, `.github/**`, `screenshots/`, ... |

Only three things change `main`: merged pull requests, `combine.yml`, and a maintainer
promoting a beta branch (below). A push to an area branch runs `.github/workflows/combine.yml`,
which:

1. fails if the branch changed paths outside its area (`shared/dev/area_check.py`:
   `git diff --name-only --no-renames origin/main...HEAD`);
2. merges it into `main` with `--no-ff` as `github-actions[bot]`;
3. on the merged tree runs the privacy check (generic patterns only: CI has no denylist), the
   offline tests that need neither Steam nor `css_translations.json`, the package checks of
   both themes (10 MiB limits included), and a rebuild of both themes with DeckThemes'
   `stable.json` (a mismatching output file fails only the branch that owns it);
4. pushes `main`.

If any step fails, `main` is not touched and the run fails. Runs go one at a time and none is
cancelled. A manual run (Actions → Combine areas into main → Run workflow) re-merges a branch.

To get everyone else's changes, merge `main` into your area branch:

```sh
git fetch origin
git merge origin/main      # on your area branch
```

On the area branches, a change that crosses areas goes in pieces, one per owning branch (for
example an engine change on `shared` whose regenerated CSS then lands on `bigpicture` and
`desktop`); a pull request to `main` carries all of it at once. The workflow that runs is the
copy in the pushed branch, so keep area branches merged with `origin/main`.

Before every push or pull request, locally, still mandatory: rebuild the theme you touched,
run the offline tests, and `python3 -m shared.dev.tools.privacy_check` (CI cannot check your
personal data: the denylist only exists on your machine, as the gitignored
`shared/dev/tools/privacy_denylist.local`; `--denylist PATH` reads one from elsewhere). Commits
must use a noreply address: the check fails on any other author or committer e-mail.

## Store lanes

The store pages (store.steampowered.com, CSS Loader tab `storepages`) of each theme are their
own area, with their own branches, and reach `main` through `combine.yml` like any other area
branch:

| Branch | Sources | Output | Tools |
|---|---|---|---|
| `storepages-desktop` | `desktop/dev/src/store/` | `desktop/css/store/` | `desktop/dev/store/` (`store_fonts.py`, `store_shots.py`) |
| `storepages-bigpicture` | `bigpicture/dev/src/store/` | `bigpicture/css/store/` | `bigpicture/dev/store/` (`store_assets.py`; measurements in `NOTES.md`) |

The theme's `dev/build.py` builds the store sources with the rest (`dev/src/store/x.css` →
`css/store/x.css`); the store branch commits its own `css/store/` and is the only one the
rebuild check holds to it (the theme branch, in turn, is not held to `css/store/`).

`theme.json` stays with the theme area, so the store branches never touch it. A store change
that needs the manifest (a new file to inject, a new tab, injecting `base.css` into the store
pages, an option) goes in pieces: the store branch pushes its files, then the `bigpicture` or
`desktop` branch adds the `theme.json` entry. Until it does, a new store file is built and
packaged but not injected. Both themes inject `css/store/generated/store-assets.css` and
`css/store/store.css` on `storepages`:

- **Big Picture:** its `everywhere` tab leaves the store out, so `base.css` is not injected
  there and `store-assets.css` carries the fonts, the backdrop art and `base.css`'s tokens and
  keyframes. The options that apply to the store pages list `storepages` in their values: Trama
  de fondo, Glitch al enfocar, Cuadrícula, Carátulas, Tipografía and Ajuste para HDR (not Íconos
  del menú or Teclado en pantalla).
- **Desktop:** its `everywhere` tab includes `storepages`, so the store files come after
  `base.css` and `controls.css`, and every option applies there too.

The beta branches keep their whole theme folder, store paths included.

## Deck lane

The Steam Deck shows Big Picture at 1280×800 (16:10) and has screens of its own. Its
adaptations are part of the same theme and the same package (no separate DeckThemes entry), but
their own area, on the `deck` branch, which reaches `main` through `combine.yml` like any other
area branch:

| Branch | Sources | Output | Tools |
|---|---|---|---|
| `deck` | `bigpicture/dev/src/deck/` | `bigpicture/css/deck/` | `bigpicture/dev/deck/` |

- `bigpicture/dev/build.py` builds it with the rest (`dev/src/deck/x.css` → `css/deck/x.css`);
  the `deck` branch commits its own `css/deck/`, and the rebuild check holds only it to that
  output (and the `bigpicture` branch no longer to it).
- `theme.json` stays with `bigpicture`: it injects `css/deck/deck.css` on the `everywhere` tab,
  right after `base.css` and `controls.css`, so Deck rules can override those two. Files
  injected later (`shell.css`, `library.css`, ...) still win at equal specificity. A new file
  or another place in the order goes in pieces: the `deck` branch pushes its files, then the
  `bigpicture` branch changes `theme.json`.
- **Deck rules apply by viewport, never by device**, so a docked Deck on a TV gets the TV look:
  every rule under `dev/src/deck/` sits inside an `@media` block whose query comes from the
  Deck's measured viewport. `shared/tests/test_deck_scope.py` fails on any rule outside one;
  nested `@media` blocks build fine.
- `beta-bigpicture` keeps the whole `bigpicture/` folder, deck paths included.

## Beta lane

The Steam beta client moved Steam's UI from webpack to Vite and every class hash changed, so
the fixes it needs live apart from `main`, on two more long-lived branches:

| Branch | Holds | May change |
|---|---|---|
| `beta-bigpicture` | the Big Picture theme's fixes for the beta client | `bigpicture/**` |
| `beta-desktop` | the desktop theme's fixes for the beta client | `desktop/**` |

Pull requests with a fix that only the beta client needs go to these branches, and get the
checks below before the merge (pr.yml).

`.github/workflows/beta.yml` does two things and never merges anything into `main`:

- **main flows into beta automatically.** Whenever `main` moves (a push to `main`, or
  `combine.yml` finishing a merge), it merges `origin/main` into each beta branch with `--no-ff`
  as `github-actions[bot]` and pushes it. On a conflict that branch is left untouched and its
  run fails with the conflicting files in the run summary; a maintainer resolves it by merging
  `origin/main` into the beta branch by hand (a generated `css/` file: take either side, then
  rebuild). The other beta branch is merged regardless. Pull before you push: the bot may have
  added a merge.
- **A push to a beta branch is checked:** it may only change its theme's folder
  (`area_check.py beta-<theme>`, merges from `main` don't count), plus the privacy check, the
  offline tests, `package.py --check` for that theme, and a rebuild with DeckThemes'
  `beta.json` (the translations CSS Loader uses on the beta client) that must match the
  committed `css/`. The bot's merges are pushed with the workflow token, which starts no
  checks: the next push to the branch checks the merged result.

Promotion into `main` is manual, by a maintainer only (merge the beta branch into `main` and
push). A fix that is known to be safe on the stable client too doesn't have to wait for that:
send it to `main` (a pull request, or the `bigpicture` or `desktop` area branch) and it
reaches `main` now, and the beta branches with the next sync.

### Trying a theme on the beta before DeckThemes maps it

Until DeckThemes' `beta.json` lists the beta's class names (on 2026-12-13 it was identical to
`stable.json`), CSS Loader translates nothing on the beta client and a theme matches almost
nothing there. `shared/dev/tools/beta_map.py` makes a local mapping to test with:

    # steamui/ of the stable build the translations describe, and of the beta build
    python3 -m shared.dev.tools.beta_map map --stable STABLE/steamui --beta BETA/steamui \
        --translations stable.json --out beta-local.json --hash-map hash-map.json \
        --report report.json
    # rewrite a built css/ the way CSS Loader would with that file, plus the
    # previous-hash fallbacks ([class~='hash']) from the hash map
    python3 -m shared.dev.tools.beta_map translate --translations beta-local.json \
        --hash-map hash-map.json --src bigpicture/css --out /tmp/css-beta

Copy only `*.js` and `css/*.css` of each `~/.local/share/Steam/steamui`. A hash is mapped only
when the export objects and the stylesheets agree (or one of them settles it alone); what they
leave unmapped or tied gets a second look where the beta JS uses the class (Rolldown inlines
class strings) and in compound selectors next to classes already mapped. Ties and misses go to
the report, never a guess. `beta-local.json` gets the latest hash of each list; the hash map
(`{stable hash: beta hash}`) also holds the previous hashes the stable client still uses, which
`prev_hash_needed.txt` names emit as `[class~='hash']` fallbacks that CSS Loader never rewrites,
so pass it to `translate`. Load the translated `css/` on the beta machine in place of the theme's
own (never edit CSS Loader's `css_translations.json`), and run tests with
`NIER_TRANSLATIONS=beta-local.json`. Never commit a translated `css/`: the beta branches must
still build with DeckThemes' `beta.json`.

## Live tests

Optional. The offline tests check the builds, the generated CSS, the manifests, the packages
and the tools; the live tests check the themes on a real Steam, through its CEF debugger
(`NIER_CDP`, above). They need the theme active in CSS Loader, take the screen while they run,
and are skipped without `NIER_LIVE=1` or with the debugger unreachable, which is why the
offline command can discover them. Run them only where it is fine to let them drive Steam:

```sh
NIER_LIVE=1 python3 -m unittest discover -s shared/tests/live -t .              # everything
NIER_LIVE=1 python3 -m unittest discover -s shared/tests/live/desktop -t . -v   # the desktop client only
NIER_LIVE=1 python3 -m unittest shared.tests.live.test_theme_ingame             # one module
```

- Every surface the theme dresses is checked against its contract
  (`shared/tests/live/contract.py`): no Steam blue, enough paper on screen, the theme's
  typeface, readable contrast, no label cut vertically, the Cuadrícula grid and the focus drawn
  as the ink bar with cream text. Each surface leaves a scale-1, privacy-mode screenshot in
  `.shots/live/<date>/` (gitignored; `NIER_LIVE_OUT=<dir>` changes the folder).
- Every test leaves Steam as it found it: menus closed, back on Home, keyboard hidden, no game
  running, virtual pad removed, theme options restored. Steam may be in Spanish or English.
- The in-game tests launch The Binding of Isaac: Rebirth (appid 250900) and quit it through
  Steam's "Exit game"; they are skipped if it is not installed or another game is running.
  While a game runs, input goes only through Steam's APIs or the virtual pad
  (`shared/dev/tools/gamepad.py`: python-evdev and read/write access to `/dev/uinput`), never
  the keyboard.
- The desktop suite skips where Steam runs only Big Picture; its rules, including the limits
  on store page loads, are in `shared/tests/live/desktop/README.md`.

## Screenshots

`shared/dev/tools/shots.py` keeps screenshots in one local library,
`<main checkout>/shared/shots/`. Contributors don't need it (attach screenshots to the pull
request instead, with no personal data); maintainers use it to compare captures across themes,
lanes and machines. The main checkout is the parent of `git rev-parse --git-common-dir`, so
every worktree writes into the same folder; `NIER_SHOTS=<folder>` overrides it. The library never goes to GitHub: it has mode 700 and its
own `.gitignore` (`*`), the root `.gitignore` lists it too, and `privacy_check` fails on any
file under `shared/shots/` that git tracks or would add.

```sh
python3 -m shared.dev.tools.shots capture --screen library-home --title '^Steam$'      # or --url TEXT; --full-page
python3 -m shared.dev.tools.shots import shot.png deck:Pictures/x.png --screen settings   # local, living:/path, deck:/path (scp)
python3 -m shared.dev.tools.shots find --theme desktop --screen store-app --since 2026-12-01 --long
python3 -m shared.dev.tools.shots latest --machine deck
python3 -m shared.dev.tools.shots compare store-home --across theme                 # or lane, machine; --grid
python3 -m shared.dev.tools.shots gallery                                           # <library>/index.html, opens with file://
python3 -m shared.dev.tools.shots mask FILE --rect 0,0,320,48 --personal no         # a masked copy; the original stays
python3 -m shared.dev.tools.shots migrate .shots --theme desktop                    # copy a folder of old shots in
python3 -m shared.dev.tools.shots screens                                           # the screen names
```

- **Layout:** `<theme>/<screen>/<YYYYmmdd-HHMMSS>_<machine>_<lane>_<rand>.png`, with a `.json`
  sidecar and a `.thumb.jpg` beside it. Themes: `bigpicture`, `desktop`, `ref` (NieR:Automata
  references), `other`. Lanes: `stable`, `beta`, `store`.
- **Screens** come from `shared/dev/tools/shots_screens.json`, so the same screen has the same
  name in every theme: library, game page, settings and properties pages (`settings-<route>`,
  `properties-<route>`), Big Picture side menus, desktop windows and menus, `store-<page>` (the
  page names of `desktop/dev/store/store_shots.py`) and the NieR references. `unsorted` is only
  for imports. A new screen goes through the `shared` branch; never rename one that has
  captures.
- **Machines** are the generic labels `pc`, `living` (a second PC) and `deck` (a Steam Deck),
  never host or user names; `import` copies `living:` and `deck:` paths with scp, so those are
  also ssh host names. `capture` takes `NIER_MACHINE`, or `pc` when `NIER_CDP` is this PC's
  Steam; otherwise pass `--machine`.
  Theme and lane default from the branch name (`beta-*` → beta, `storepages-*` → store).
- **Sidecar:** theme, screen, lane, machine, capture time; Steam channel, build and UI language
  (read from Steam when it can, or `--channel`, `--build`, `--lang`); repo branch and commit;
  the theme's options (CSS Loader `get_themes`, read only; `--no-options` skips it); viewport
  and image size; `personal`, masked regions; tags, notes; source (capture or import), the
  original path, and a hash that keeps the same image from being imported twice.
- **Capture** clips the visible viewport at the scroll position at CDP scale 1 (never below
  1: Steam re-renders the window small) and only the thumbnail is shrunk.
- **Personal data:** a capture is marked `personal` unless `--no-personal` says no account data
  is visible; imports and migrated shots are assumed personal (NieR references are not). The
  gallery badges them. To use one anywhere, mask it into a copy first, and check it.
- **Concurrency:** names are unique, files are written to a temporary name and then moved into
  place, the sidecar last. There is no shared index: `find`, `latest`, `compare` and `gallery`
  read the sidecars.
- **Inside the main checkout** (which may be another worktree's working tree) the tool writes
  only into `shared/shots/` and runs no git command there except `rev-parse`.
- **Published images:** only `screenshots/` (the README gallery, privacy-mode JPEGs; the store
  images are picked from it). `privacy_check` fails on any image anywhere else, and tests make
  their images with PIL at run time instead of committing them.
