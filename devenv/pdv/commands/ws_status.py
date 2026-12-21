"""`pdv ws status`: one workspace's container and its services."""

import json

from .. import browse, workspaces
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
    extra = access(ctx, n) if row.state == "running" else None
    if args.json:
        print(json.dumps({**row.as_dict(), **(extra or {})}, indent=2))
    else:
        print(with_access(ws_list.format_text([row]), extra), end="")
    return 0 if row.state == "running" and not row.failed else 1


RELAY_TEXT = {
    "paired": "paired; `pdv browser{flag}` opens its window",
    "not paired": "no browser paired; `pdv browser{flag}` pairs one",
    "not installed": "browse not installed; `pdv browser{flag}` installs it",
    "unpublished": "not published; `pdv ws start{flag} --recreate` adds it",
}


def access(ctx, n: int) -> dict:
    """Where a running workspace is reached: Penpot's address, and browse's relay (D73)."""
    inst = ctx.instance(n)
    ws = browse.Workspace(inst.name, inst.container, inst.browse_port, inst.public_uri)
    return {"url": inst.public_uri,
            "browse": {"port": inst.browse_port, "state": browse.relay_state(ctx, ws)}}


def with_access(text: str, extra: dict | None) -> str:
    """The row's text with the address and the relay after its head and memory lines."""
    if not extra:
        return text
    lines = text.splitlines()
    at = 1 + sum(1 for line in lines[1:3] if line.startswith(("  memory", "  checkout:")))
    n = int(lines[0].split("]")[0].removeprefix("[ws"))
    flag = "" if n == 0 else f" --ws {n}"
    relay = extra["browse"]
    lines[at:at] = [f"  penpot   {extra['url']}",
                    f"  browser  relay 127.0.0.1:{relay['port']}, {RELAY_TEXT[relay['state']].format(flag=flag)}"]
    return "\n".join(lines) + "\n"


COMMAND = Command(
    path=("ws", "status"),
    summary="show one workspace: its container and its services",
    description="Show one workspace as `pdv ws list` shows each: the container's state and,\n"
                "when it runs, Penpot's address, browse's relay (`pdv browser`) and the same\n"
                "service rows as `pdv svc status`. Exit 0 when it\n"
                "runs with no failed service; 1 when it is stopped, absent or has failed.",
    run=run,
    arguments=arguments,
    order=0,
)
