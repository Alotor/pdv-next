"""`pdv wt list`: the worktrees of the workspace's checkout."""

import json

from .. import worktrees
from ..command import Command, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--json", action="store_true", help="print one JSON array of worktree rows")


def size(kib: int | None) -> str:
    if kib is None:
        return "-"
    return f"{kib / 1048576:.1f} GB" if kib >= 1048576 else f"{kib // 1024} MB"


def format_text(lay: worktrees.Layout, rows: list[worktrees.WorktreeRow]) -> str:
    if not rows:
        return f"no worktrees; make one with: pdv wt new{lay.flag} NAME\n"
    table = [(r.name, r.branch or f"({r.head}, detached)", size(r.size_kib),
              ", ".join(s for s, on in (("served", r.served), ("frontend watch", r.watched), ("uncommitted changes", r.changes),
                                        ("stale", r.stale)) if on))
             for r in rows]
    widths = [max(len(row[i]) for row in table) for i in range(3)]
    lines = [f"[ws{lay.n} worktrees] {lay.folder}"]
    for row in table:
        lines.append("  " + "  ".join(cell.ljust(w) for cell, w in zip(row, widths)) + ("  " + row[3] if row[3] else ""))
    lines.append("  sizes leave out the packages shared through the checkout's pnpm store")
    return "\n".join(line.rstrip() for line in lines) + "\n"


def run(ctx, args):
    lay = worktrees.layout(ctx, args.ws)
    linked = worktrees.link_stores(lay)
    rows = worktrees.rows(ctx, lay)
    if args.json:
        print(json.dumps([r.as_dict() for r in rows], indent=2))
    else:
        for path in linked:
            print(f"[wt] {path.name}: linked to the checkout's pnpm store")
        print(format_text(lay, rows), end="")
    return 0


COMMAND = Command(
    path=("wt", "list"),
    summary="list the worktrees, with branch, size and which is served",
    description="List the checkout's worktrees: branch, the disk each adds beyond the shared\n"
                "pnpm store, whether the workspace's nginx serves it, and uncommitted changes.",
    run=run,
    arguments=arguments,
    order=2,
)
