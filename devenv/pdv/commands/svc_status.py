"""`pdv svc status`: which services have a tmux window, and backend readiness."""

import json

from .. import serving, services, worktrees
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--json", action="store_true", help="print one JSON array of service rows")


def format_text(ws_name: str, rows: list[services.StatusRow]) -> str:
    width = max(len(r.name) for r in rows)
    lines = [f"[{ws_name}]"]
    for row in rows:
        extra = f"  {row.window} ({row.panes} pane{'s' if row.panes != 1 else ''})" if row.window else ""
        if row.build and row.build.get("status") == "failed":
            extra += f"  build failed: {row.build.get('error') or ''}"
        elif row.waiting_for:
            extra += f"  waiting for {row.waiting_for}"
        lines.append(f"  {row.name:<{width}}  {row.state}{extra}")
    return "\n".join(lines) + "\n"


def run(ctx, args):
    n = ctx.ws(args.ws)
    inst = ctx.instance(n)
    state = ctx.docker.state(inst.container)
    if state != "running":
        raise PdvError(f"[{inst.name}] is not running"
                       + ("." if state is None else f" (state: {state})."), 1)

    rows = services.status_rows(ctx.docker, inst.container,
                                source=inst.source_path, ports=inst.ports)
    if rows is None:
        raise PdvError(f"[{inst.name}] has no tmux session yet.", 1)

    if args.json:
        print(json.dumps([r.as_dict() for r in rows], indent=2))
    else:
        print(format_text(inst.name, rows), end="")
        served = serving.name_of(worktrees.served(ctx, worktrees.Layout(inst.source_path, n)))
        watch = serving.watched(ctx.docker, inst.container)
        # Named only when a worktree is served or watched; the checkout is the usual case.
        if served != serving.CHECKOUT or watch not in (None, serving.CHECKOUT):
            print(f"  serving {served}" + (f"; the frontend watch runs in {watch}" if watch else ""))
    return 1 if any(r.state == "failed" for r in rows) else 0


COMMAND = Command(
    path=("svc", "status"),
    summary="list services and their state (tmux + readiness)",
    description="List the known devenv services for one workspace. A missing window is\n"
                "stopped; a live one is starting / ready / failed from pane liveness and\n"
                "each service's readiness probe. Exit 1 when the workspace or session is\n"
                "down, or a service has failed.",
    run=run,
    arguments=arguments,
    order=1,
)
