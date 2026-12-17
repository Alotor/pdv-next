"""`pdv svc status`: which services have a tmux window, and backend readiness."""

import json

from .. import serve, services
from ..devenv_dir import CONTAINER_PENPOT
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
    inst, shell = ctx.require_svc(args.ws)
    rows = services.status_rows(shell, source=inst.source_path)
    if rows is None:
        raise PdvError(f"[{inst.name}] has no tmux session yet.", 1)

    if args.json:
        print(json.dumps([r.as_dict() for r in rows], indent=2))
    else:
        print(format_text(inst.name, rows), end="")
        # The frontend rows describe the tree the window watches; name what nginx serves when it is another.
        served, watched = serve.served(shell), services.watched_checkout(shell)
        if (served and served != CONTAINER_PENPOT) or (watched and watched != CONTAINER_PENPOT):
            print(f"  {serve.describe(shell)}")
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
