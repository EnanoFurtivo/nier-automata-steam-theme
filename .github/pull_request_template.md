<!-- Base branch: main (a fix only the Steam beta client needs: beta-bigpicture or beta-desktop).
See CONTRIBUTING.md. -->

## What and why



## Screenshots

<!-- Before/after for visual changes. No account or friends' names, avatars, Steam IDs,
e-mail addresses, or paths and host names with your user name. -->

## Checklist

- [ ] Theme sources or the build engine changed: rebuilt (`python3 <theme>/dev/build.py`) and
      the regenerated `css/` is committed.
- [ ] `python3 -m unittest discover -s shared/tests -t .` passes.
- [ ] `python3 -m shared.dev.tools.privacy_check` says `limpio`, and the commits use a noreply
      address.
- [ ] `python3 shared/dev/package.py --theme <theme> --check` passes for the theme I changed.
- [ ] Style rules (CONTRIBUTING.md, section 6) are followed: `--nier-*` variables, no game
      assets or third-party icons, English comments and docs, Spanish option labels, `?v=`
      bumped if the art changed.
- [ ] Screenshots show no personal data.
