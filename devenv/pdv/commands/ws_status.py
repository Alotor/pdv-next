"""`pdv ws status`: one workspace's container and its services."""

import json

from .. import workspaces
from ..command import Command, add_ws
from . import ws_list


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--json", action="store_true", help="print the workspace row as JSON")


def run(ctx, args):
    n = ctx.ws(args.ws)
    row = workspaces.row(ctx, n)
    if row is None:
        name = ctx.instance(n).name
        if args.json:
            print(json.dumps({"name": name, "n": n, "state": "absent"}, indent=2))
        else:
            print(f"[{name}]  no container")
        return 1
    if args.json:
        print(json.dumps(row.as_dict(), indent=2))
    else:
        print(ws_list.format_text([row]), end="")
    return 0 if row.state == "running" and not row.failed else 1


COMMAND = Command(
    path=("ws", "status"),
    summary="show one workspace: its container and its services",
    description="Show one workspace as `pdv ws list` shows each: the container's state and,\n"
                "when it runs, the same service rows as `pdv svc status`. Exit 0 when it\n"
                "runs with no failed service; 1 when it is stopped, absent or has failed.",
    run=run,
    arguments=arguments,
    order=0,
)
