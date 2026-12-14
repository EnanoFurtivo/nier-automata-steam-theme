"""The privacy gate (no Steam needed), on throwaway git repos: each rule catches its case in the
tree or in history, descriptions of the patterns pass, and denylist entries are never printed.

Path-like strings are assembled at run time so this file itself stays clean for the gate."""
import contextlib
import io
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import shared.tests.helpers  # noqa: F401
from shared.dev.tools import privacy_check as pc

NOREPLY = "Tester <123+tester@users.noreply.github.com>"
FAKE_EMAIL = "fulano.ficticio@ejemplo.invalid"  # fictitious denylist entry
HOME = "/ho" + "me/"
TMP = "/tmp/cla" + "ude-"


def jpeg(comment=None):
    """A tiny JPEG-shaped blob: SOI, optional COM segment, then SOS/EOI."""
    data = b"\xff\xd8\xff\xe0\x00\x04\x00\x00"
    if comment is not None:
        data += b"\xff\xfe" + (len(comment) + 2).to_bytes(2, "big") + comment
    return data + b"\xff\xda\x00\x02\xff\xd9"


class Repo:
    def __init__(self):
        self.path = Path(tempfile.mkdtemp(prefix="nier-privacy-"))
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.git("init", "-q")
        self.commit({"README.md": "hola\n"}, "inicio")

    def git(self, *args, author=NOREPLY):
        name, email = author.rstrip(">").split(" <")
        env = dict(self.env, GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=email,
                   GIT_COMMITTER_NAME=name, GIT_COMMITTER_EMAIL=email)
        subprocess.run(["git", "-C", str(self.path), "-c", "commit.gpgsign=false", *args],
                       env=env, check=True, capture_output=True)

    def write(self, files):
        for rel, content in files.items():
            f = self.path / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                f.write_bytes(content)
            else:
                f.write_text(content, encoding="utf-8")

    def commit(self, files, msg="cambio", author=NOREPLY):
        self.write(files)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg, author=author)

    def check(self, deny=()):
        return pc.Checker(self.path, list(deny)).run()

    def rules(self, deny=()):
        return {rule for _, rule, _ in self.check(deny)}

    def cleanup(self):
        shutil.rmtree(self.path, ignore_errors=True)


class PrivacyTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.cleanup)

    def test_clean_repo_passes(self):
        self.assertEqual(self.repo.check([FAKE_EMAIL]), [])
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = pc.main(["--repo", str(self.repo.path), "--denylist", os.devnull])
        self.assertEqual(code, 0, out.getvalue())

    def test_config_user_json(self):
        self.repo.commit({"config_USER.json": "{}"})
        self.assertIn("config_USER.json versionado", self.repo.rules())

    def test_audio(self):
        self.repo.commit({"sonidos/clic.mp3": b"ID3"})
        self.assertIn("archivo de audio", self.repo.rules())

    def test_audio_extensions(self):
        for ext in ("ogg", "wav", "flac", "m4a", "opus", "aac", "MP3"):
            self.repo.commit({f"a/pista.{ext}": b"x"})
        found = [w for w, rule, _ in self.repo.check() if rule == "archivo de audio"]
        self.assertEqual(len({w for w in found if w.startswith("árbol")}), 7, found)

    def test_audio_content_under_another_name(self):
        blobs = {
            "MP3 (ID3)": b"ID3\x04\x00" + b"\x00" * 32,
            "WAV (RIFF)": b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 24,
            "Ogg": b"OggS\x00\x02" + b"\x00" * 32,
            "FLAC": b"fLaC\x00\x00\x00\x22" + b"\x00" * 32,
            "M4A (ftyp)": b"\x00\x00\x00\x20ftypM4A \x00\x00\x02\x00" + b"\x00" * 16,
        }
        self.repo.commit({f"datos/{i}.bin": data for i, data in enumerate(blobs.values())})
        rules = self.repo.rules()
        for kind in blobs:
            self.assertIn(f"contenido de audio ({kind})", rules)

    def test_audio_content_untracked_not_ignored(self):
        self.repo.write({"musica.dat": b"OggS" + b"\x00" * 32})
        self.assertIn("contenido de audio (Ogg)", self.repo.rules())

    def test_non_audio_bytes_pass(self):
        self.repo.commit({"x.bin": b"RIFF\x00\x00\x00\x00AVI " + b"\x00" * 8,
                          "y.mp4": b"\x00\x00\x00\x20ftypisom" + b"\x00" * 8,
                          "z.json": b'{"ID3": "no"}'})
        self.assertFalse([r for r in self.repo.rules() if "audio" in r])

    def test_denylist_string_in_tree(self):
        self.repo.commit({"notas.txt": f"escribime a {FAKE_EMAIL.upper()}\n"})
        self.assertIn("dato personal de la denylist", self.repo.rules([FAKE_EMAIL]))

    def test_denylist_string_only_in_history(self):
        self.repo.commit({"notas.txt": f"{FAKE_EMAIL}\n"})
        (self.repo.path / "notas.txt").unlink()
        self.repo.commit({}, "borrado")
        found = self.repo.check([FAKE_EMAIL])
        self.assertTrue(any(w.startswith("historial") for w, r, _ in found
                            if r == "dato personal de la denylist"), found)
        self.assertFalse(any(w.startswith("árbol") for w, _, _ in found), found)

    def test_denylist_in_commit_message(self):
        self.repo.commit({"a.txt": "a"}, f"gracias {FAKE_EMAIL}")
        self.assertIn("dato personal de la denylist", self.repo.rules([FAKE_EMAIL]))

    def test_home_path(self):
        self.repo.commit({"dev/x.py": f"ROOT = '{HOME}alguien/proyecto'\n"})
        self.assertIn("ruta /home/<usuario>", self.repo.rules())

    def test_claude_tmp_path(self):
        self.repo.commit({"log.txt": f"ver {TMP}1000/s/abc\n"})
        self.assertIn("ruta /tmp/claude-<uid>", self.repo.rules())

    def test_pattern_descriptions_pass(self):
        self.repo.commit({"docs/plan.md": (
            f"nunca rutas absolutas (`{HOME}…`, `{TMP}…`), ni `{HOME}<usuario>`;\n"
            f"patrones genéricos (`{HOME}`, `{TMP}`) en el código\n")})
        self.assertEqual(self.repo.check(), [])

    def test_untracked_not_ignored_is_scanned(self):
        self.repo.write({"nuevo.txt": f"{HOME}alguien\n"})
        self.assertIn("ruta /home/<usuario>", self.repo.rules())

    def test_non_noreply_author(self):
        self.repo.commit({"a.txt": "a"}, author=f"Fulano <{FAKE_EMAIL}>")
        found = self.repo.check()
        self.assertIn("correo que no es noreply", {r for _, r, _ in found})

    def test_screenshot_without_marker(self):
        self.repo.commit({"screenshots/inicio.jpg": jpeg(b"otra cosa")})
        self.assertIn("JPEG sin el marcador Comment=nier-privacy", self.repo.rules())

    def test_screenshot_without_comment(self):
        self.repo.commit({"screenshots/inicio.jpg": jpeg()})
        self.assertIn("JPEG sin el marcador Comment=nier-privacy", self.repo.rules())

    def test_screenshot_with_marker_passes(self):
        self.repo.commit({"screenshots/inicio.jpg": jpeg(b"nier-privacy")})
        self.assertEqual(self.repo.check(), [])

    def test_png_screenshot(self):
        self.repo.commit({"screenshots/inicio.png": b"\x89PNG"})
        self.assertIn("captura que no es JPEG (no lleva el marcador de privacidad)",
                      self.repo.rules())

    def test_library_file_tracked(self):
        self.repo.commit({"shared/shots/desktop/settings/a.json": "{}"})
        rule = "archivo de la biblioteca de capturas (shared/shots/) en git"
        found = [w for w, r, _ in self.repo.check() if r == rule]
        self.assertTrue(any(w.startswith("árbol") for w in found), found)
        self.assertTrue(any(w.startswith("historial") for w in found), found)

    def test_library_file_staged_or_addable(self):
        rule = "archivo de la biblioteca de capturas (shared/shots/) en git"
        self.repo.write({"shared/shots/notes.txt": "x"})          # git add -A would take it
        self.assertIn(rule, self.repo.rules())
        self.repo.git("add", "shared/shots/notes.txt")             # staged
        self.assertIn(rule, self.repo.rules())

    def test_library_ignored_by_its_own_gitignore_passes(self):
        self.repo.write({"shared/shots/.gitignore": "*\n",
                         "shared/shots/desktop/settings/x.png": b"\x89PNG",
                         "shared/shots/desktop/settings/x.json": "{}"})
        self.assertEqual(self.repo.check(), [])

    def test_image_outside_screenshots(self):
        rule = "imagen fuera de screenshots/"
        for ext in ("png", "jpg", "jpeg", "webp", "gif", "bmp", "avif", "PNG"):
            self.repo.commit({f"bigpicture/art/x.{ext}": b"img"})
        found = {w for w, r, _ in self.repo.check() if r == rule and w.startswith("árbol")}
        self.assertEqual(len(found), 8, found)
        self.repo.commit({"screenshots/ok.jpg": jpeg(b"nier-privacy")})
        self.assertNotIn("árbol screenshots/ok.jpg", {w for w, r, _ in self.repo.check() if r == rule})

    def test_denylist_never_printed(self):
        self.repo.commit({"notas.txt": f"{FAKE_EMAIL}\n"}, author=f"Fulano <{FAKE_EMAIL}>")
        deny = self.repo.path.parent / (self.repo.path.name + ".deny")
        deny.write_text(f"# comentario\n\n{FAKE_EMAIL}\n", encoding="utf-8")
        self.addCleanup(deny.unlink)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = pc.main(["--repo", str(self.repo.path), "--denylist", str(deny)])
        text = out.getvalue() + err.getvalue()
        self.assertEqual(code, 1)
        self.assertIn("notas.txt", text)
        self.assertNotIn(FAKE_EMAIL, text.lower())
        self.assertNotIn("ficticio", text.lower())


if __name__ == "__main__":
    unittest.main()
