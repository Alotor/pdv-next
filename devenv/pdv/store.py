"""The pnpm store of a copy, linked to the main checkout's on the host (spike 0.22, D79, D80).

pnpm's store is `<checkout>/.pnpm-store/vN/`: `files/`, named by their
content's hash and never rewritten, `index.db`, a SQLite index installs
rewrite, and `projects/`. A copy's container mounts only its checkout, and
hard links do not cross mount points, so the links are made here, on the
host, where both stores are one file system: `files/` linked, `index.db`
copied. pnpm in the container then links `node_modules` from the copy's
own store as before.
"""

import errno
import hashlib
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

STORE = ".pnpm-store"


@dataclass
class Outcome:
    linked: int = 0         # files now shared with the source store
    kb: int = 0             # their size, which the copy no longer pays
    already: int = 0        # files that were links already
    refused: int = 0        # files the file system would not link or replace
    other_fs: bool = False  # the stores are on two file systems: nothing done
    modules: int = 0        # files of node_modules folders linked to the main store's

    def add(self, other: "Outcome") -> "Outcome":
        return Outcome(self.linked + other.linked, self.kb + other.kb, self.already + other.already,
                       self.refused + other.refused, self.other_fs or other.other_fs,
                       self.modules + other.modules)

    def summary(self, label: str, dry_run: bool = False) -> str:
        shared = f"{self.linked} files of its pnpm store"
        if self.modules:
            shared += f" and {self.modules} of its node_modules"
        text = f"[{label}] {'would link' if dry_run else 'linked'} {shared} to the main checkout's store, " \
               f"{'which would free' if dry_run else 'freeing'} {self.kb / 1024 / 1024:.1f} GiB; " \
               f"{self.already} store files were shared already"
        if self.refused:
            text += f"; {self.refused} could not be linked (another owner, as with rootless Docker)"
        return text + "."


def versions(store: Path) -> list[Path]:
    """The store's layout folders (`v11`, ...), each with a `files/`."""
    if not store.is_dir():
        return []
    return sorted(p for p in store.iterdir() if p.name.startswith("v") and (p / "files").is_dir())


def same_fs(a: Path, b: Path) -> bool:
    try:
        return a.stat().st_dev == b.stat().st_dev
    except OSError:
        return False


def link_new(source: Path, target: Path) -> Outcome:
    """Makes `target`, a store that does not exist, from `source`'s files and a copy of its index.

    All or nothing: when one file cannot be linked, what was made is removed and the
    store is left to pnpm, as before.
    """
    out = Outcome()
    layouts = versions(source)
    if not layouts:
        return out
    if not same_fs(source, target.parent):
        out.other_fs = True
        return out
    try:
        for layout in layouts:
            dest = target / layout.name
            for root, _, files in os.walk(layout / "files"):
                into = dest / "files" / Path(root).relative_to(layout / "files")
                into.mkdir(parents=True, exist_ok=True)
                for name in files:
                    path = Path(root) / name
                    os.link(path, into / name)
                    out.linked += 1
                    out.kb += path.lstat().st_blocks // 2
            if (layout / "index.db").is_file():
                shutil.copy2(layout / "index.db", dest / "index.db")
    except OSError as e:
        if target.exists():
            shutil.rmtree(target)
        if e.errno == errno.EXDEV:
            return Outcome(other_fs=True)
        return Outcome(refused=1)
    return out


def dedupe(source: Path, target: Path, dry_run: bool = False) -> Outcome:
    """Replaces the files of `target` that `source` holds at the same path, with the same size, by links.

    `index.db` and `projects/` are not touched: the names are the same content, so the
    index stays true. Each replacement is a link under a temporary name, then a rename,
    so a running install sees one file or the other.
    """
    out = Outcome()
    if not same_fs(source, target):
        out.other_fs = True
        return out
    for layout in versions(target):
        theirs = source / layout.name / "files"
        if not theirs.is_dir():
            continue
        for root, _, files in os.walk(layout / "files"):
            rel = Path(root).relative_to(layout / "files")
            for name in files:
                mine, original = Path(root) / name, theirs / rel / name
                try:
                    a, b = mine.lstat(), original.lstat()
                except OSError:
                    continue
                if a.st_ino == b.st_ino:
                    out.already += 1
                    continue
                if a.st_size != b.st_size or not os.path.isfile(original):
                    continue
                if not dry_run:
                    try:
                        _replace(original, mine)
                    except OSError as e:
                        if e.errno == errno.EXDEV:
                            out.other_fs = True
                            return out
                        out.refused += 1
                        continue
                out.linked += 1
                out.kb += a.st_blocks // 2
    return out


def _replace(original: Path, mine: Path) -> None:
    temporary = mine.with_name(f".{mine.name}.pdv-link")
    try:
        os.link(original, temporary)
        os.replace(temporary, mine)
    except OSError:
        if temporary.exists():
            temporary.unlink()
        raise


# Folders under a checkout where no node_modules worth relinking lives.
_SKIP = {".git", STORE, ".worktrees", "target", ".shadow-cljs", ".cpcache", ".lsp", ".clj-kondo", ".devenv"}


def module_folders(checkout: Path, depth: int = 4) -> list[Path]:
    """The checkout's `node_modules` folders, the outermost of each tree."""
    found = []
    for root, dirs, _ in os.walk(checkout):
        level = len(Path(root).relative_to(checkout).parts)
        if "node_modules" in dirs:
            found.append(Path(root) / "node_modules")
        dirs[:] = [] if level >= depth else [d for d in dirs if d not in _SKIP and d != "node_modules"]
    return sorted(found)


def relink_modules(source: Path, checkout: Path, dry_run: bool = False) -> Outcome:
    """Links each file of the checkout's node_modules to the main store's file with its content.

    pnpm hard-links node_modules from the store, so after a dedupe they still hold the
    copy's old files. A store file's name is its content's SHA-512 (`files/ab/cdef…`,
    `-exec` when executable), which finds the main store's twin without any index.
    """
    out = Outcome()
    layouts = versions(source)
    if not layouts:
        return out
    files = layouts[-1] / "files"
    for folder in module_folders(checkout):
        for root, _, names in os.walk(folder):
            for name in names:
                mine = Path(root) / name
                try:
                    st = mine.lstat()
                except OSError:
                    continue
                if not os.path.isfile(mine) or os.path.islink(mine):
                    continue
                with open(mine, "rb") as f:
                    digest = hashlib.file_digest(f, "sha512").hexdigest()
                twin = files / digest[:2] / (digest[2:] + ("-exec" if st.st_mode & 0o111 else ""))
                try:
                    theirs = twin.lstat()
                except OSError:
                    continue
                if theirs.st_ino == st.st_ino or theirs.st_size != st.st_size:
                    continue
                if not dry_run:
                    try:
                        _replace(twin, mine)
                    except OSError as e:
                        if e.errno == errno.EXDEV:
                            out.other_fs = True
                            return out
                        out.refused += 1
                        continue
                out.modules += 1
                if st.st_nlink == 1:
                    out.kb += st.st_blocks // 2
    return out


def share(source_checkout: Path, target_checkout: Path, label: str) -> None:
    """At a copy: link a new store, or dedupe the one a `--sync` found, and say what it gave."""
    source, target = source_checkout / STORE, target_checkout / STORE
    if not versions(source):
        return
    if target.exists():
        out = dedupe(source, target)
        if not out.other_fs:
            out = out.add(relink_modules(source, target_checkout))
    else:
        out = link_new(source, target)
    if out.other_fs:
        print(f"[{label}] note: its checkout is on another file system than {source_checkout}; "
              "its pnpm store fills on its own, as before.")
    elif out.refused and not target.exists():
        print(f"[{label}] note: the main checkout's pnpm store could not be linked (files of another owner, "
              "as with rootless Docker); this copy's fills on its own, as before.")
    elif out.linked or out.refused:
        print(out.summary(label))
