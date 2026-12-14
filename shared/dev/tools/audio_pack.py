"""Install the NieR menu-music pack for Audio Loader from an audio file you own.

    python3 -m shared.dev.tools.audio_pack --music <path-to-your-own-file> [--force] [--sounds-dir DIR]

The repository never ships audio. It ships only the pack template (audio/menu-music/pack.json);
this script copies that template and your file into Audio Loader's packs folder
(~/homebrew/sounds/<pack name>/ by default) as pack.json + menu_music.<ext>.

Audio Loader's frontend always asks for "menu_music.mp3". For any other extension the script
adds a `mappings` entry ("menu_music.mp3" -> ["menu_music.<ext>"]) so the player finds the file.

It refuses to overwrite an existing pack folder unless --force is given; with --force it only
replaces pack.json and the old menu_music.* files in that folder.

Exit 0 on success, 1 when the input is rejected or the pack already exists, 2 when the
packs folder does not exist (Audio Loader not installed?).

Selecting the pack is left to Audio Loader itself (Quick Access > Audio Loader > "Music Pack"
dropdown, which rescans the packs folder when opened). The plugin has no outside API for this: its backend methods (get_config /
set_config / parse_packs) are only reachable from its own frontend through Decky, and editing
~/homebrew/sounds/config.json while Steam runs gets overwritten by the plugin's in-memory
state. See shared/docs/AUDIO.md."""
import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TEMPLATE = ROOT / "audio" / "menu-music" / "pack.json"
SOUNDS = Path.home() / "homebrew" / "sounds"
# formats Steam's Chromium <audio> element plays
EXTENSIONS = (".mp3", ".ogg", ".opus", ".m4a", ".aac", ".flac", ".wav", ".webm")
MAX_BYTES = 50 * 1024 * 1024
MIN_BYTES = 1024
DEFAULT_NAME = "menu_music.mp3"


def load_template(path=TEMPLATE):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def validate(music):
    """Return an error message for an unusable input file, or None."""
    music = Path(music)
    if not music.is_file():
        return f"{music}: not a file"
    ext = music.suffix.lower()
    if ext not in EXTENSIONS:
        return f"{music}: extension {ext or '(none)'} not supported ({' '.join(EXTENSIONS)})"
    size = music.stat().st_size
    if size < MIN_BYTES:
        return f"{music}: too small ({size} bytes) to be a song"
    if size > MAX_BYTES:
        return f"{music}: {size / 1048576:.1f} MiB, over the {MAX_BYTES // 1048576} MiB limit"
    return None


def build_manifest(template, ext):
    pack = dict(template)
    target = "menu_music" + ext
    if target != DEFAULT_NAME:
        pack["mappings"] = {DEFAULT_NAME: [target]}
    else:
        pack.pop("mappings", None)
    return pack


def install(music, sounds_dir=SOUNDS, force=False, template=None):
    """Install the pack; return (exit code, message)."""
    error = validate(music)
    if error:
        return 1, error
    sounds_dir = Path(sounds_dir)
    if not sounds_dir.is_dir():
        return 2, f"{sounds_dir}: Audio Loader's packs folder does not exist"
    template = template if template is not None else load_template()
    music = Path(music)
    ext = music.suffix.lower()
    dest = sounds_dir / template["name"]
    if dest.exists() and not force:
        return 1, f"{dest} already exists (use --force to replace it)"
    dest.mkdir(exist_ok=True)
    for old in dest.glob("menu_music.*"):
        old.unlink()
    shutil.copyfile(music, dest / ("menu_music" + ext))
    with open(dest / "pack.json", "w", encoding="utf-8") as fh:
        json.dump(build_manifest(template, ext), fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    return 0, (f"installed {dest}\nIn Steam: Quick Access > Audio Loader > Music Pack: "
               f"\"{template['name']}\".")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--music", required=True, help="your own copy of the track")
    ap.add_argument("--sounds-dir", default=str(SOUNDS),
                    help=f"Audio Loader packs folder (default {SOUNDS})")
    ap.add_argument("--force", action="store_true", help="replace an existing pack folder")
    args = ap.parse_args(argv)
    code, msg = install(args.music, args.sounds_dir, args.force)
    print(f"audio_pack: {msg}", file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    sys.exit(main())
