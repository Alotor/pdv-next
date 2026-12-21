"""`pdv status`: the machine at a glance, from any directory: the shared infra and every workspace."""

import json
from pathlib import Path

from .. import services, workspaces
from ..command import Command, PdvError
from ..compose import INFRA_PROJECT
from .svc_status import size

# The order a running workspace's services are named in, by state; a stopped one is left out.
STATE_ORDER = ("failed", "starting", "running", "ready")


def arguments(parser):
    parser.add_argument("--json", action="store_true",
                        help="print one JSON object: the infra's containers and the workspace rows")


def home_short(path: str | None, home: str | None) -> str:
    if not path:
        return ""
    if home and (path == home or path.startswith(home.rstrip("/") + "/")):
        return "~" + path[len(home.rstrip("/")):]
    return path


def infra_line(infra: list[tuple[str, str]]) -> str:
    if not infra:
        return "infra  down (a workspace's backend starts it)"
    if all(state == "running" for _, state in infra):
        return f"infra  up: {', '.join(s for s, _ in infra)}"
    return "infra  " + ", ".join(f"{s} {state}" for s, state in infra)


def service_name(row: services.StatusRow) -> str:
    """The service as `--services` names it: with its mode when it is not the default one."""
    default = services.MODES.get(row.name, (None,))[0]
    return f"{row.name}:{row.mode}" if row.mode and row.mode != default else row.name


def services_line(rows: list[services.StatusRow]) -> str:
    groups = []
    for state in STATE_ORDER:
        names = [service_name(r) for r in rows if r.state == state]
        if names:
            groups.append(f"{state}: {', '.join(names)}")
    return "; ".join(groups) or "no services"


def state_of(row: workspaces.WorkspaceRow) -> str:
    if row.state != "running" and row.failed:
        return f"failed (exit {row.exit_code})"
    return row.state


def format_text(infra: list[tuple[str, str]], rows: list[workspaces.WorkspaceRow],
                home: str | None) -> str:
    lines = [infra_line(infra), ""]
    if not rows:
        lines.append("no workspaces.")
        return "\n".join(lines) + "\n"
    name_w = max(len(r.name) for r in rows)
    state_w = max(len(state_of(r)) for r in rows)
    branch_w = max(len(r.branch or "-") for r in rows)
    checkout_w = max(len(home_short(r.checkout, home)) for r in rows)
    pad = " " * (name_w + 2)
    for row in rows:
        cells = [f"{row.name:<{name_w}}", f"{state_of(row):<{state_w}}", f"{row.branch or '-':<{branch_w}}",
                 f"{home_short(row.checkout, home):<{checkout_w}}"]
        if row.uri:
            cells.append(row.uri)
        if row.memory_mb is not None:
            cells.append(size(row.memory_mb))
        lines.append("  ".join(cells).rstrip())
        if row.state == "running":
            lines.append(pad + (services_line(row.services) if row.services else row.hint or "no services"))
        elif row.failed and row.hint:
            lines.append(pad + row.hint)
    running = sum(1 for r in rows if r.state == "running")
    lines += ["", f"{running} of {len(rows)} workspace{'s' if len(rows) != 1 else ''} running; "
                  "`pdv ws status --ws N` shows one in full."]
    return "\n".join(lines) + "\n"


def run(ctx, args):
    infra = ctx.docker.project_containers(INFRA_PROJECT)
    if infra is None:
        raise PdvError("cannot ask Docker for its containers; is the daemon running?")
    rows = workspaces.machine_rows(ctx.docker, ctx.environ)
    if args.json:
        print(json.dumps({"infra": [{"service": s, "state": st} for s, st in infra],
                          "workspaces": [r.as_dict() for r in rows]}, indent=2))
    else:
        print(format_text(infra, rows, ctx.environ.get("HOME") or str(Path.home())), end="")
    return 1 if any(r.failed for r in rows) else 0


COMMAND = Command(
    path=("status",),
    summary="the machine at a glance: the shared infra and every workspace",
    description="Show the shared infra and every workspace of the machine, one block each: its\n"
                "state, branch, checkout and, when it runs, its address, its memory and its\n"
                "services by state. It needs no checkout, so it runs from any directory.\n"
                "`pdv ws status --ws N` shows one workspace in full. Exit 1 when a workspace\n"
                "or a service has failed.",
    run=run,
    arguments=arguments,
    needs_checkout=False,
)
