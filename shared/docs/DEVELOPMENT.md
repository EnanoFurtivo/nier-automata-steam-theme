# Development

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
python3 shared/dev/link_theme.py --theme desktop         # once: ~/homebrew/themes/<name> -> the theme folder
```

The builds read `css_translations.json` from `~/homebrew/themes/` (CSS Loader's copy), or
`NIER_TRANSLATIONS=<path>`. Live tests and tools talk to Steam's CEF debugger at
`NIER_CDP=host:port` (default `127.0.0.1:8080`); for the living-room PC:
`ssh -L 18080:localhost:8080 <host>` and `NIER_CDP=127.0.0.1:18080`.

## Branches

Each session works on one long-lived area branch and pushes only to it. Each branch owns one
folder:

| Branch | Owns |
|---|---|
| `bigpicture` | `bigpicture/**` |
| `desktop` | `desktop/**` |
| `audio` | `audio/**` |
| `shared` | `shared/**` and everything outside the three folders above: `README.md`, `LICENSE`, `.gitignore`, `.github/**`, `screenshots/`, ... |

Nobody pushes `main` (the one exception is the coordinator promoting a beta branch, below). A
push to an area branch runs `.github/workflows/combine.yml`, which:

1. fails if the branch changed paths outside its area (`shared/dev/area_check.py`:
   `git diff --name-only --no-renames origin/main...HEAD`);
2. merges it into `main` with `--no-ff` as `github-actions[bot]`;
3. on the merged tree runs the privacy check (generic patterns only: CI has no denylist), the
   offline tests that need neither Steam nor `css_translations.json`, the package checks of
   both themes (10 MiB limits included), and a rebuild of both themes with DeckThemes'
   `stable.json` (a mismatch fails only for the branch that owns that theme);
4. pushes `main`.

If any step fails, `main` is not touched and the run fails. Runs go one at a time and none is
cancelled. A manual run (Actions → Combine areas into main → Run workflow) re-merges a branch.

To get everyone else's changes, merge `main` into your area branch:

```sh
git fetch origin
git merge origin/main      # on your area branch
```

A change that crosses areas goes in pieces, one per owning branch (for example an engine change
on `shared` whose regenerated CSS then lands on `bigpicture` and `desktop`). The workflow that
runs is the copy in the pushed branch, so keep area branches merged with `origin/main`.

Before every push, locally, still mandatory: rebuild the theme you touched, run the offline
tests, and `python3 -m shared.dev.tools.privacy_check` (CI cannot check your personal data:
the denylist only exists on your machine).

## Beta lane

The Steam beta client moved Steam's UI from webpack to Vite and every class hash changed, so
the fixes it needs live apart from `main`, on two more long-lived branches:

| Branch | Pushed by | May change |
|---|---|---|
| `beta-bigpicture` | the Big Picture beta session | `bigpicture/**` |
| `beta-desktop` | the desktop beta session | `desktop/**` |

`.github/workflows/beta.yml` does two things and never merges anything into `main`:

- **main flows into beta automatically.** Whenever `main` moves (a push to `main`, or
  `combine.yml` finishing a merge), it merges `origin/main` into each beta branch with `--no-ff`
  as `github-actions[bot]` and pushes it. On a conflict that branch is left untouched and its
  run fails with the conflicting files in the run summary; the beta session resolves it by
  merging `origin/main` itself (a generated `css/` file: take either side, then rebuild). The
  other beta branch is merged regardless. Pull before you push: the bot may have added a merge.
- **A push to a beta branch is checked:** it may only change its theme's folder
  (`area_check.py beta-<theme>`, merges from `main` don't count), plus the privacy check, the
  offline tests, `package.py --check` for that theme, and a rebuild with DeckThemes'
  `beta.json` (the translations CSS Loader uses on the beta client) that must match the
  committed `css/`. The bot's merges are pushed with the workflow token, which starts no
  checks: the next session push checks the merged branch.

### Trying a theme on the beta before DeckThemes maps it

Until DeckThemes' `beta.json` lists the beta's class names (on 2026-12-13 it was identical to
`stable.json`), CSS Loader translates nothing on the beta client and a theme matches almost
nothing there. `shared/dev/tools/beta_map.py` makes a local mapping to test with:

    # steamui/ of the stable build the translations describe, and of the beta build
    python3 -m shared.dev.tools.beta_map map --stable STABLE/steamui --beta BETA/steamui \
        --translations stable.json --out beta-local.json --report report.json
    # rewrite a built css/ the way CSS Loader would with that file
    python3 -m shared.dev.tools.beta_map translate --translations beta-local.json \
        --src bigpicture/css --out /tmp/css-beta

Copy only `*.js` and `css/*.css` of each `~/.local/share/Steam/steamui`. A hash is mapped only
when the export objects and the stylesheets agree (or one of them settles it alone); ties and
misses go to the report. Load the translated `css/` on the beta machine in place of the theme's
own (never edit CSS Loader's `css_translations.json`), and run tests with
`NIER_TRANSLATIONS=beta-local.json`. Never commit a translated `css/`: the beta branches must
still build with DeckThemes' `beta.json`.

Promotion into `main` is manual, by the coordinator only (merge the beta branch into `main` and
push). A fix that is known to be safe on the stable client too doesn't have to wait for that:
push it to the normal area branch (`bigpicture` or `desktop`) and it reaches `main` now, and
the beta branches with the next sync.
