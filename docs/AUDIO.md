# Audio: YoRHa sounds and menu music

The theme is CSS only. The sound half of the NieR look comes from
[Audio Loader](https://github.com/DeckThemes/SDH-AudioLoader), a Decky Loader plugin, with two
packs: one for UI sound effects and one for menu music. **This repository contains no audio and
never will**: the sound effects are another author's pack, and the music is from the game's
soundtrack, so you bring your own copy.

## 1. Sound effects: NieR Perfect YoRHa OS Sound FX

Install [NieR Perfect YoRHa OS Sound FX](https://deckthemes.com/themes/view?themeId=622f7fe1-9984-4383-9964-03e3177c5b7c)
by Who!#6464 from the DeckThemes store: in Steam, Quick Access > Audio Loader > **Manage Packs** >
Browse, search "YoRHa", install. Then pick it in the **Sound Pack** dropdown.
It is not part of this theme and is not redistributed here; all credit to its author.

## 2. Menu music: City Ruins (template + your own file)

`audio/menu-music/pack.json` is a ready Audio Loader music pack *without* the music
(name "NieR Automata - City Ruins (Menu Music)"). Use a file you own, for example ripped from
your copy of the soundtrack. From the repo root:

```sh
python3 -m dev.tools.audio_pack --music /path/to/your/city-ruins.mp3
```

It copies the template and your file into `~/homebrew/sounds/NieR Automata - City Ruins (Menu Music)/`
as `pack.json` + `menu_music.<ext>`. Accepted: mp3, ogg, opus, m4a, aac, flac, wav, webm, up to
50 MiB. Audio Loader always asks for `menu_music.mp3`, so for other formats the script adds a
`mappings` entry pointing at your file. It never overwrites an existing pack folder unless you
pass `--force` (which only replaces `pack.json` and old `menu_music.*` files). `--sounds-dir`
installs somewhere else (for a test).

Then in Steam: Quick Access > Audio Loader, and pick the pack in the **Music Pack** dropdown
(opening the dropdown rescans the packs folder).
Selecting it is done in Audio Loader's own panel on purpose: the plugin has no outside API for
that (its backend methods `get_config`, `set_config` and `parse_packs` are called by its own
frontend through Decky), and editing `~/homebrew/sounds/config.json` by hand while Steam is
running gets overwritten by the plugin's in-memory settings.

## 3. Recommended volumes

The setup the screenshots were taken with (`~/homebrew/sounds/config.json`):

| Setting | Value |
| --- | --- |
| Sound pack | NieR Perfect YoRHa OS Sound FX |
| Music | NieR Automata - City Ruins (Menu Music) |
| Sound volume | 1.0 (100 %) |
| Music volume | 0.15 (15 %) |

At 15 % the music sits under the UI sounds instead of over them; on a TV, start there and
adjust.

## 4. Extra: no menu music on the desktop

Decky also runs while Steam is open on the KDE desktop, so the menu music keeps playing there.
`dev/extras/nier-desktop-mute` is a small script that runs only in the desktop session and pauses
Audio Loader's menu music every 2 s through Steam's CEF debugger (`localhost:8080`); it does
nothing in game mode and touches no Steam or Audio Loader files. Install:

```sh
install -Dm755 dev/extras/nier-desktop-mute ~/.local/bin/nier-desktop-mute
mkdir -p ~/.config/autostart && sed "s|@HOME@|$HOME|" dev/extras/nier-desktop-mute.desktop > ~/.config/autostart/nier-desktop-mute.desktop
```

Details, checks and uninstall: [dev/extras/README.md](../dev/extras/README.md).

## Why no audio is committed

`.gitignore` ignores `*.mp3 *.wav *.ogg *.flac *.m4a *.opus *.aac` anywhere, and
`python3 -m dev.tools.privacy_check` fails if any file that would be committed has an audio
extension or starts like an audio file (ID3, RIFF WAVE, OggS, fLaC, ftyp M4A). `audio/` is
outside the packaged theme: `dev/package.py` ships only `theme.json`, `css/`, `fonts/`, `art/`,
`LICENSE` and `NOTICE.txt`.
