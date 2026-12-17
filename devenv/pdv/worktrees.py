"""Worktrees of a workspace's checkout, in its `.worktrees/` folder (D55, D57).

The worktrees of a checkout are `<checkout>/.worktrees/NAME`, which git
ignores through the branch's rules or `.git/info/exclude`. They are made with
relative paths, `../../.git/worktrees/NAME`, which name no folder, so git
reads them wherever the checkout is mounted: on the host and in the
container. That takes git 2.48 or later on both sides.
"""

import re
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

from . import config_js, devenv_dir, image
from .command import PdvError
from .context import copy_number

# The oldest git that reads worktrees made with --relative-paths.
MIN_GIT = (2, 48)
# The worktrees' folder inside the checkout.
FOLDER = ".worktrees"
# The checkout as the container sees it.
CONTAINER_CHECKOUT = "/home/penpot/penpot"
# The pnpm store every module's pnpm-workspace.yaml names, at the checkout's root.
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
    n: int

    @property
    def folder(self) -> Path:
        return self.checkout / FOLDER

    @property
    def flag(self) -> str:
        return "" if self.n == 0 else f" --ws {self.n}"

    def path(self, name: str) -> Path:
        return self.folder / name

    def container_path(self, path: Path) -> str:
        return f"{CONTAINER_CHECKOUT}/{FOLDER}/{path.name}"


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
    watched: bool = False

    def as_dict(self) -> dict:
        return asdict(self)


def git(ctx, *args: str, cwd: Path):
    return ctx.run(["git", "-C", str(cwd), *args], capture=True)


def layout(ctx, ws=None) -> Layout:
    """The checkout whose worktrees pdv acts on, and its workspace; from a worktree, its checkout's.

    With `ws`, the checkout of that workspace, as `--ws` names it in the other commands.
    """
    if ws is not None:
        n = ctx.ws(ws)
        source = ctx.instance(n).source_path
        if not source.is_dir():
            raise PdvError(f"ws{n} has no checkout at {source}")
        return Layout(main_checkout(ctx, source), n)
    main = main_checkout(ctx, ctx.checkout)
    return Layout(main, copy_number(main, ctx.workspaces_dir) or 0)


def main_checkout(ctx, path: Path) -> Path:
    """The checkout a worktree belongs to, or `path`'s own checkout.

    The common git directory's parent, unless that directory names its work
    tree in `core.worktree`, as a submodule's does (its `.git` is a file and the
    directory sits in the superproject's `.git/modules/`); `git worktree list`
    names the directory itself there.
    """
    r = git(ctx, "rev-parse", "--path-format=absolute", "--git-common-dir", cwd=path)
    if not r.ok:
        raise PdvError(f"{path} is not a git checkout: {r.stderr.strip()}")
    common = Path(r.stdout.strip())
    tree = ctx.run(["git", f"--git-dir={common}", "config", "--get", "core.worktree"], capture=True)
    if tree.ok and tree.stdout.strip():
        return (common / tree.stdout.strip()).resolve()
    return common.parent.resolve()


def git_version(text: str) -> tuple[int, int] | None:
    m = re.search(r"git version (\d+)\.(\d+)", text)
    return (int(m.group(1)), int(m.group(2))) if m else None


def show(version: tuple[int, int] | None) -> str:
    return "an unknown git" if version is None else f"git {version[0]}.{version[1]}"


def check_git(ctx, lay: Layout) -> None:
    """Refuses unless the host and the workspace's container, or its image, have git 2.48 or later.

    One relative worktree makes an older git refuse the whole repository.
    """
    need = f"worktrees with relative paths need git {MIN_GIT[0]}.{MIN_GIT[1]} or later"
    if ctx.in_container:
        # This git is the container's; the host's cannot be asked from here.
        found = git_version(ctx.run(["git", "--version"], capture=True).stdout)
        if found is None or found < MIN_GIT:
            raise PdvError(f"this container has {show(found)}; {need} on both sides. "
                           "Start the workspace from an image with a newer git (DEVENV_TAG).")
        print(f"note: the host's git must be {MIN_GIT[0]}.{MIN_GIT[1]} or later too; pdv cannot check it from here")
        return
    host = git_version(ctx.run(["git", "--version"], capture=True).stdout)
    if host is None or host < MIN_GIT:
        raise PdvError(f"the host has {show(host)}; {need}")
    docker = ctx.docker
    container = ctx.instance(lay.n).container
    if docker.state(container) == "running":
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
    if not NAME.fullmatch(name) or name in (".", ".."):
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


def ensure_ignored(ctx, lay: Layout) -> bool:
    """Makes git ignore the worktrees' folder; True when it had to, for a branch without Penpot's rule.

    The rule goes in .git/info/exclude, which `git ls-files --exclude-standard`
    reads too, so a workspace copy leaves the worktrees out.
    """
    if git(ctx, "check-ignore", "-q", f"{FOLDER}/x", cwd=lay.checkout).ok:
        return False
    exclude = lay.checkout / ".git" / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    text = exclude.read_text() if exclude.is_file() else ""
    exclude.write_text(text + ("" if not text or text.endswith("\n") else "\n") + f"/{FOLDER}/\n")
    return True


def link_store(path: Path) -> bool:
    """Links a worktree's pnpm store to the checkout's, unless it has one; True when it made the link.

    Every pnpm install in the worktree, an agent's own included, then
    hard-links from the checkout's store, on the same mount.
    """
    link = path / STORE
    if link.exists() or link.is_symlink():
        return False
    link.symlink_to(Path("..") / ".." / STORE)
    return True


def prepare(ctx, lay: Layout, path: Path) -> list[str]:
    """Gives the worktree the checkout's pnpm store and what the checkout has built; one note per step."""
    (lay.checkout / STORE).mkdir(exist_ok=True)
    link_store(path)
    # The stamps and logs pdv writes in the worktree's .devenv/ stay out of git status.
    devenv_dir.ensure_ignore(path)
    notes = [f"pnpm installs from the checkout's store, {lay.checkout / STORE}"]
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


def serving(ctx, lay: Layout) -> tuple[str | None, str | None]:
    """The container paths nginx serves and the frontend watch runs in; None for each it cannot say."""
    from . import serve, services
    from .shell import DockerShell, LocalShell

    if ctx.in_container:
        shell = LocalShell(ctx.run, ctx.environ)
        return serve.served(shell), services.watched_checkout(shell)
    container = ctx.instance(lay.n).container
    if ctx.docker.state(container) != "running":
        return None, None
    shell = DockerShell(ctx.docker, container)
    return serve.served(shell), services.watched_checkout(shell)


def sizes(ctx, lay: Layout, paths: list[Path]) -> dict[Path, int]:
    """KiB each path adds on disk, packages shared through the checkout's pnpm store left out.

    One `du` counts a file with several links once, in the first argument
    that reaches it, so the store goes first.
    """
    store = lay.checkout / STORE
    args = ([str(store)] if store.is_dir() else []) + [str(p) for p in paths]
    r = ctx.run(["du", "-sk", *args], capture=True) if paths else None
    found = {}
    for line in r.stdout.splitlines() if r else []:
        kib, _, where = line.partition("\t")
        if kib.isdigit():
            found[Path(where)] = int(kib)
    return found


def link_stores(lay: Layout) -> list[Path]:
    """Links the pnpm store of the worktrees made with plain git, an agent's in the container among them."""
    paths = sorted(d for d in lay.folder.iterdir() if (d / ".git").is_file()) if lay.folder.is_dir() else []
    return [path for path in paths if link_store(path)]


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
    served, watched = serving(ctx, lay)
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
            served=inside and served == lay.container_path(path),
            watched=inside and watched == lay.container_path(path),
            size_kib=disk.get(path)))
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
