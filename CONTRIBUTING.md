# Contributing

This repository holds two [CSS Loader](https://docs.deckthemes.com/) themes that dress Steam as
the NieR:Automata menus: `bigpicture/` (game mode / Big Picture, Steam Deck included) and
`desktop/` (the desktop client), plus the build engine, tools, tests and docs they share in
`shared/`. This page is the short path from a clone to a pull request;
[shared/docs/DEVELOPMENT.md](shared/docs/DEVELOPMENT.md) has the details behind each step.

## 1. Pull requests go to `main`

Open your pull request against `main`, from a fork or from a feature branch. One exception: a
fix that only the Steam **beta** client needs goes to `beta-bigpicture` or `beta-desktop`.

The repo is divided into areas, and each path belongs to one of them. A pull request may touch
several areas, and [.github/CODEOWNERS](.github/CODEOWNERS) asks for a review by area. The PR
checks list the areas you touch, and they hold you to the generated CSS of those areas
(section 3).

| Area | Paths |
|---|---|
| `bigpicture` | `bigpicture/**` (`theme.json` included), except the store and deck paths below |
| `storepages-bigpicture` | `bigpicture/dev/src/store/`, `bigpicture/css/store/`, `bigpicture/dev/store/` |
| `deck` | `bigpicture/dev/src/deck/`, `bigpicture/css/deck/`, `bigpicture/dev/deck/` |
| `desktop` | `desktop/**` (`theme.json` included), except the store paths below |
| `storepages-desktop` | `desktop/dev/src/store/`, `desktop/css/store/`, `desktop/dev/store/` |
| `audio` | `audio/**` |
| `shared` | `shared/**` and everything else: `README.md`, `.github/`, `screenshots/`, ... |

To see which areas your commits touch, pipe their paths to `area_check.py --owners`, which
prints `AREA<TAB>PATH` for each:

```sh
git diff --name-only origin/main... | python3 shared/dev/area_check.py --owners
```

You may notice a long-lived branch named after each area. These are the maintainers' internal
lanes until the themes are published, and the maintainers keep them in sync with `main`. You
can ignore them.

## 2. Setup

- **Python 3** (CI uses 3.13) and **Pillow**, which the offline tests import:
  `python3 -m pip install pillow` (inside a virtual environment if your distribution manages
  Python packages), or your distribution's package. Everything else is the standard library.
- Fork the repo on GitHub, then clone this repo and add your fork as a remote, so that
  `origin/main` in the commands below is this repo's `main`:

  ```sh
  git clone https://github.com/EnanoFurtivo/nier-automata-steam-theme.git
  cd nier-automata-steam-theme
  git remote add fork https://github.com/<you>/nier-automata-steam-theme.git
  git switch -c my-change origin/main
  ```

- **Commit with your GitHub noreply address** (GitHub → Settings → Emails):
  `git config user.email "<id>+<you>@users.noreply.github.com"`. The privacy check fails on
  any commit whose author or committer address is not a noreply one.

## 3. Build, and commit the generated CSS

Each theme's `css/` is generated from its `dev/src/` and committed. Never edit `css/` by hand.
After changing the sources, from the repo root:

```sh
python3 bigpicture/dev/build.py    # bigpicture/dev/src/ -> bigpicture/css/ (deck and store pages included)
python3 desktop/dev/build.py       # desktop/dev/src/ -> desktop/css/ (store pages included)
```

The sources use CSS Loader's readable class names (`module_Class`, such as `mainmenu_Item`),
which CSS Loader translates to Steam's hashed classes. The build checks every name against a
translations file and exits 1 if a name is missing. It reads CSS Loader's copy
(`~/homebrew/themes/css_translations.json`), or the file named in `NIER_TRANSLATIONS`. Without
CSS Loader, or if its copy is old, use DeckThemes' `stable.json`, which is what the PR checks
use:

```sh
curl -fsSL -o /tmp/stable.json https://api.deckthemes.com/stable.json
NIER_TRANSLATIONS=/tmp/stable.json python3 bigpicture/dev/build.py
```

Commit the regenerated `css/` in the same pull request as the source change; a change to the
build engine in `shared/` comes with the CSS it regenerates. The PR checks rebuild both themes:
a generated file that differs from what you committed fails if one of the areas you touch owns
it, and is a warning otherwise.

To see your change in Steam, link the theme into CSS Loader once and reload the themes there:
`python3 shared/dev/link_theme.py --theme bigpicture` (or `--theme desktop`).

## 4. Checks to run before you push

```sh
python3 -m unittest discover -s shared/tests -t .         # offline tests, a few seconds; live tests skip
python3 -m shared.dev.tools.privacy_check                  # must end with "limpio" (exit 0)
python3 shared/dev/package.py --theme bigpicture --check   # store checks; also --theme desktop
```

- **privacy_check** scans what would be committed, the whole history and every commit address.
  It flags `config_USER.json`, audio, real home paths, non-noreply addresses, images outside
  `screenshots/`, and JPEGs without the privacy-mode marker. CI only knows these generic
  patterns. To also catch your own data, list it (e-mail, name, user name, host name) in
  `shared/dev/tools/privacy_denylist.local`, one entry per line, `#` for comments. The check
  never prints the entries. That file is gitignored and must never be committed (the check fails
  if it is); `--denylist PATH` reads one kept elsewhere.
- **package.py --check** writes nothing. It runs the DeckThemes store checks on a theme.

## 5. Live tests (optional)

The live tests drive a real Steam through its CEF debugger, take over the screen while they run,
and launch a game for the in-game checks. They skip unless `NIER_LIVE=1`, so the offline command
never runs them. Run them only on a machine where that is fine. See
[DEVELOPMENT.md, "Live tests"](shared/docs/DEVELOPMENT.md#live-tests).

## 6. Style rules

- **CSS variables:** every custom property the themes declare is `--nier-*`; the only others are
  Steam's own variables that a theme overrides. `package.py --check` enforces this.
- **No game assets and no third-party icons.** Draw with CSS or original SVG. The only
  third-party files are the two fonts (SIL OFL 1.1).
- **Language:** code comments and docs in English. Option labels in `theme.json` stay in Spanish
  in both themes.
- **Art changes:** Steam caches the backdrop by URL. When `shared/art/backdrop.svg` changes, bump
  the `?v=` of `--nier-deco` in each theme's `dev/src/base.css`, or the old drawing stays on
  screen.
- **Steam Deck rules** go under `bigpicture/dev/src/deck/`, each inside an `@media` block chosen
  by viewport, never by device (`test_deck_scope.py` checks this).
- **DeckThemes store limits** ([STORE.md](shared/docs/STORE.md),
  [COMPLIANCE.md](shared/docs/COMPLIANCE.md)): theme and zip at most 10 MiB each, manifest 9
  with a single target, every injected file exists and is CSS, keyboard styling of the
  System-Wide theme behind its checkbox option, `!important` and `*` only where needed, and store
  images limited to 1-5 JPG/PNG of at most 1 MiB each.
- **Never commit** `config_USER.json`, audio files, `dist/`, or images outside `screenshots/`.
  `screenshots/` takes only privacy-mode JPEGs, and tests draw their images with Pillow at run
  time.

## 7. Screenshots in pull requests and issues

Screenshots help a lot, but they must not show personal data: account and persona names,
avatars, friends' names, Steam IDs, e-mail addresses, or paths and host names that contain your
user name. Crop or cover those before you upload, and check the image before you post it.

## 8. Pull request checklist

The [pull request template](.github/pull_request_template.md) repeats this list.

- [ ] The pull request targets `main` (or a `beta-*` branch for a beta-only fix).
- [ ] Theme sources or the build engine changed: rebuilt, and the regenerated `css/` is
      committed.
- [ ] Offline tests pass.
- [ ] `privacy_check` says `limpio`, and the commits use a noreply address.
- [ ] `package.py --check` passes for the theme you changed.
- [ ] The style rules in section 6 are followed; `?v=` is bumped if the art changed.
- [ ] Before/after screenshots for visual changes, with no personal data.

Push your branch to your fork (`git push fork my-change`) and open the pull request against
`main`. Every pull request runs `.github/workflows/pr.yml`: the areas it touches, the privacy
check, the offline tests, the package checks and the rebuild. A maintainer may have to approve
the first run for a new contributor, and a pull request that conflicts with its base branch gets
no run until the conflict is resolved. The owners of the areas you touch review it, and a
maintainer merges it.
