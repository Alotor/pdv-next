"""`--ws new`: the slot a new workspace takes (section 5.8).

A slot that was ever used can hold uncommitted work, local commits and a
home volume, so `--ws new` takes only one that never was: no directory
under the workspaces folder, no container and no home volume. The choice
is made under a lock, and the slot's directory is made before the lock is
released, so two requests at once get two slots. The directory holds a
marker until its copy is complete: a start that finds it copies the live
repository again, and a start killed halfway leaves a used slot behind,
reopened by its number.
"""

import fcntl
import os
from contextlib import contextmanager
from pathlib import Path

from .command import PdvError
from .instance import max_index

NEW = "new"
# In a slot's directory while its copy is not complete.
MARKER = ".pdv-new-slot"


def is_new(raw) -> bool:
    return isinstance(raw, str) and raw.strip().lower() == NEW


def lock_path(workspaces_dir: Path) -> Path:
    """`~/.penpot/locks/slots.lock` beside the default workspaces folder; beside any other one alike."""
    return workspaces_dir.parent / "locks" / "slots.lock"


@contextmanager
def locked(workspaces_dir: Path):
    path = lock_path(workspaces_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def state(ctx, n: int) -> str | None:
    """What uses slot n, or None for a slot never used."""
    inst = ctx.instance(n)
    container = ctx.docker.state(inst.container)
    if container is not None:
        return "running" if container == "running" else "stopped"
    if os.path.lexists(inst.source_path):
        return "unfinished" if (inst.source_path / MARKER).exists() else "has a checkout"
    if ctx.docker.volume_exists(inst.user_data_volume):
        return "has a home volume"
    return None


def free(ctx) -> int | None:
    """The lowest slot never used, or None."""
    for n in range(1, max_index(ctx.bases) + 1):
        if state(ctx, n) is None:
            return n
    return None


def describe(ctx) -> str:
    rows = [f"ws{n} {state(ctx, n)}" for n in range(1, max_index(ctx.bases) + 1)]
    return ", ".join(rows)


def take(ctx) -> int:
    """Claim the lowest slot never used: its directory exists, with the marker, when this returns."""
    with locked(ctx.workspaces_dir):
        n = free(ctx)
        if n is None:
            raise PdvError(f"--ws new: every slot is used ({describe(ctx)}); reopen one by its number "
                           "with --ws N, or remove one with `pdv ws drop --ws N` and its folder", 1)
        path = ctx.instance(n).source_path
        path.mkdir(parents=True)
        (path / MARKER).write_text("pdv: this slot's copy is not complete; its next start copies again\n")
    return n


def unfinished(path: Path) -> bool:
    return (path / MARKER).exists()


def finish(path: Path) -> None:
    try:
        (path / MARKER).unlink()
    except FileNotFoundError:
        pass
