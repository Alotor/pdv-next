"""Gather rows for `pdv ws list` and `pdv status`: the containers, and the slots without one."""

import re
import subprocess
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, fields, replace
from pathlib import Path

from . import services
from .services import StatusRow
from .context import Context, workspaces_dir
from .defaults import load_defaults
from .devenv_dir import CONTAINER_PENPOT
from .docker import Docker
from .instance import Instance, Ports, bases_from_defaults, max_index

# docker stop / daemon restart / host shutdown (section 5.5).
BENIGN_EXITS = frozenset({0, 143})


@dataclass(frozen=True)
class WorkspaceRow:
    name: str
    n: int
    state: str  # running | exited | created | …
    exit_code: int | None = None
    # Named like the module, so the annotation names the class directly: Python before 3.14
    # evaluates it in the class body, where `services` is already this field's default.
    services: list[StatusRow] | None = None
    log_tail: str | None = None
    failed: bool = False
    hint: str | None = None
    # The checkout a linked slot points to.
    link: str | None = None
    branch: str | None = None
    memory_mb: int | None = None
    memory_limit_mb: int | None = None
    # `pdv status` alone: the checkout the workspace runs, and its address when it runs.
    checkout: str | None = None
    uri: str | None = None

    def as_dict(self) -> dict:
        row: dict = {
            "name": self.name,
            "n": self.n,
            "state": self.state,
            "failed": self.failed,
        }
        if self.exit_code is not None:
            row["exit_code"] = self.exit_code
        if self.branch is not None:
            row["branch"] = self.branch
        if self.memory_mb is not None:
            row["memory_mb"] = self.memory_mb
        if self.memory_limit_mb is not None:
            row["memory_limit_mb"] = self.memory_limit_mb
        if self.services is not None:
            row["services"] = [s.as_dict() for s in self.services]
        if self.log_tail is not None:
            row["log_tail"] = self.log_tail
        if self.hint is not None:
            row["hint"] = self.hint
        if self.link is not None:
            row["link"] = self.link
        if self.checkout is not None:
            row["checkout"] = self.checkout
        if self.uri is not None:
            row["uri"] = self.uri
        return row


def git_branch(source: Path) -> str | None:
    """Current branch name, or a short SHA when detached; None if not a git tree."""
    if not source.is_dir():
        return None
    try:
        r = subprocess.run(
            ["git", "-C", str(source), "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True, text=True, timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    name = r.stdout.strip()
    if name and name != "HEAD":
        return name
    try:
        r2 = subprocess.run(
            ["git", "-C", str(source), "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r2.stdout.strip() or None if r2.returncode == 0 else None


def _bytes_to_mb(n: int) -> int:
    return n // (1024 * 1024)


def _memory(docker: Docker, container: str) -> tuple[int | None, int | None]:
    cur = docker.memory_current_bytes(container)
    lim = docker.memory_max_bytes(container)
    return (
        _bytes_to_mb(cur) if cur is not None else None,
        _bytes_to_mb(lim) if lim is not None else None,
    )


def _down_row(inst: Instance, docker: Docker, state: str,
              branch: str | None) -> WorkspaceRow:
    code = docker.exit_code(inst.container)
    failed = state == "exited" and code is not None and code not in BENIGN_EXITS
    tail = None
    if failed:
        text = docker.logs_tail(inst.container).rstrip()
        tail = text or None
    hint = None
    if state == "exited" and not failed:
        hint = f"pdv ws start --ws {inst.n}" if inst.n else "pdv ws start"
    elif failed:
        hint = f"pdv ws start --ws {inst.n} --recreate" if inst.n else "pdv ws start --recreate"
    return WorkspaceRow(
        name=inst.name,
        n=inst.n,
        state=state,
        exit_code=code,
        log_tail=tail,
        failed=failed,
        hint=hint,
        branch=branch,
    )


def _running_row(inst: Instance, docker: Docker, branch: str | None) -> WorkspaceRow:
    from .shell import DockerShell
    mem_mb, lim_mb = _memory(docker, inst.container)
    rows = services.status_rows(DockerShell(docker, inst.container),
                                source=inst.source_path)
    if rows is None:
        return WorkspaceRow(
            name=inst.name,
            n=inst.n,
            state="running",
            services=[],
            hint="no tmux session yet",
            branch=branch,
            memory_mb=mem_mb,
            memory_limit_mb=lim_mb,
        )
    failed = any(r.state == "failed" for r in rows)
    return WorkspaceRow(
        name=inst.name,
        n=inst.n,
        state="running",
        services=rows,
        failed=failed,
        branch=branch,
        memory_mb=mem_mb,
        memory_limit_mb=lim_mb,
    )


def row(ctx: Context, n: int) -> WorkspaceRow | None:
    """The row of wsN, or None when it has no container."""
    inst = ctx.instance(n)
    state = ctx.docker.state(inst.container)
    if state is None:
        return None
    branch = git_branch(inst.source_path)
    out = (_running_row(inst, ctx.docker, branch) if state == "running"
           else _down_row(inst, ctx.docker, state, branch))
    slot = inst.source_path
    return replace(out, link=str(slot.resolve())) if n and slot.is_symlink() else out


def slots(workspaces_dir: Path) -> list[int]:
    """The numbers of the wsN slots in the workspaces folder, copies and links alike."""
    if not workspaces_dir.is_dir():
        return []
    found = (re.fullmatch(r"ws([1-9][0-9]*)", p.name) for p in workspaces_dir.iterdir())
    return sorted(int(m.group(1)) for m in found if m and (workspaces_dir / m.group(0)).is_dir())


def _stopped_row(n: int, slot: Path) -> WorkspaceRow:
    """A slot with no container: `pdv ws stop` removes it, so this is a stopped workspace."""
    return WorkspaceRow(name=f"ws{n}", n=n, state="stopped", branch=git_branch(slot),
                        hint=f"pdv ws start --ws {n}",
                        link=str(slot.resolve()) if slot.is_symlink() else None)


def list_rows(ctx: Context) -> list[WorkspaceRow]:
    """One row per workspace: each container, and each slot without one as stopped; by number."""
    containers = set(ctx.docker.workspaces(running_only=False))
    rows = [row(ctx, n) for n in containers]
    # A folder above the highest workspace the ports allow is no workspace pdv can start: left out.
    top = max_index(ctx.bases)
    rows += [_stopped_row(n, ctx.instance(n).source_path)
             for n in slots(ctx.workspaces_dir) if n not in containers and n <= top]
    return sorted((r for r in rows if r is not None), key=lambda r: r.n)


# Stands in for the ports of a workspace whose checkout has no defaults.env pdv can read (a
# removed one): its names need no ports, and its address is left out.
_NO_PORTS = Ports(**{f.name: 0 for f in fields(Ports)})


def _bases_of(checkout: Path | None, environ: Mapping[str, str]) -> Ports | None:
    if checkout is None:
        return None
    try:
        return bases_from_defaults(load_defaults(checkout, environ))
    except (OSError, KeyError, ValueError):
        return None


def machine_rows(docker: Docker, environ: Mapping[str, str]) -> list[WorkspaceRow]:
    """Every workspace of the machine, as `pdv ws list` finds them, but with no checkout to start from.

    Each workspace's ports, and so its address, come from its own checkout: the
    one its container mounts, or its slot. ws0 shows only when it has a container.
    """
    wdir = workspaces_dir(environ)
    containers = docker.workspaces(running_only=False)

    def container_row(n: int) -> WorkspaceRow | None:
        mounted = docker.mount_source(Instance(n, _NO_PORTS, Path(), wdir).container, CONTAINER_PENPOT)
        source = Path(mounted) if mounted else (wdir / f"ws{n}" if n else None)
        bases = _bases_of(source, environ)
        inst = Instance(n, bases or _NO_PORTS, source or Path(), wdir)
        state = docker.state(inst.container)
        if state is None:  # removed since the listing
            return None
        branch = git_branch(source) if source else None
        out = (_running_row(inst, docker, branch) if state == "running"
               else _down_row(inst, docker, state, branch))
        return replace(out, checkout=str(source.resolve()) if source else None,
                       uri=inst.public_uri if bases and state == "running" else None)

    # Each running workspace takes a second or two of docker exec calls: they are asked at once.
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = [r for r in pool.map(container_row, sorted(containers)) if r is not None]
    for n in slots(wdir):
        slot = wdir / f"ws{n}"
        bases = _bases_of(slot, environ)
        if n in containers or (bases and n > max_index(bases)):
            continue
        rows.append(replace(_stopped_row(n, slot), checkout=str(slot.resolve())))
    return sorted(rows, key=lambda r: r.n)
