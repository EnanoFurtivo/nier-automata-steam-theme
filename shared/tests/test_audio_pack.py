"""Offline tests of shared/dev/tools/audio_pack.py and the audio/ template (no Steam, no real audio:
the "songs" are throwaway bytes in a temp folder, never in the repo)."""
import contextlib
import io
import json
import shutil
import tempfile
import unittest
import uuid
from pathlib import Path

from shared.tests.helpers import REPO
from shared.dev.tools import audio_pack as ap

NAME = "NieR Automata - City Ruins (Menu Music)"


class TemplateTest(unittest.TestCase):
    def test_template_fields(self):
        pack = ap.load_template(REPO / "audio" / "menu-music" / "pack.json")
        self.assertEqual(pack["name"], NAME)
        self.assertIs(pack["music"], True)
        self.assertEqual(pack["author"], "EnanoFurtivo")
        self.assertEqual(pack["manifest_version"], 1)
        self.assertEqual(pack["ignore"], [])
        self.assertEqual(str(uuid.UUID(pack["id"])), pack["id"])
        self.assertTrue(pack["description"].isascii())

    def test_audio_folder_holds_no_audio(self):
        for f in (REPO / "audio").rglob("*"):
            if f.is_file():
                self.assertEqual(f.name, "pack.json", f)


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nier-audio-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.sounds = self.tmp / "sounds"
        self.sounds.mkdir()

    def song(self, name="cancion.mp3", size=4096):
        f = self.tmp / name
        f.write_bytes(b"\x00" * size)
        return f

    def pack_json(self):
        return json.loads((self.sounds / NAME / "pack.json").read_text(encoding="utf-8"))

    def test_mp3_installs_without_mapping(self):
        code, msg = ap.install(self.song(), self.sounds)
        self.assertEqual(code, 0, msg)
        self.assertEqual(sorted(p.name for p in (self.sounds / NAME).iterdir()),
                         ["menu_music.mp3", "pack.json"])
        pack = self.pack_json()
        self.assertEqual(pack["name"], NAME)
        self.assertNotIn("mappings", pack)

    def test_other_extension_gets_mapping(self):
        code, msg = ap.install(self.song("pista.OGG"), self.sounds)
        self.assertEqual(code, 0, msg)
        self.assertTrue((self.sounds / NAME / "menu_music.ogg").is_file())
        self.assertEqual(self.pack_json()["mappings"], {"menu_music.mp3": ["menu_music.ogg"]})

    def test_never_overwrites_without_force(self):
        self.assertEqual(ap.install(self.song(), self.sounds)[0], 0)
        before = (self.sounds / NAME / "menu_music.mp3").read_bytes()
        code, msg = ap.install(self.song("otra.mp3", 8192), self.sounds)
        self.assertEqual(code, 1)
        self.assertIn("--force", msg)
        self.assertEqual((self.sounds / NAME / "menu_music.mp3").read_bytes(), before)

    def test_force_replaces_old_music(self):
        ap.install(self.song(), self.sounds)
        (self.sounds / NAME / "otro.txt").write_text("se queda")
        code, msg = ap.install(self.song("nueva.flac"), self.sounds, force=True)
        self.assertEqual(code, 0, msg)
        names = sorted(p.name for p in (self.sounds / NAME).iterdir())
        self.assertEqual(names, ["menu_music.flac", "otro.txt", "pack.json"])

    def test_rejects_bad_input(self):
        self.assertEqual(ap.install(self.tmp / "no-existe.mp3", self.sounds)[0], 1)
        self.assertEqual(ap.install(self.song("notas.txt"), self.sounds)[0], 1)
        self.assertEqual(ap.install(self.song("sinext"), self.sounds)[0], 1)
        self.assertEqual(ap.install(self.song("corto.mp3", 10), self.sounds)[0], 1)
        big = self.tmp / "grande.mp3"
        with open(big, "wb") as fh:
            fh.truncate(ap.MAX_BYTES + 1)
        self.assertEqual(ap.install(big, self.sounds)[0], 1)
        self.assertEqual(list(self.sounds.iterdir()), [])

    def test_missing_sounds_dir(self):
        code, _ = ap.install(self.song(), self.tmp / "no-hay")
        self.assertEqual(code, 2)
        self.assertFalse((self.tmp / "no-hay").exists())

    def test_cli(self):
        args = ["--music", str(self.song()), "--sounds-dir", str(self.sounds)]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(ap.main(args), 0)
            self.assertEqual(ap.main(args), 1)


if __name__ == "__main__":
    unittest.main()
