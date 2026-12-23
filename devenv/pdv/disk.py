"""What a workspace's checkout and home volume hold on disk, for `pdv du` and `pdv clean` (D80).

One `du -sk` run measures every path, the main checkout's pnpm store first
and each checkout's root last. du counts a hard-linked file once per run, at
the first path that reaches it, so a store file a copy shares counts in the
main checkout's row, and a checkout's root shows only what no category took.
"""

import glob
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import store

# Category -> glob patterns relative to the checkout, in the order they are measured.
CATEGORIES: dict[str, tuple[str, ...]] = {
    "pnpm-store": (store.STORE,),
    "node_modules": (),  # store.module_folders
    "wasm": ("render-wasm/target",),
    "caches": ("*/.shadow-cljs", ".shadow-cljs", ".cpcache", "*/.cpcache", ".lsp/.cache",
               ".clj-kondo/.cache"),
    "build": ("frontend/resources/public/js", "frontend/target", "exporter/target"),
    "logs": (".devenv/logs", "backend/logs"),
    "worktrees": (".worktrees",),
    "tmp": ("tmp",),
    "git": (".git",),
}
OTHER = "other"
HOME = "home volume"


def category_paths(checkout: Path, name: str) -> list[Path]:
    if name == "node_modules":
        return store.module_folders(checkout)
    found = []
    for pattern in CATEGORIES[name]:
        found += [Path(p) for p in sorted(glob.glob(str(checkout / pattern))) if Path(p).exists()]
    return found


@dataclass
class Usage:
    name: str
    checkout: Path
    linked: bool
    kb: dict[str, int] = field(default_factory=dict)
    home_bytes: int | None = None

    @property
    def checkout_kb(self) -> int:
        return sum(self.kb.values())

    def as_dict(self) -> dict:
        return {"name": self.name, "checkout": str(self.checkout), "linked": self.linked,
                "checkout_bytes": self.checkout_kb * 1024,
                "categories": {k: v * 1024 for k, v in self.kb.items()}, "home_volume_bytes": self.home_bytes}


def measure(run, workspaces: list[tuple[str, Path, bool]], main_store: Path | None) -> tuple[list[Usage], int]:
    """Sizes of each workspace's categories, with one du run over every path.

    The main checkout's store goes first. When ws0 is not among `workspaces`, its size
    comes back apart: the part of the copies' stores they share with it.
    """
    operands: list[str] = []
    owner: dict[str, tuple[int, str]] = {}

    def add(path: Path, index: int, category: str):
        key = str(path)
        if key not in owner and path.exists():
            owner[key] = (index, category)
            operands.append(key)

    if main_store is not None:
        main_index = next((i for i, (_, path, _) in enumerate(workspaces) if main_store.parent == path), -1)
        add(main_store, main_index, "pnpm-store")
    for i, (_, checkout, _) in enumerate(workspaces):
        for category in CATEGORIES:
            for path in category_paths(checkout, category):
                add(path, i, category)
    for i, (_, checkout, _) in enumerate(workspaces):
        add(checkout, i, OTHER)
    usages = [Usage(name, checkout, linked, {c: 0 for c in [*CATEGORIES, OTHER]})
              for name, checkout, linked in workspaces]
    apart = 0
    if operands:
        r = run(["du", "-sk", *operands], capture=True)
        for line in r.stdout.splitlines():
            size, _, path = line.partition("\t")
            if path in owner and size.isdigit():
                index, category = owner[path]
                if index < 0:
                    apart += int(size)
                else:
                    usages[index].kb[category] += int(size)
    return usages, apart


_UNITS = {"B": 1, "kB": 1000, "KB": 1000, "MB": 1000 ** 2, "GB": 1000 ** 3, "TB": 1000 ** 4}


def parse_size(text: str) -> int | None:
    m = re.fullmatch(r"([\d.]+)\s*([kKMGT]?B)", text.strip())
    return int(float(m.group(1)) * _UNITS[m.group(2)]) if m else None


def volume_sizes(docker) -> dict[str, int]:
    """Each Docker volume's size, from `docker system df -v`; empty when Docker cannot say."""
    r = docker.run(["docker", "system", "df", "-v"], capture=True)
    sizes, inside = {}, False
    for line in r.stdout.splitlines() if r.ok else []:
        if line.startswith("VOLUME NAME"):
            inside = True
            continue
        if inside:
            if not line.strip():
                break
            parts = line.split()
            size = parse_size(parts[-1]) if len(parts) >= 2 else None
            if size is not None:
                sizes[parts[0]] = size
    return sizes


# --- clean

# What `pdv clean` removes: only what a start rebuilds or downloads again. `.git`, `tmp/`,
# worktrees and `backend/assets` hold work and are never among them.
CLEANABLE = ("wasm-old", "wasm", "caches", "node_modules", "logs", "downloads")
# A running service uses these; the workspace must be stopped first.
NEEDS_STOPPED = frozenset({"wasm", "caches", "node_modules", "downloads"})
# The renderer's current build folders (`render-wasm/_build_env`: target/$RENDER_TARGET).
WASM_CURRENT = ("frontend", "exporter")
# The backend's log4j files being written; its rolled ones are main-N.log.
LIVE_LOGS = ("main-latest.log", "main.log")
# The home volume's download caches, as the container sees them.
HOME = "/home/penpot"
DOWNLOADS = (".cargo/registry", ".cache/ms-playwright", ".cache/pnpm", ".npm/_cacache", ".m2/repository",
             ".local/share/pnpm/store")


def clean_paths(checkout: Path, category: str) -> list[Path]:
    """The checkout's paths `clean CATEGORY` removes; `downloads` is the home volume's (`DOWNLOADS`)."""
    if category == "wasm-old":
        target = checkout / "render-wasm" / "target"
        return sorted(p for p in target.iterdir()
                      if p.is_dir() and not p.is_symlink() and p.name not in WASM_CURRENT) if target.is_dir() else []
    if category == "wasm":
        return category_paths(checkout, "wasm")
    if category in ("caches", "node_modules"):
        return category_paths(checkout, category)
    if category == "logs":
        rotated = sorted(Path(p) for p in glob.glob(str(checkout / ".devenv" / "logs" / "*.log.1")))
        backend = checkout / "backend" / "logs"
        old = sorted(p for p in backend.iterdir() if p.name not in LIVE_LOGS) if backend.is_dir() else []
        return rotated + old
    return []
