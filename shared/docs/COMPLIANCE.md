# DeckThemes compliance

Every requirement DeckThemes sets for a CSS Loader theme, where it comes from, and how the
Big Picture theme (`bigpicture/`, "NieR-Automata") meets it. The desktop theme (`desktop/`) goes
through the same automated checks (`package.py --theme desktop`) but has not had this audit
yet (no store images, no live check). Paths of theme files (`theme.json`, `css/`, `fonts/`,
`art/`, `NOTICE.txt`) are relative to `bigpicture/`. Sources were read in December 2026:

- **[SUB]** https://docs.deckthemes.com/Submission (section "CSS Theme Requirements"); the same
  twelve terms are the checkboxes on the submit form,
  [TosCheckboxes.tsx](https://github.com/DeckThemes/DeckThemes/blob/main/components/Submit/Terms/TosCheckboxes.tsx).
- **[FEAT]** https://docs.deckthemes.com/CSSLoader/Features/ and
  **[STEP]** https://docs.deckthemes.com/CSSLoader/theming_step_by_step/ (theme.json format).
- **[PROF]** https://docs.deckthemes.com/CSSLoader/Profiles/ (submission flow).
- **[API]** the backend that validates submissions,
  [DeckThemes/CssLoader-ThemeApi](https://github.com/DeckThemes/CssLoader-ThemeApi) (branch
  `master`): `appsettings.example.json`, `Services/Css/ValidateCssThemeTask.cs`,
  `Services/Css/CssManifestV1…V9Validator.cs`.
- **[WEB]** the submit page source,
  [DeckThemes/DeckThemes](https://github.com/DeckThemes/DeckThemes) `components/Submit/`
  (`SubmitStepsCarousel.tsx`, `Metadata/MetaSubmitPanel.tsx`, `UploadInfo/ZipSubmitPanel.tsx`)
  and `.env`.

Status: **met** (verified offline, with the evidence given), **needs live check** (cannot be
verified without Steam or the store; the exact check is given), **partial** (met in substance,
with a known improvement left; none at the moment).

Commands referenced below run from the repository root:

- `python3 shared/dev/package.py --theme bigpicture --check`: the store checks (manifest, sizes, images, asset URLs,
  CSS variable prefix, keyboard toggle). Exit 0 and `ok`.
- Offline tests: `python3 -m unittest discover -s shared/tests -t .` (`shared/tests/test_package.py`,
  `shared/tests/test_store_branch.py`).

## 1. Submission terms (the twelve checkboxes)

| # | Requirement (quoted) | Source | Status | Evidence |
|---|---|---|---|---|
| 1 | "I am the original author of this theme or have permission from the original author to make this submission." | [SUB], [WEB] | met | Original work by EnanoFurtivo: `LICENSE` (MIT, "Copyright (c) 2026 EnanoFurtivo"), `theme.json` `author`, git history. |
| 2 | "All copyright of this theme's contents belong to the listed author or is clearly attributed." | [SUB] | met | Only third-party files are the two fonts (SIL OFL 1.1), attributed in `NOTICE.txt` with their licences shipped in `fonts/OFL-*.txt` (`shared/tests/test_package.py::test_font_licences_shipped_with_fonts`). `art/backdrop.svg` is original. No game assets; the description and `NOTICE.txt` say the theme is unofficial and unaffiliated with Square Enix. The KDE Breeze icon was removed, so no LGPL file remains (no `icons/` folder remains). |
| 3 | "This theme's target has been marked appropriately and only styles said target." | [SUB] | met | `target: "System-Wide"`: it styles the whole game mode (main menu, Quick Access, library, game pages, settings, keyboard, search, dialogs, toasts; see `inject` in `theme.json`). [STEP] says to choose "the first target you see that fits"; no narrower target fits. The site's "Theme Target" field is set to "Use JSON Value" (`STORE.md`). |
| 4 | "This theme works properly on the latest beta and stable versions of SteamOS, Decky Loader and CSS Loader." | [SUB] | **needs live check** | Tested on Steam stable (CachyOS game mode). Check: switch Steam to the Beta channel (Settings › System › Steam Client Update Channel › Beta), restart, update Decky Loader and CSS Loader to their latest releases, enable the theme with default options, and run `NIER_LIVE=1 python3 -m unittest discover -s shared/tests/live -t .` plus a visual pass of the screens in the repo-root `screenshots/` (home, library, game page, settings, Quick Access, main menu, keyboard, search, a toast). Any failure must be fixed before submitting. Repeat on the Decky Loader pre-release and the CSS Loader beta if available. |
| 5 | "This theme only uses `*` or `!important` if absolutely necessary." | [SUB], [WEB] | met (reviewer judgment) | `!important` (≈1,950 uses, `grep -rc '!important' css`) is needed because Steam sets most of the styled properties through inline styles and hashed-class rules that load after the theme; the universal selector appears only inside scoped selectors (e.g. `svg *` under a specific class, ≈130 occurrences). Visual CSS was not changed for this audit. |
| 6 | "This theme is under 10MB in size and uses the least disk space possible." | [SUB]; limit `"MaxCssThemeSize": "10485760"` and `"MaxUploadFileSizes": "zip:10485760;…"` in [API] | met | 5.07 MiB unpacked, 4.88 MiB zipped (`python3 shared/dev/package.py --theme bigpicture --check`; checked against both 10 MiB limits). Only runtime files are shipped (`shared/tests/test_package.py::test_ships_runtime_files_only`, `test_dev_files_not_shipped`). The fonts, almost all of the weight, are WOFF2 (TTF 12.4 MiB → WOFF 7.0 MiB → WOFF2 4.9 MiB), converted once by `shared/dev/tools/fonts_woff2.py` (run with a Python that has `brotli`), which verified that every glyph and every other table is identical after decompression (only the DSIG signature is dropped, as WOFF2 requires). `test_fonts_are_woff2`; `.ttf`/`.woff` are never shipped. |
| 7 | "This theme's preview image does not include text unless it is necessary to describe changes that can be made." | [SUB] | met | Store images (`shared/dev/package.py` `STORE_IMAGES`): four plain screenshots (`04-menu`, `01-inicio`, `02-biblioteca`, `06-acceso-rapido`) and `11-caratulas.jpg`, whose only added text is the three values of the Carátulas option ("COLOR ORIGINAL", "SEPIA", "PALETA NIER") over each panel, which is the allowed case. All other text is Steam's own UI. |
| 8 | "This theme is safe for work and does not contain any sexual, drug-related, or profane content." | [SUB] | met | The theme is colours, shapes and fonts only. Store images show the Steam UI with ordinary game covers. |
| 9 | "This theme prefixes any CSS variables with a unique identifier." | [SUB] | met | Every custom property the theme declares is `--nier-*`; the only others are Steam's own variables that the theme overrides (`STEAM_VARS` in `shared/dev/package.py`). Enforced by `check_css_variables` in `python3 shared/dev/package.py --theme bigpicture --check`; tests `test_css_variables_prefixed`, `test_unprefixed_css_variable_reported`. |
| 10 | "This theme does not bundle any other themes with it, and uses dependencies where necessary." | [SUB] | met | No `dependencies` key and no other theme's files (`validate_manifest` rejects `dependencies`; the zip contents are listed by `collect_files`). |
| 11 | "If this theme targets the keyboard, it applies to the default keyboard." | [SUB] | **needs live check** | `css/keyboard.css` styles Steam's built-in on-screen keyboard classes (`virtualkeyboard_Keyboard`, `virtualkeyboard_KeyboardKey`, …), not a Points Shop keyboard skin. Check: with Steam's default keyboard theme selected (Settings › Keyboard › Keyboard theme: Default), open the keyboard on any text field (e.g. Search) and confirm the paper/ink keys; `NIER_LIVE=1 python3 -m unittest shared.tests.live.test_screens -v` covers the keyboard screen. |
| 12 | "If this is a system-wide theme that also targets the keyboard, the keyboard theming is toggleable." | [SUB] | met (+ live check) | Option **Teclado en pantalla** (checkbox, default Yes) injects `css/keyboard.css`, the only file with keyboard selectors; it is not in the always-on `inject`. Universal search moved to `css/search.css` so it does not turn off with the keyboard. Enforced by `check_keyboard_toggle` (`python3 shared/dev/package.py --theme bigpicture --check`); tests `test_keyboard_is_toggleable`, `test_keyboard_toggle_check`, `test_search_not_tied_to_keyboard_toggle`. The `--keycap-*` overrides in `base.css` are key glyphs in button hints, not the keyboard. Live check: set the option to No and open the keyboard; it must look like Steam's default. |

## 2. Package, images and submission form

| # | Requirement (quoted) | Source | Status | Evidence |
|---|---|---|---|---|
| 13 | Zip method: a zip "containing the theme or pack on the root of the zip"; "File must be a .zip archive" | [SUB], [WEB] `ZipSubmitPanel.tsx` | met | `shared/dev/package.py` writes `dist/NieR-Automata-<version>.zip` with `theme.json` at the root; tests `ZipTests` in `shared/tests/test_package.py`. |
| 14 | Git method ("Preferred"): Repo URL, optional Commit ID, and "The subfolder is the folder path to your theme, taking the repository as root folder." | [SUB] | met | `shared/dev/store_branch.py --theme bigpicture` builds the `store-bigpicture` branch whose root is exactly the zip contents, so Subfolder is empty and Commit ID is the printed SHA (`shared/tests/test_store_branch.py::test_branch_root_is_the_package`). Steps in `STORE.md`. |
| 15 | Zip upload size: `"MaxUploadFileSizes": "zip:10485760;…"`; `NEXT_PUBLIC_MAX_ZIP_SIZE=10MB` | [API], [WEB] `.env` | met | 4.88 MiB; `MAX_ZIP_BYTES` check in `shared/dev/package.py`. |
| 16 | Images: "Images must be in .JPG or .PNG format"; `maxFiles={5}`; `"MaxImagesPerSubmission": "5"`; `jpg:1048576;jpeg:1048576;png:1048576` (1 MiB each) | [WEB] `MetaSubmitPanel.tsx`, [API] | met | Five JPGs, 1920×1080 and 1920×1000, 0.33–0.44 MiB each, privacy-mode screenshots (`Comment=nier-privacy`). `check_images` in `shared/dev/package.py`; tests `ImageTests`. No minimum count or aspect ratio is enforced by the site. |
| 17 | Submit steps: "Upload Information", "Add Contact Information" (if the account has no e-mail), "Edit Listing", "Accept Upload Terms"; the terms checkbox unlocks after a 10-second countdown | [WEB] `SubmitStepsCarousel.tsx`, `TosCheckboxes.tsx`; [PROF] (log in with Discord) | **needs live check** | Manual, done by the author on deckthemes.com/submit following `STORE.md` § "Submitting". Check: the account has a contact e-mail and every one of the twelve terms in section 1 is green here before ticking the box. |
| 18 | `"MaxActiveSubmissions": "2"`; resubmitting a pending theme of the same name replaces it | [API] | met (process) | Documented in `STORE.md` step 5. |
| 19 | Store description: shown in the store; `"MaxDescriptionLength": "1000"` | [FEAT], [API] | met | Long description in `STORE.md` (984 characters, English), pasted into the form; `theme.json` description is 221 characters. |

## 3. theme.json (manifest)

| # | Requirement (quoted) | Source | Status | Evidence |
|---|---|---|---|---|
| 20 | Manifest version must be one the backend knows (`Invalid manifest version '{manifestVersion}'`); "we recommend that you always use the latest version" | [API] `ValidateCssThemeTask.cs`, [STEP] | met | `manifest_version: 9`, the highest the backend and CSS Loader accept (required for `display_name`). `validate_manifest`; `test_rejects_manifest_10`, `test_store_fields`. |
| 21 | Name required ("No name was found"), no slash ("Illegal character in theme name"), `"MaxNameLength": "100"` | [API] V1/V9 validators | met | `NieR-Automata`. Tests `test_rejects_slash_in_name`, `test_real_manifest_passes`. |
| 22 | Name unique on the store: "Theme '{ThemeName}' already exists" | [API] | **needs live check** | Check: search "NieR" on https://deckthemes.com/themes (CSS) and confirm no theme named `NieR-Automata` belongs to another author before the first submission. |
| 23 | "name: The name of your theme, this should be the same as the name of the folder it is in." / "This is also used as the folder name for the theme store." | [STEP], [FEAT] | met | Every asset URL is `/themes_custom/NieR-Automata/…` and must match `name`: `check_asset_urls`, tests `test_asset_urls_resolve`, `test_asset_url_missing_reported`. |
| 24 | `display_name` needs manifest 9 | [FEAT], [API] V9 | met | `display_name: "NieR:Automata"` with manifest 9; `validate_manifest`. |
| 25 | Author: "The author element describes the theme author."; `"MaxAuthorLength": "100"` | [FEAT], [API] | met | `EnanoFurtivo`. |
| 26 | Version: `"MaxVersionLength": "16"`; semantic versioning recommended; an update with the same version is rejected ("Theme has same version as base theme") | [API], [STEP] | met | Now `v1.0.0` (was `v1.0`). `shared/dev/store_branch.py --theme bigpicture --version` only accepts a greater `vX.Y[.Z]`. Tests `test_version_is_semver`, `test_rejects_long_version_and_description`, `test_version_must_grow`. |
| 27 | Description: "An optional description can be added to show a text description in the theme store."; max 1000 | [FEAT], [API] | met | 221 characters, English, states the fan-theme disclaimer (`test_store_fields`). |
| 28 | Target must be valid ("{Target} is not a valid target"), not "Profile"/"Preset"; "On the DeckThemes site it has always been enforced that a theme could only use a single target." | [API], [FEAT] | met | Single string `System-Wide`. `validate_manifest` now rejects a list; tests `test_rejects_bad_target`, `test_rejects_target_list`. |
| 29 | Inject: each key must exist ("File {key} does not exist") and be CSS ("File {key} is not a .css file") | [API] V1–V9 | met | `check_inject` in `shared/dev/package.py` for `inject` and every patch value; `test_rejects_missing_or_non_css_inject`. |
| 30 | Patches: options under `values`; "The special key "default" is required to indicate a default option" and it must be one of the values; types dropdown/slider/checkbox/none; checkbox must have "Yes" and "No" | [FEAT], [API] V2/V3 | met | All 8 options have `values` and a `default` among them; the four checkboxes use Yes/No. `test_rejects_default_missing_from_values`. |
| 31 | Tab mappings (`tabs`) need manifest 7+ | [FEAT] | met | Manifest 9; `tabs` is a dict of lists (`validate_manifest`). |
| 32 | Dependencies must exist on the store ("Not all dependencies were found on this server") | [API] | met (not used) | No dependencies (row 10). |
| 33 | Flags: "Please do not add this flag manually" (PRESET) | [FEAT] | met | No `flags` key in `theme.json`. |
| 34 | Images in a theme are loaded from the theme folder: "/themes_custom/{your_theme_name}/{image_path}" | [FEAT] | met | Fonts and `art/backdrop.svg` use that form and are shipped (`check_asset_urls`). |

## 4. Server-side checks only visible after submitting

| # | Requirement | Source | Status | Check |
|---|---|---|---|---|
| 35 | The backend runs a CSS validator (`VnuCssVerifier`) on every CSS file; its warnings are shown to the reviewer | [API] `ValidateCssThemeTask.cs` | **needs live check** | After submitting, open the submission on your deckthemes.com profile and read the validator output. Warnings from Steam-specific syntax are expected; any real error (unclosed block, invalid value) must be fixed and resubmitted. |
| 36 | Manual review of every submission and update | [SUB], [API] | **needs live check** | Wait for the status on the deckthemes.com profile; questions go to the DeckThemes Discord (https://discord.gg/HsU72Kfnpf). |

## Summary

36 requirements: 30 met offline (two of them, 5 and 12, also worth a look during the live
pass), 6 need a live check (4 Steam beta / latest loaders, 11 default keyboard, 17 the submit form,
22 name not taken, 35 CSS validator output, 36 review).

Not a DeckThemes rule, noted for completeness: option names in `theme.json` are in Spanish
(the store description is in English). No source asks for a language.
