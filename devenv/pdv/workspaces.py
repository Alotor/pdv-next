"""Gather rows for `pdv ws list` across containers."""

from dataclasses import dataclass

from . import services
from .context import Context
from .docker import Docker
from .instance import Instance

# docker stop / daemon restart / host shutdown (section 5.5).
BENIGN_EXITS = frozenset({0, 143})


@dataclass(frozen=True)
class WorkspaceRow:
    name: str
    n: int
    state: str  # running | exited | created | …
    exit_code: int | None = None
    services: list[services.StatusRow] | None = None
    log_tail: str | None = None
    failed: bool = False
    hint: str | None = None

    def as_dict(self) -> dict:
        row: dict = {
            "name": self.name,
            "n": self.n,
            "state": self.state,
            "failed": self.failed,
        }
        if self.exit_code is not None:
            row["exit_code"] = self.exit_code
        if self.services is not None:
            row["services"] = [s.as_dict() for s in self.services]
        if self.log_tail is not None:
            row["log_tail"] = self.log_tail
        if self.hint is not None:
            row["hint"] = self.hint
        return row


def _down_row(inst: Instance, docker: Docker, state: str) -> WorkspaceRow:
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
    )


def _running_row(inst: Instance, docker: Docker) -> WorkspaceRow:
    rows = services.status_rows(docker, inst.container,
                                source=inst.source_path, ports=inst.ports)
    if rows is None:
        return WorkspaceRow(
            name=inst.name,
            n=inst.n,
            state="running",
            services=[],
            hint="no tmux session yet",
        )
    failed = any(r.state == "failed" for r in rows)
    return WorkspaceRow(
        name=inst.name,
        n=inst.n,
        state="running",
        services=rows,
        failed=failed,
    )


def row(ctx: Context, n: int) -> WorkspaceRow | None:
    """The row of wsN, or None when it has no container."""
    inst = ctx.instance(n)
    state = ctx.docker.state(inst.container)
    if state is None:
        return None
    return _running_row(inst, ctx.docker) if state == "running" else _down_row(inst, ctx.docker, state)


def list_rows(ctx: Context) -> list[WorkspaceRow]:
    """One row per workspace that has a container, highest number last."""
    docker = ctx.docker
    numbers = sorted(docker.workspaces(running_only=False))
    out: list[WorkspaceRow] = []
    for n in numbers:
        inst = ctx.instance(n)
        state = docker.state(inst.container)
        if state is None:
            continue
        if state == "running":
            out.append(_running_row(inst, docker))
        else:
            out.append(_down_row(inst, docker, state))
    return out
