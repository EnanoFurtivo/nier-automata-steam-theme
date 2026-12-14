#!/usr/bin/env python3
"""Regenerate a theme's store branch: a branch whose root is exactly that theme's package.

    python3 shared/dev/store_branch.py --theme bigpicture                  # checks, update refs/heads/store-bigpicture, print what to paste
    python3 shared/dev/store_branch.py --theme desktop --version v1.1      # same, after writing v1.1 into desktop/theme.json and committing it
    python3 shared/dev/store_branch.py --theme bigpicture --dry-run        # only list what would go in, change nothing

Branches: `store-bigpicture` (bigpicture/) and `store-desktop` (desktop/). Each holds the same
files as that theme's store zip (shared/dev/package.py: theme.json, css/, fonts/, art/,
LICENSE, NOTICE.txt), at its root, with the symlinked fonts/, art/ and LICENSE stored as real
files, so DeckThemes can take it with the git method (Repo URL, Commit = the SHA printed
here, Subfolder empty). Its history is separate from the development branches: each
commit's only parent is the previous commit of that store branch (the first one has none),
and the message is "Tienda: <version>".

It is built with git plumbing (hash-object, a throwaway index, write-tree, commit-tree,
update-ref), so the working tree, the real index and the checked-out branch are never
touched. Files are read from the working tree, like shared/dev/package.py, so the working tree has
to be clean (what goes to the store is what is committed). If the tree did not change, no
new commit is made and the current SHA is printed. Nothing is pushed: push the branch
(`git push origin store-<theme>`) and paste the three values it prints into deckthemes.com/submit.

--version vX.Y writes the version into the theme's theme.json and commits only that file ("Versión
vX.Y") on the current branch before building; it must be greater than the current one
(DeckThemes refuses an update with the same version).
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import package  # noqa: E402

BRANCH = package.THEMES["bigpicture"]["branch"]
ZERO = "0" * 40


def git(root, *args, env=None, input=None):
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    res = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True,
                         env=full_env, input=input)
    if res.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {res.stderr.strip()}")
    return res.stdout.strip()


def current_sha(root, branch=BRANCH):
    res = subprocess.run(["git", "-C", root, "rev-parse", "--verify", "-q", f"refs/heads/{branch}^{{commit}}"],
                         capture_output=True, text=True)
    return res.stdout.strip() or None


def checked_out_somewhere(root, branch=BRANCH):
    out = git(root, "worktree", "list", "--porcelain")
    return any(line == f"branch refs/heads/{branch}" for line in out.splitlines())


def write_tree(root, files):
    """Write the blobs and a tree for `files` (theme-relative paths) with a throwaway index."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": os.path.join(tmp, "index")}
        paths = [os.path.join(root, f) for f in files]
        shas = git(root, "hash-object", "-w", "--no-filters", "--stdin-paths",
                   input="\n".join(paths) + "\n").split()
        if len(shas) != len(files):
            raise RuntimeError("hash-object no devolvió un hash por archivo")
        index_info = "".join(f"100644 {sha}\t{rel}\n" for sha, rel in zip(shas, files))
        git(root, "update-index", "--add", "--index-info", env=env, input=index_info)
        return git(root, "write-tree", env=env)


def update_store_branch(root=package.THEME, branch=BRANCH, dry_run=False, log=print):
    """Return (sha, created). sha is None on a dry run."""
    manifest = package.load_manifest(root)
    version = manifest.get("version", "v1.0")
    files = package.collect_files(root)
    if dry_run:
        log(f"{len(files)} archivos irían a la rama {branch} ({version}):")
        for f in files:
            log(f"  {f}")
        return None, False
    if checked_out_somewhere(root, branch):
        raise RuntimeError(f"la rama {branch} está abierta en un worktree; no la actualizo")
    tree = write_tree(root, files)
    parent = current_sha(root, branch)
    if parent and git(root, "rev-parse", f"{parent}^{{tree}}") == tree:
        log(f"{branch} ya tiene este contenido: {parent}")
        return parent, False
    args = ["commit-tree", tree, "-m", f"Tienda: {version}"]
    if parent:
        args += ["-p", parent]
    sha = git(root, *args)
    git(root, "update-ref", "-m", f"store_branch: {version}", f"refs/heads/{branch}", sha, parent or ZERO)
    log(f"{branch} -> {sha} (Tienda: {version}, {len(files)} archivos)")
    return sha, True


VERSION_RE = re.compile(r"^v\d+(\.\d+){1,2}$")


def version_key(v):
    return tuple(int(x) for x in v[1:].split("."))


def check_version(new, current):
    if not VERSION_RE.match(new) or len(new) > package.MAX_VERSION:
        raise RuntimeError(f"versión {new!r}: usá el formato v1.1 o v1.1.0")
    if VERSION_RE.match(current or "") and version_key(new) <= version_key(current):
        raise RuntimeError(f"{new} no es mayor que la versión actual {current}")


def bump_version(root, version):
    """Write `version` into theme.json (only that line) and commit just that file."""
    check_version(version, package.load_manifest(root).get("version", ""))
    path = os.path.join(root, "theme.json")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    new, n = re.subn(r'("version"\s*:\s*)"[^"]*"', lambda m: f'{m.group(1)}"{version}"', text, count=1)
    if n != 1:
        raise RuntimeError("no encuentro version en theme.json")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(new)
    git(root, "commit", "-q", "-m", f"Versión {version}", "--", "theme.json")


def repo_url(root):
    """Public https URL of origin (what DeckThemes clones)."""
    url = git(root, "remote", "get-url", "origin")
    m = re.match(r"^(?:git@github\.com:|ssh://git@github\.com/|https://github\.com/)([^/]+/[^/]+?)(?:\.git)?/?$", url)
    return f"https://github.com/{m.group(1)}" if m else url


def paste_values(root, sha):
    return [
        ("Repo URL", repo_url(root)),
        ("Commit ID", sha),
        ("Subfolder", "(vacío)"),
    ]


def release(root=package.THEME, version=None, dry_run=False, log=print, branch=BRANCH):
    """Checks, optional version bump, store branch. Returns the store SHA (None on dry run)."""
    if not dry_run and git(root, "status", "--porcelain"):
        raise RuntimeError("hay cambios sin commitear: la rama store tiene que salir de lo commiteado")
    if version and not dry_run:
        errors, _ = package.run(root, check_only=True, log=log)
        if errors:
            raise RuntimeError("package.py encontró problemas")
        bump_version(root, version)
    elif version:
        check_version(version, package.load_manifest(root).get("version", ""))
        log(f"(con --version escribiría {version} en theme.json y lo commitearía)")
    errors, _ = package.run(root, check_only=True, log=log)
    if errors:
        raise RuntimeError("package.py encontró problemas")
    sha, _ = update_store_branch(root, branch=branch, dry_run=dry_run, log=log)
    if sha:
        log("")
        log("Para deckthemes.com/submit (CSS Loader, método Git), después de")
        log(f"git push origin {branch}:")
        for label, value in paste_values(root, sha):
            log(f"  {label:<10} {value}")
    return sha


def main(argv=None):
    ap = argparse.ArgumentParser(description="Regenera la rama store-<tema> con el tema empaquetado.")
    ap.add_argument("--theme", required=True, choices=sorted(package.THEMES), help="qué tema")
    ap.add_argument("--version", help="versión nueva (v1.1): se escribe en theme.json y se commitea")
    ap.add_argument("--dry-run", action="store_true", help="solo mostrar qué entraría, sin cambiar nada")
    args = ap.parse_args(argv)
    try:
        release(package.theme_dir(args.theme), version=args.version, dry_run=args.dry_run,
                branch=package.THEMES[args.theme]["branch"])
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
