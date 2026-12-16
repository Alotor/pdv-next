"""Worktrees beside ws0's checkout, in its workdir (D53).

The main checkout is `<workdir>/penpot`, as workdir mode needs, and each
worktree is `<workdir>/worktrees/NAME`. They are made with relative paths,
so git reads them from the host and from the container, where the workdir
is mounted at another path; that takes git 2.48 or later on both sides.
"""

import re
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

from . import config_js, image
from .command import PdvError

# The oldest git that reads worktrees made with --relative-paths.
MIN_GIT = (2, 48)
# The checkout's folder in the workdir, as workdir mode needs it.
CHECKOUT_NAME = "penpot"
# The worktrees' folder in the workdir; select-worktree looks there too.
FOLDER = "worktrees"
# The workdir as the container sees it.
CONTAINER_WORKDIR = "/home/penpot/workdir"
# The checkout as the container sees it, outside the workdir.
CONTAINER_CHECKOUT = "/home/penpot/penpot"
# The nginx snippet select-worktree writes with the served checkout.
SERVED_CONFIG = "/etc/nginx/penpot-checkout.conf"
# pnpm's setting for its store, which wins over the repository's storeDir.
STORE_VARIABLE = "pnpm_config_store_dir"
# The one pnpm store of the workdir, on the same mount as every checkout in it.
STORE = ".pnpm-store"
# The frontend's compile cache and the stamp that says which inputs built it.
CACHE = ["frontend/.shadow-cljs", ".devenv/run/frontend-shadow.stamp"]
# The renderer's build output, usable when render-wasm/ is the same.
RENDERER_OUTPUT = ["frontend/resources/public/js/render-wasm.*", "frontend/src/app/render_wasm/api/shared.js",
                   "exporter/src/app/wasm/shared.js"]
# A worktree's name: one folder, as select-worktree accepts it.
NAME = re.compile(r"[A-Za-z0-9._-]+")


@dataclass(frozen=True)
class Layout:
    checkout: Path
    workdir: Path

    @property
    def folder(self) -> Path:
        return self.workdir / FOLDER

    def path(self, name: str) -> Path:
        return self.folder / name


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


def store_env() -> tuple[str, str]:
    """The session variable that sends every pnpm install in the workdir to its one store."""
    return STORE_VARIABLE, f"{CONTAINER_WORKDIR}/{STORE}"


def git(ctx, *args: str, cwd: Path):
    return ctx.run(["git", "-C", str(cwd), *args], capture=True)


def layout(ctx) -> Layout:
    """The main checkout and its workdir, found from the checkout pdv runs from, a worktree included."""
    if ctx.copy is not None:
        raise PdvError(f"worktrees live beside ws0's checkout, in its workdir; {ctx.checkout} is "
                       f"ws{ctx.copy}'s copy", 2)
    r = git(ctx, "rev-parse", "--path-format=absolute", "--git-common-dir", cwd=ctx.checkout)
    if not r.ok:
        raise PdvError(f"{ctx.checkout} is not a git checkout: {r.stderr.strip()}")
    main = Path(r.stdout.strip()).parent
    if main.name != CHECKOUT_NAME:
        raise PdvError(f"worktrees live in the workdir around the checkout, and workdir mode needs the "
                       f"checkout at DIR/{CHECKOUT_NAME}; {main} is not", 2)
    return Layout(main, main.parent)


def git_version(text: str) -> tuple[int, int] | None:
    m = re.search(r"git version (\d+)\.(\d+)", text)
    return (int(m.group(1)), int(m.group(2))) if m else None


def show(version: tuple[int, int] | None) -> str:
    return "an unknown git" if version is None else f"git {version[0]}.{version[1]}"


def check_git(ctx, lay: Layout) -> None:
    """Refuses unless the host and ws0's container, or the image it would start, have git 2.48 or later.

    One relative worktree makes an older git refuse the whole repository.
    A running ws0 must also mount the workdir: without it, git there takes
    the worktrees for stale, and `git worktree prune` removes them.
    """
    need = f"worktrees with relative paths need git {MIN_GIT[0]}.{MIN_GIT[1]} or later"
    host = git_version(ctx.run(["git", "--version"], capture=True).stdout)
    if host is None or host < MIN_GIT:
        raise PdvError(f"the host has {show(host)}; {need}")
    docker = ctx.docker
    container = ctx.instance(0).container
    if docker.state(container) == "running":
        mounted = docker.mount_source(container, CONTAINER_WORKDIR)
        if mounted is None or Path(mounted).resolve() != lay.workdir.resolve():
            raise PdvError(f"ws0 runs without {lay.workdir} as its workdir, so git there would take the "
                           f"worktree for stale; restart it: pdv ws start --workdir {lay.workdir} --recreate")
        where = "ws0's container"
        found = git_version(docker.exec(container, "git", "--version", capture=True).stdout)
    else:
        where = image.name(ctx.host.devenv_tag)
        if not docker.image_exists(where):
            raise PdvError(f"{where} is not here, so pdv cannot tell its git version; pull or build it first")
        found = git_version(ctx.run(["docker", "run", "--rm", "--entrypoint", "git", where, "--version"],
                                    capture=True).stdout)
    if found is None or found < MIN_GIT:
        raise PdvError(f"{where} has {show(found)}; {need} on both sides, or git in the container stops "
                       "reading the repository. Start ws0 from an image with a newer git (DEVENV_TAG).")


def check_name(lay: Layout, name: str) -> Path:
    """The new worktree's path, once `name` is one a worktree can take."""
    if not NAME.fullmatch(name) or name in (".", ".."):
        raise PdvError(f"'{name}' is not a worktree name: letters, digits, '.', '_' and '-' only", 2)
    if name == CHECKOUT_NAME or (lay.workdir / name).exists():
        raise PdvError(f"{lay.workdir / name} exists, and serving '{name}' would serve that folder; "
                       "choose another name", 2)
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
    """Whether the worktree's render-wasm/ is the one the main checkout's output was built from."""
    ours = git(ctx, "rev-parse", "HEAD:render-wasm", cwd=lay.checkout)
    theirs = git(ctx, "rev-parse", "HEAD:render-wasm", cwd=path)
    changed = git(ctx, "status", "--porcelain", "--", "render-wasm", cwd=lay.checkout)
    return ours.ok and theirs.ok and ours.stdout == theirs.stdout and changed.ok and not changed.stdout.strip()


def prepare(ctx, lay: Layout, path: Path) -> list[str]:
    """Copies what the main checkout has built that the worktree can use; one note per step."""
    notes = []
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
    """`git worktree list --porcelain`, one dict per worktree, the main checkout first."""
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


def served(ctx) -> str | None:
    """The container path ws0's nginx serves, or None when ws0 is not running."""
    docker = ctx.docker
    container = ctx.instance(0).container
    if docker.state(container) != "running":
        return None
    r = docker.exec(container, "cat", SERVED_CONFIG, capture=True)
    m = re.search(r'set \$penpot_checkout "([^"]+)"', r.stdout) if r.ok else None
    return m.group(1) if m else CONTAINER_CHECKOUT


def container_path(lay: Layout, path: Path) -> str:
    return f"{CONTAINER_WORKDIR}/{path.relative_to(lay.workdir)}"


def sizes(ctx, lay: Layout, paths: list[Path]) -> dict[Path, int]:
    """KiB each path adds on disk, packages shared with the workdir's pnpm store left out.

    One `du` counts a file with several links once, in the first argument
    that reaches it, so the store goes first.
    """
    store = lay.workdir / STORE
    args = ([str(store)] if store.is_dir() else []) + [str(p) for p in paths]
    r = ctx.run(["du", "-sk", *args], capture=True) if paths else None
    found = {}
    for line in r.stdout.splitlines() if r else []:
        kib, _, where = line.partition("\t")
        if kib.isdigit():
            found[Path(where)] = int(kib)
    return found


def rows(ctx, lay: Layout, with_sizes: bool = True) -> list[WorktreeRow]:
    """Every worktree of the checkout but the checkout itself."""
    r = git(ctx, "worktree", "list", "--porcelain", cwd=lay.checkout)
    if not r.ok:
        raise PdvError(f"git worktree list failed: {r.stderr.strip()}")
    entries = parse_list(r.stdout)[1:]
    paths = [Path(e["worktree"]) for e in entries]
    disk = sizes(ctx, lay, [p for p in paths if p.is_dir()]) if with_sizes else {}
    serving = served(ctx)
    found = []
    for entry, path in zip(entries, paths):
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
            served=inside and serving == container_path(lay, path), size_kib=disk.get(path)))
    return found
