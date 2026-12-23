"""A workspace's checkout: wsN's copy of the live repository, and workdir mode.

A copy holds `.git` and the working files, uncommitted and untracked ones
included, never git-ignored ones: no node_modules, caches or build output,
so a copy starts cold (D30).
"""

import os
import shutil
import tempfile
from pathlib import Path

from . import remotes, store
from .command import PdvError
from .instance import Instance
from .runner import Runner

# In-progress git operations that would leave every copy in the same broken state.
FRAGILE = {
    "rebase-apply": "rebase-apply",
    "rebase-merge": "rebase-merge",
    "MERGE_HEAD": "merge",
    "CHERRY_PICK_HEAD": "cherry-pick",
    "index.lock": "index.lock",
}

# What a checkout needs for workdir mode.
WORKDIR_REQUIRED = [
    "docker/devenv/docker-compose.main.yml",
    "docker/devenv/docker-compose.infra.yml",
    "docker/devenv/docker-compose.workdir.yml",
    "docker/devenv/defaults.env",
    "frontend",
    "backend",
    ".devenv",
]


def assert_copyable(checkout: Path) -> None:
    git = checkout / ".git"
    if not git.is_dir():
        raise PdvError(f"{checkout} has no .git directory to copy; a worktree cannot be the source of a copy")
    fragile = [label for name, label in FRAGILE.items() if (git / name).exists()]
    if fragile:
        raise PdvError(f"the live repository is in the middle of: {' '.join(fragile)}. "
                       "Finish or abort it, then retry; a copy would carry the same broken state")


def check_sync(checkout: Path, inst: Instance) -> None:
    """Refuses a copy into wsN that cannot or must not be made, before anything changes."""
    target = inst.source_path
    if target.is_symlink():
        raise PdvError(f"[{inst.name}] is linked to {target.resolve()}; only a copy is synced. "
                       "Update that checkout with git")
    if target.resolve() == checkout.resolve():
        raise PdvError(f"[{inst.name}] is the checkout pdv acts on; run pdv from the main checkout to sync it")
    if not shutil.which("rsync"):
        raise PdvError("copying a workspace needs rsync on the host; install it and retry")
    assert_copyable(checkout)


def resolve_ref(run: Runner, checkout: Path, ref: str) -> tuple[str, str]:
    """REF's commit in the checkout and the name its copy's branch takes: `origin/x` gives `x`."""
    r = run(["git", "-C", str(checkout), "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], capture=True)
    if not r.ok or not r.stdout.strip():
        raise PdvError(f"--branch {ref} names no commit in {checkout}; fetch it there first "
                       "(git fetch origin BRANCH)", 2)
    commit = r.stdout.strip()
    full = run(["git", "-C", str(checkout), "rev-parse", "--symbolic-full-name", ref], capture=True)
    name = full.stdout.strip() if full.ok else ""
    for prefix in ("refs/heads/", "refs/tags/"):
        if name.startswith(prefix):
            return commit, name[len(prefix):]
    if name.startswith("refs/remotes/") and name.count("/") >= 3:
        return commit, name.split("/", 3)[3]
    return commit, commit[:7]


def sync(run: Runner, checkout: Path, inst: Instance, ref: tuple[str, str] | None = None) -> None:
    """Copies the live repository into wsN's slot and puts the copy on `wsN/<branch>`.

    With REF (a commit and a name, from `resolve_ref`) the copy starts on `wsN/<name>` at that
    commit, and the live repository's working files are not copied.
    """
    target = inst.source_path
    check_sync(checkout, inst)
    listed = run(["git", "-C", str(checkout), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                 capture=True)
    if not listed.ok:
        raise PdvError(f"git ls-files failed in {checkout}: {listed.stderr.strip()}")
    branch = run(["git", "-C", str(checkout), "rev-parse", "--abbrev-ref", "HEAD"], capture=True).stdout.strip()

    print(f"[{inst.name}] copying {checkout} to {target} ...")
    target.mkdir(parents=True, exist_ok=True)
    # The checkout's worktrees stay behind: their records would name folders the copy does not have.
    if not run(["rsync", "-a", "--delete", "--exclude=/worktrees/", f"{checkout}/.git/", f"{target}/.git/"]).ok:
        raise PdvError(f"[{inst.name}] copying .git failed; see the rsync output above")
    if not (target / ".git" / "worktrees").is_dir():
        # Without a worktree of its own, the copy stays readable by git older than 2.48.
        run(["git", "-C", str(target), "config", "--unset", "extensions.relativeWorktrees"], capture=True)
    if ref:
        commit, name = ref
        r = run(["git", "-C", str(target), "switch", "-f", "-C", f"{inst.name}/{name}", commit], capture=True)
        if not r.ok:
            raise PdvError(f"[{inst.name}] could not check out {commit} in the copy: {r.stderr.strip()}")
        print(f"[{inst.name}] the copy is on {inst.name}/{name}, at {commit[:10]}.")
        remotes.drop_copied(run, target)
        store.share(checkout, target, inst.name)
        return
    with tempfile.NamedTemporaryFile("w", prefix="pdv-files-", delete=False) as f:
        f.write(listed.stdout)
    try:
        if not run(["rsync", "-a", f"--files-from={f.name}", "--from0", f"{checkout}/", f"{target}/"]).ok:
            raise PdvError(f"[{inst.name}] copying the working files failed; see the rsync output above")
    finally:
        os.unlink(f.name)
    run(["git", "-C", str(target), "switch", "-C", f"{inst.name}/{branch}"], capture=True)
    remotes.drop_copied(run, target)
    store.share(checkout, target, inst.name)


def check_workdir(run: Runner, checkout: Path, raw: str) -> Path:
    """The workdir for `--workdir RAW`, checked: its `penpot` is the checkout pdv acts on.

    The checkout and its git metadata must sit inside the directory, which is
    all the container sees; a worktree's `.git` file would point outside it.
    """
    workdir = Path(raw).expanduser()
    if not workdir.is_dir():
        raise PdvError(f"--workdir {raw} is not a directory", 2)
    workdir = workdir.resolve()
    inner = workdir / "penpot"
    if not inner.is_dir():
        raise PdvError(f"--workdir needs a checkout at {inner}", 2)
    inner = inner.resolve()
    if not inner.is_relative_to(workdir) or inner == workdir:
        raise PdvError(f"{workdir}/penpot must resolve inside {workdir}", 2)
    if inner != checkout.resolve():
        raise PdvError(f"--workdir uses {inner} as the checkout, but pdv acts on {checkout}; "
                       f"run pdv from {inner}, or pass --repo {inner}", 2)
    if (inner / ".git").is_file():
        raise PdvError("--workdir does not support git worktrees or checkouts with a .git file; "
                       "use a standalone checkout", 2)
    missing = [p for p in WORKDIR_REQUIRED if not (inner / p).exists()]
    if missing:
        raise PdvError(f"{inner} is not a Penpot checkout with the devenv files: no {', '.join(missing)}", 2)

    def git_path(*args):
        r = run(["git", "-C", str(inner), "rev-parse", *args], capture=True)
        if not r.ok:
            raise PdvError(f"cannot read the git metadata of {inner}", 2)
        path = Path(r.stdout.strip())
        return (path if path.is_absolute() else inner / path).resolve()

    if git_path("--show-toplevel") != inner:
        raise PdvError(f"{inner} is not the root of its git repository", 2)
    for meta in (git_path("--absolute-git-dir"), git_path("--git-common-dir")):
        if not meta.is_relative_to(workdir):
            raise PdvError(f"the git metadata of {inner} ({meta}) must be inside {workdir}", 2)
    return workdir
