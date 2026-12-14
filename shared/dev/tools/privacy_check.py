"""Privacy gate for the public repo: run it before every push.

    python3 -m shared.dev.tools.privacy_check [--repo PATH] [--denylist PATH]

Exit 0 when clean, 1 when something was found, 2 when it could not run. It scans:

- the tree: tracked files plus untracked files that are not ignored (what `git add -A` would
  commit), read from disk;
- the whole history: `git log -p --all` (diffs and commit messages), every path ever
  committed, and every JPEG blob ever committed;
- every author and committer name and email.

Generic rules live here: `config_USER.json`, audio files (by extension, and in the tree also
by content: ID3, RIFF WAVE, OggS, fLaC, ftyp M4A), real home paths (`/home/` followed
by a user name), Claude scratch paths (`/tmp/claude-` followed by the uid), authors or
committers whose email is not a noreply address, JPEG screenshots without the privacy
marker (a JPEG Comment containing `nier-privacy`, written by the privacy-mode capture), any
image (png, jpg, jpeg, webp, gif, bmp, avif) outside `screenshots/` (the README gallery, the
only published images; the store images are taken from it), and any file under
`shared/shots/`, the local screenshot library (shared/dev/tools/shots.py), that git tracks or
would add.

Personal strings (real email, name, machine paths) are read from the untracked file
shared/dev/tools/privacy_denylist.local, one per line, `#` for comments, matched ignoring case. They
are never printed: a finding shows only where it is (file, commit) and a masked hint.

The path rules only match something that looks like a real path, with a user-name character
right after `/home/` and a digit right after `/tmp/claude-`. That is the narrow allowlist that
lets the plan and spec describe the patterns themselves (`/home/…`, `/home/<usuario>`,
`/tmp/claude-…`) without tripping the gate."""
import argparse
import re
import subprocess
import sys
from pathlib import Path

DENYLIST = Path("shared/dev/tools/privacy_denylist.local")
MARKER = b"nier-privacy"
AUDIO = (".mp3", ".ogg", ".wav", ".flac", ".opus", ".m4a", ".aac", ".wma")
M4A_BRANDS = (b"M4A ", b"M4B ", b"M4P ")
JPEG = (".jpg", ".jpeg")
# screenshots that are not JPEGs cannot carry the marker, so they are never published
SHOT_DIRS = ("screenshots/", ".shots/")
SHOT_EXT = (".png", ".webp", ".gif", ".bmp")
# images may only be committed under screenshots/; the screenshot library never
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif")
PUBLIC_IMAGES = "screenshots/"
LIBRARY = "shared/shots/"

# (rule name, regex, how many characters of the match may be shown before masking)
PATTERNS = (
    ("ruta /home/<usuario>", re.compile(r"/home/[A-Za-z0-9_][A-Za-z0-9_.-]*"), len("/home/") + 1),
    ("ruta /tmp/claude-<uid>", re.compile(r"/tmp/claude-[0-9]+"), len("/tmp/claude-")),
)


def mask(text, keep=1):
    return f"{text[:keep]}*** ({len(text)} car.)"


def git(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), "-c", "core.quotepath=off", *args],
                       capture_output=True, check=True)
    return r.stdout


def load_denylist(path):
    if not path.is_file():
        return None
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(line)
    return out


def audio_kind(data):
    """Name of the audio container the bytes start with (whatever the file is called), or None."""
    if data[:3] == b"ID3":
        return "MP3 (ID3)"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "WAV (RIFF)"
    if data[:4] == b"OggS":
        return "Ogg"
    if data[:4] == b"fLaC":
        return "FLAC"
    if data[4:8] == b"ftyp" and data[8:12] in M4A_BRANDS:
        return "M4A (ftyp)"
    return None


def jpeg_has_marker(data):
    """True if a JPEG Comment (COM, FF FE) segment before the image data holds MARKER."""
    if data[:2] != b"\xff\xd8":
        return False
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            return False
        kind = data[i + 1]
        if kind == 0xFF:  # fill byte
            i += 1
            continue
        if kind in (0xD9, 0xDA):  # end of image / start of scan: no more metadata
            return False
        size = int.from_bytes(data[i + 2:i + 4], "big")
        if kind == 0xFE and MARKER in data[i + 4:i + 2 + size]:
            return True
        i += 2 + size
    return False


class Checker:
    def __init__(self, repo, denylist):
        self.repo = Path(repo)
        self.deny = [d.lower() for d in (denylist or [])]
        self.findings = []
        self._seen = set()

    def add(self, where, rule, hint):
        key = (where, rule, hint)
        if key not in self._seen:
            self._seen.add(key)
            self.findings.append(key)

    # ---- rules shared by tree, history and authors
    def scan_text(self, where, text):
        for rule, rx, keep in PATTERNS:
            for m in rx.finditer(text):
                self.add(where, rule, mask(m.group(0), keep))
        low = text.lower()
        for entry in self.deny:
            if entry in low:
                self.add(where, "dato personal de la denylist", mask(entry))

    def check_path(self, where, path):
        low = path.lower()
        name = low.rsplit("/", 1)[-1]
        if name == "config_user.json":
            self.add(where, "config_USER.json versionado", path)
        if low.endswith(AUDIO):
            self.add(where, "archivo de audio", path)
        if low.endswith(SHOT_EXT) and any(d in "/" + low for d in ("/" + s for s in SHOT_DIRS)):
            self.add(where, "captura que no es JPEG (no lleva el marcador de privacidad)", path)
        if low.startswith(LIBRARY):
            self.add(where, "archivo de la biblioteca de capturas (shared/shots/) en git", path)
        if low.endswith(IMAGE_EXT) and not low.startswith(PUBLIC_IMAGES):
            self.add(where, "imagen fuera de screenshots/", path)
        self.scan_text(where, path)

    def check_jpeg(self, where, path, data):
        if path.lower().endswith(JPEG) and not jpeg_has_marker(data):
            self.add(where, "JPEG sin el marcador Comment=nier-privacy", path)

    # ---- sources
    def tree(self):
        listed = git(self.repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
        for path in sorted(set(p for p in listed.decode("utf-8", "replace").split("\0") if p)):
            where = f"árbol {path}"
            self.check_path(where, path)
            f = self.repo / path
            if not f.is_file():
                continue
            data = f.read_bytes()
            kind = audio_kind(data)
            if kind:
                self.add(where, f"contenido de audio ({kind})", path)
            self.check_jpeg(where, path, data)
            self.scan_text(where, data.decode("utf-8", "replace"))
        if git(self.repo, "ls-files", str(DENYLIST)).strip():
            self.add(f"árbol {DENYLIST}", "la denylist local está versionada", str(DENYLIST))

    def history(self):
        if not git(self.repo, "rev-parse", "--all").strip():
            return  # no commits yet
        log = git(self.repo, "log", "-p", "--all", "--no-color", "--no-ext-diff",
                  "--format=%x00commit %H%n%B").decode("utf-8", "replace")
        commit, path = "?", "(mensaje)"
        for line in log.split("\n"):
            if line.startswith("\0commit "):
                commit, path = line[8:20], "(mensaje)"
                continue
            if line.startswith("diff --git "):
                path = line.split(" b/", 1)[-1]
            self.scan_text(f"historial {commit} {path}", line)
        names = git(self.repo, "log", "--all", "--format=%x00%h", "--name-only")
        commit = "?"
        for line in names.decode("utf-8", "replace").split("\n"):
            if line.startswith("\0"):
                commit = line[1:]
            elif line:
                self.check_path(f"historial {commit}", line)
        objects = git(self.repo, "rev-list", "--objects", "--all").decode("utf-8", "replace")
        for line in objects.split("\n"):
            sha, _, path = line.partition(" ")
            if path.lower().endswith(JPEG):
                data = git(self.repo, "cat-file", "-p", sha)
                self.check_jpeg(f"historial blob {sha[:12]}", path, data)

    def authors(self):
        if not git(self.repo, "rev-parse", "--all").strip():
            return
        out = git(self.repo, "log", "--all", "--format=%h%x09%an%x09%ae%x09%cn%x09%ce")
        for line in out.decode("utf-8", "replace").splitlines():
            commit, an, ae, cn, ce = line.split("\t")
            for role, name, email in (("autor", an, ae), ("committer", cn, ce)):
                where = f"firma {commit} ({role})"
                if "noreply" not in email.lower():
                    self.add(where, "correo que no es noreply", mask(email))
                self.scan_text(where, f"{name} <{email}>")

    def run(self):
        self.tree()
        self.history()
        self.authors()
        return self.findings


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", default=".", help="raíz del repositorio (por defecto, el actual)")
    ap.add_argument("--denylist", help=f"lista local de datos personales (por defecto, <repo>/{DENYLIST})")
    args = ap.parse_args(argv)
    try:
        repo = Path(git(args.repo, "rev-parse", "--show-toplevel").decode().strip())
    except (subprocess.CalledProcessError, FileNotFoundError):
        print(f"privacy_check: {args.repo} no es un repositorio git", file=sys.stderr)
        return 2
    deny = load_denylist(Path(args.denylist) if args.denylist else repo / DENYLIST)
    if deny is None:
        print(f"privacy_check: AVISO no hay denylist local ({DENYLIST}); "
              "solo se revisan los patrones genéricos", file=sys.stderr)
    findings = Checker(repo, deny).run()
    for where, rule, hint in findings:
        print(f"{where}: {rule} → {hint}")
    if findings:
        print(f"privacy_check: {len(findings)} hallazgo(s); no publicar", file=sys.stderr)
        return 1
    print(f"privacy_check: limpio (denylist: {len(deny or [])} entradas)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
