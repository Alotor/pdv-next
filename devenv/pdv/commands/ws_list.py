"""`pdv ws list`: every workspace container, with svc status when running."""

import json

from .. import workspaces
from ..command import Command
from ..commands import svc_status


def arguments(parser):
    parser.add_argument("--json", action="store_true", help="print one JSON array of workspace rows")


def format_text(rows: list[workspaces.WorkspaceRow]) -> str:
    if not rows:
        return "no workspace containers.\n"
    blocks = []
    for row in rows:
        head = f"[{row.name}]  {row.state}"
        if row.exit_code is not None and row.state != "running":
            head += f" (exit {row.exit_code})"
        if row.failed:
            head += "  failed"
        lines = [head]
        if row.link:
            lines.append(f"  checkout: {row.link} (linked)")
        if row.hint:
            lines.append(f"  {row.hint}")
        if row.services:
            # Reuse svc status layout without the [wsN] header.
            body = svc_status.format_text(row.name, row.services)
            for line in body.splitlines()[1:]:
                lines.append(line)
        if row.log_tail:
            lines.append("  --- log ---")
            lines.extend(f"  {line}" for line in row.log_tail.splitlines())
        blocks.append("\n".join(lines))
    return "\n".join(blocks) + "\n"


def run(ctx, args):
    rows = workspaces.list_rows(ctx)
    if args.json:
        print(json.dumps([r.as_dict() for r in rows], indent=2))
    else:
        print(format_text(rows), end="")
    return 1 if any(r.failed for r in rows) else 0


COMMAND = Command(
    path=("ws", "list"),
    summary="list every workspace container and its service state",
    description="List workspaces that have a container (running or not). Running ones include\n"
                "the same service rows as `pdv svc status`. A container that exited 0 or 143\n"
                "(docker stop) is reported as stopped; any other exit code is failed and shows\n"
                "a docker log tail. Exit 1 when any workspace or service has failed.",
    run=run,
    arguments=arguments,
    order=0,
)
