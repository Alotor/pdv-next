"""Worktrees of a workspace's checkout, in a folder beside it (D53, D54).

The worktrees of a checkout C are `<C>-worktrees/NAME`, and pdv mounts that
folder beside the checkout in the workspace's container, at
`/home/penpot/<C's name>-worktrees`. They are made with relative paths, so
git reads them from the host and from the container; that takes git 2.48 or
later on both sides. A worktree's path back to its checkout names the
checkout's folder, so the container also sees the checkout at
`/home/penpot/<C's name>` when that name is not `penpot`.
"""

import re
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

from . import config_js, image
from .command import PdvError
from .context import copy_number

# The oldest git that reads worktrees made with --relative-paths.
MIN_GIT = (2, 48)
# The container's home, where the checkout and its worktrees' folder are mounted.
CONTAINER_HOME = "/home/penpot"
# The checkout as the container sees it.
CONTAINER_CHECKOUT = f"{CONTAINER_HOME}/penpot"
# The nginx snippet select-worktree writes with the served checkout.
SERVED_CONFIG = "/etc/nginx/penpot-checkout.conf"
# pdv's compose files: the worktrees' folder, and the checkout under its own name.
COMPOSE_FILE = Path(__file__).parent / "files" / "docker-compose.worktrees.yml"
ALIAS_FILE = Path(__file__).parent / "files" / "docker-compose.worktrees-alias.yml"
# The pnpm store every module's pnpm-workspace.yaml names, at the checkout's root.
STORE = ".pnpm-store"
# The frontend's compile cache and the stamp that says which inputs built it.
CACHE = ["frontend/.shadow-cljs", ".devenv/run/frontend-shadow.stamp"]
# The renderer's build output, usable when render-wasm/ is the same.
RENDERER_OUTPUT = ["frontend/resources/public/js/render-wasm.*", "frontend/src/app/render_wasm/api/shared.js",
                   "exporter/src/app/wasm/shared.js"]
# A worktree's name: one folder, as select-worktree accepts it.
NAME = re.compile(r"[A-Za-z0-9._-]+")


def folder_of(checkout: Path) -> Path:
    """The folder of a checkout's worktrees: beside it, named after it."""
    checkout = checkout.resolve()
    return checkout.parent / f"{checkout.name}-worktrees"


@dataclass(frozen=True)
class Mount:
    """What a container needs for a checkout's worktrees: their folder, and the checkout under its own name."""

    folder: Path
    target: str
    checkout: Path
    alias: str | None


def mount(checkout: Path) -> Mount | None:
    """The mounts for `checkout`'s worktrees, when their folder exists."""
    checkout = checkout.resolve()
    folder = folder_of(checkout)
    if not folder.is_dir():
        return None
    lay = Layout(checkout, 0)
    return Mount(folder, lay.target, checkout, lay.alias)


@dataclass(frozen=True)
class Layout:
    checkout: Path
    n: int

    @property
    def folder(self) -> Path:
        return folder_of(self.checkout)

    @property
    def target(self) -> str:
        return f"{CONTAINER_HOME}/{self.folder.name}"

    @property
    def alias(self) -> str | None:
        """Where the container also mounts the checkout, under its own name; None when that is ~/penpot."""
        path = f"{CONTAINER_HOME}/{self.checkout.name}"
        return None if path == CONTAINER_CHECKOUT else path

    @property
    def flag(self) -> str:
        return "" if self.n == 0 else f" --ws {self.n}"

    def path(self, name: str) -> Path:
        return self.folder / name

    def container_path(self, path: Path) -> str:
        return f"{self.target}/{path.name}"


@dataclass(frozen=True)
class WorktreeRow:
    name: str
    path: str
    branch: str | None
    head: str
    changes: bool
    stale: bool
    served: bool
    size_kib: int | None

    def as_dict(self) -> dict:
        return asdict(self)


def git(ctx, *args: str, cwd: Path):
    return ctx.run(["git", "-C", str(cwd), *args], capture=True)


def layout(ctx) -> Layout:
    """The checkout whose worktrees pdv acts on, and its workspace; from a worktree, its checkout's."""
    r = git(ctx, "rev-parse", "--path-format=absolute", "--git-common-dir", cwd=ctx.checkout)
    if not r.ok:
        raise PdvError(f"{ctx.checkout} is not a git checkout: {r.stderr.strip()}")
    main = Path(r.stdout.strip()).parent.resolve()
    return Layout(main, copy_number(main, ctx.workspaces_dir) or 0)


def git_version(text: str) -> tuple[int, int] | None:
    m = re.search(r"git version (\d+)\.(\d+)", text)
    return (int(m.group(1)), int(m.group(2))) if m else None


def show(version: tuple[int, int] | None) -> str:
    return "an unknown git" if version is None else f"git {version[0]}.{version[1]}"


def check_git(ctx, lay: Layout) -> None:
    """Refuses unless the host and the workspace's container, or its image, have git 2.48 or later.

    One relative worktree makes an older git refuse the whole repository.
    A running container must also mount the worktrees' folder: without it,
    git there takes the worktrees for stale, and `git worktree prune`
    removes them. The folder is made then, so a recreate mounts it.
    """
    need = f"worktrees with relative paths need git {MIN_GIT[0]}.{MIN_GIT[1]} or later"
    host = git_version(ctx.run(["git", "--version"], capture=True).stdout)
    if host is None or host < MIN_GIT:
        raise PdvError(f"the host has {show(host)}; {need}")
    docker = ctx.docker
    container = ctx.instance(lay.n).container
    if docker.state(container) == "running":
        mounted = docker.mount_source(container, lay.target)
        alias = None if lay.alias is None else docker.mount_source(container, lay.alias)
        if (mounted is None or Path(mounted).resolve() != lay.folder
                or (lay.alias is not None and (alias is None or Path(alias).resolve() != lay.checkout))):
            lay.folder.mkdir(parents=True, exist_ok=True)
            raise PdvError(f"ws{lay.n}'s container does not mount {lay.folder} and the checkout beside it, so "
                           f"git there could not read the worktree; recreate it to mount them: "
                           f"pdv ws start{lay.flag} --recreate")
        where = f"ws{lay.n}'s container"
        found = git_version(docker.exec(container, "git", "--version", capture=True).stdout)
    else:
        where = image.name(ctx.host.devenv_tag)
        if not docker.image_exists(where):
            raise PdvError(f"{where} is not here, so pdv cannot tell its git version; pull or build it first")
        found = git_version(ctx.run(["docker", "run", "--rm", "--entrypoint", "git", where, "--version"],
                                    capture=True).stdout)
    if found is None or found < MIN_GIT:
        raise PdvError(f"{where} has {show(found)}; {need} on both sides, or git in the container stops "
                       f"reading the repository. Start ws{lay.n} from an image with a newer git (DEVENV_TAG).")


def check_name(lay: Layout, name: str) -> Path:
    """The new worktree's path, once `name` is one a worktree can take."""
    if not NAME.fullmatch(name) or name in (".", "..") or name == STORE:
        raise PdvError(f"'{name}' is not a worktree name: letters, digits, '.', '_' and '-' only", 2)
    path = lay.path(name)
    if path.exists():
        raise PdvError(f"{path} exists already", 1)
    return path


def add_argv(lay: Layout, path: Path, ref: str | None, branch: str | None) -> list[str]:
    argv = ["git", "-C", str(lay.checkout), "worktree", "add", "--relative-paths"]
    if branch:
        argv += ["-b", branch]
    return argv + [str(path)] + ([ref] if ref else [])


def copy_path(ctx, source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        r = ctx.run(["cp", "-a", "--reflink=auto", str(source), str(target)], capture=True)
        if not r.ok:
            raise PdvError(f"could not copy {source}: {r.stderr.strip()}")
    else:
        shutil.copy2(source, target)


def renderer_matches(ctx, lay: Layout, path: Path) -> bool:
    """Whether the worktree's render-wasm/ is the one the checkout's output was built from."""
    ours = git(ctx, "rev-parse", "HEAD:render-wasm", cwd=lay.checkout)
    theirs = git(ctx, "rev-parse", "HEAD:render-wasm", cwd=path)
    changed = git(ctx, "status", "--porcelain", "--", "render-wasm", cwd=lay.checkout)
    return ours.ok and theirs.ok and ours.stdout == theirs.stdout and changed.ok and not changed.stdout.strip()


def prepare(ctx, lay: Layout, path: Path) -> list[str]:
    """Gives the worktree the folder's pnpm store and what the checkout has built; one note per step.

    The store is linked, not set: every pnpm install in the worktree, an
    agent's own included, then hard-links from the one store, which shares
    the worktrees' mount.
    """
    (lay.folder / STORE).mkdir(exist_ok=True)
    (path / STORE).symlink_to(Path("..") / STORE)
    notes = [f"pnpm installs from the worktrees' shared store, {lay.folder / STORE}"]
    flags = lay.checkout / config_js.PATH
    if flags.is_file():
        copy_path(ctx, flags, path / config_js.PATH)
    cache = [rel for rel in CACHE if (lay.checkout / rel).exists()]
    for rel in cache:
        copy_path(ctx, lay.checkout / rel, path / rel)
    notes.append("frontend compile cache copied from the checkout; the first build compiles what differs"
                 if cache else "no frontend compile cache in the checkout; the first build starts cold")
    outputs = [f for pattern in RENDERER_OUTPUT for f in sorted(lay.checkout.glob(pattern))]
    if outputs and renderer_matches(ctx, lay, path):
        for f in outputs:
            copy_path(ctx, f, path / f.relative_to(lay.checkout))
        notes.append("renderer output copied from the checkout")
    else:
        notes.append("renderer not copied (render-wasm/ differs or is not built); "
                     "the first frontend build builds it")
    return notes


def parse_list(text: str) -> list[dict]:
    """`git worktree list --porcelain`, one dict per worktree, the checkout first."""
    entries, entry = [], {}
    for line in text.splitlines() + [""]:
        if not line:
            if entry:
                entries.append(entry)
            entry = {}
            continue
        key, _, value = line.partition(" ")
        entry[key] = value
    return entries


def served(ctx, lay: Layout) -> str | None:
    """The container path the workspace's nginx serves, or None when it is not running."""
    docker = ctx.docker
    container = ctx.instance(lay.n).container
    if docker.state(container) != "running":
        return None
    r = docker.exec(container, "cat", SERVED_CONFIG, capture=True)
    m = re.search(r'set \$penpot_checkout "([^"]+)"', r.stdout) if r.ok else None
    return m.group(1) if m else CONTAINER_CHECKOUT


def sizes(ctx, lay: Layout, paths: list[Path]) -> dict[Path, int]:
    """KiB each path adds on disk, packages shared through the folder's pnpm store left out.

    One `du` counts a file with several links once, in the first argument
    that reaches it, so the store goes first.
    """
    store = lay.folder / STORE
    args = ([str(store)] if store.is_dir() else []) + [str(p) for p in paths]
    r = ctx.run(["du", "-sk", *args], capture=True) if paths else None
    found = {}
    for line in r.stdout.splitlines() if r else []:
        kib, _, where = line.partition("\t")
        if kib.isdigit():
            found[Path(where)] = int(kib)
    return found


def repair(ctx, lay: Layout) -> list[str]:
    """Fixes the worktrees in the folder that were made with plain git; one line per fix.

    A worktree made in the container from ~/penpot records its way back to
    the checkout through `penpot`, which the host calls by its own name;
    `git worktree repair` on the host rewrites it with that name, which the
    container mounts too. A worktree without the link to the folder's pnpm
    store gets it, unless it has a store of its own already.
    """
    paths = sorted(d for d in lay.folder.iterdir() if (d / ".git").is_file()) if lay.folder.is_dir() else []
    fixed = []
    if paths:
        r = git(ctx, "worktree", "repair", *map(str, paths), cwd=lay.checkout)
        fixed += [line.removeprefix("repair: ") for line in (r.stdout + r.stderr).splitlines()
                  if line.startswith("repair: ")]
    for path in paths:
        link = path / STORE
        if not link.exists() and not link.is_symlink():
            link.symlink_to(Path("..") / STORE)
            fixed.append(f"linked to the shared pnpm store: {path}")
    return fixed


def entries(ctx, lay: Layout) -> list[dict]:
    """The checkout's worktrees, from git, the checkout itself left out."""
    r = git(ctx, "worktree", "list", "--porcelain", cwd=lay.checkout)
    if not r.ok:
        raise PdvError(f"git worktree list failed: {r.stderr.strip()}")
    return parse_list(r.stdout)[1:]


def rows(ctx, lay: Layout, with_sizes: bool = True) -> list[WorktreeRow]:
    found_entries = entries(ctx, lay)
    paths = [Path(e["worktree"]) for e in found_entries]
    disk = sizes(ctx, lay, [p for p in paths if p.is_dir()]) if with_sizes else {}
    serving = served(ctx, lay)
    found = []
    for entry, path in zip(found_entries, paths):
        inside = path.parent == lay.folder
        stale = "prunable" in entry
        changes = False
        if not stale:
            status = git(ctx, "status", "--porcelain", cwd=path)
            changes = status.ok and bool(status.stdout.strip())
        branch = entry.get("branch", "").removeprefix("refs/heads/") or None
        found.append(WorktreeRow(
            name=path.name if inside else str(path), path=str(path), branch=branch,
            head=entry.get("HEAD", "")[:10], changes=changes, stale=stale,
            served=inside and serving == lay.container_path(path), size_kib=disk.get(path)))
    return found


def forget_relative_paths(ctx, lay: Layout) -> bool:
    """With no worktree left, makes the repository readable by git older than 2.48 again."""
    if entries(ctx, lay):
        return False
    return git(ctx, "config", "--unset", "extensions.relativeWorktrees", cwd=lay.checkout).ok


def has_worktrees(checkout: Path) -> bool:
    """Whether the checkout's .git records any worktree; a copy's --sync would replace those records."""
    records = checkout / ".git" / "worktrees"
    return records.is_dir() and any(records.iterdir())
