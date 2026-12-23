"""`pdv ws list`: every workspace, with svc status when running."""

import json

from .. import remotes, workspaces
from ..command import Command
from ..commands import svc_status


def arguments(parser):
    parser.add_argument("--json", action="store_true", help="print one JSON array of workspace rows")


def format_text(rows: list[workspaces.WorkspaceRow]) -> str:
    if not rows:
        return "no workspaces.\n"
    blocks = []
    for row in rows:
        head = f"[{row.name}]  {row.state}"
        if row.branch:
            head += f"  {row.branch}"
        if row.exit_code is not None and row.state != "running":
            head += f" (exit {row.exit_code})"
        if row.failed:
            head += "  failed"
        lines = [head]
        if row.link:
            lines.append(f"  checkout: {row.link} (linked)")
        if row.memory_mb is not None:
            mem = f"  memory  {row.memory_mb} MiB"
            if row.memory_limit_mb is not None:
                mem += f" / {row.memory_limit_mb} MiB limit"
            lines.append(mem)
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
    if remotes.applies(ctx):
        remotes.prune(ctx.run, ctx.checkout)
    rows = workspaces.list_rows(ctx)
    if args.json:
        print(json.dumps([r.as_dict() for r in rows], indent=2))
    else:
        print(format_text(rows), end="")
    return 1 if any(r.failed for r in rows) else 0


COMMAND = Command(
    path=("ws", "list"),
    summary="list every workspace and its service state",
    description="List every workspace: each container, running or not, and each slot of the\n"
                "workspaces folder with none, as stopped (`pdv ws stop` removes the container).\n"
                "Running ones include\n"
                "branch, container memory (cgroup), and the same service rows as `pdv svc status`.\n"
                "A container that exited 0 or 143 (docker stop) is reported as stopped; any other\n"
                "exit code is failed and shows a docker log tail. Exit 1 when any workspace or\n"
                "service has failed.",
    run=run,
    arguments=arguments,
    order=0,
)
