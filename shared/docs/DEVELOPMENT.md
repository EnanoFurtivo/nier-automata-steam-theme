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

Nobody pushes `main`. A push to an area branch runs `.github/workflows/combine.yml`, which:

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
