"""`pdv svc status`: which services have a tmux window, and backend readiness."""

import json

from .. import services
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--json", action="store_true", help="print one JSON array of service rows")


def format_text(ws_name: str, rows: list[services.StatusRow]) -> str:
    width = max(len(r.name) for r in rows)
    lines = [f"[{ws_name}]"]
    for row in rows:
        extra = f"  {row.window} ({row.panes} pane{'s' if row.panes != 1 else ''})" if row.window else ""
        lines.append(f"  {row.name:<{width}}  {row.state}{extra}")
    return "\n".join(lines) + "\n"


def run(ctx, args):
    n = ctx.ws(args.ws)
    inst = ctx.instance(n)
    state = ctx.docker.state(inst.container)
    if state != "running":
        raise PdvError(f"[{inst.name}] is not running"
                       + ("." if state is None else f" (state: {state})."), 1)

    rows = services.status_rows(ctx.docker, inst.container)
    if rows is None:
        raise PdvError(f"[{inst.name}] has no tmux session yet.", 1)

    if args.json:
        print(json.dumps([r.as_dict() for r in rows], indent=2))
    else:
        print(format_text(inst.name, rows), end="")
    return 1 if any(r.state == "failed" for r in rows) else 0


COMMAND = Command(
    path=("svc", "status"),
    summary="list services and their state (tmux + backend readiness)",
    description="List the known devenv services for one workspace. A missing window is\n"
                "stopped. For the backend, a live window is starting, ready (/readyz on\n"
                "6060) or failed (pane dead); other services still report running when\n"
                "their window is up. Exit 1 when the workspace or session is down, or a\n"
                "service has failed.",
    run=run,
    arguments=arguments,
    order=1,
)
