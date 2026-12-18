"""`pdv svc status`: which services have a tmux window, and backend readiness."""

import json

from .. import memory, serve, services, stamps
from ..devenv_dir import CONTAINER_PENPOT
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--json", action="store_true", help="print one JSON array of service rows")


def size(mb: int | None) -> str:
    if mb is None:
        return "?"
    return f"{mb / 1024:.1f} GiB" if mb >= 1024 else f"{mb} MiB"


def format_text(ws_name: str, rows: list[services.StatusRow],
                memory_mb: tuple[int | None, int | None] = (None, None)) -> str:
    width = max(len(r.name) for r in rows)
    used, limit = memory_mb
    head = f"[{ws_name}]"
    if used is not None:
        head += f" memory {size(used)}" + (f" of {size(limit)}" if limit else " (no container limit)")
    lines = [head]
    for row in rows:
        extra = f"  {row.window} ({row.panes} pane{'s' if row.panes != 1 else ''})" if row.window else ""
        if row.mode and row.mode != services.MODES.get(row.name, ("",))[0]:
            extra += f"  mode {row.mode}"
        if row.uri:
            extra += f"  {row.uri}"
        if row.rss_mb is not None:
            extra += f"  {size(row.rss_mb)}"
        if row.build and row.build.get("status") == "failed":
            extra += f"  build failed: {row.build.get('error') or ''}"
        elif row.waiting_for:
            extra += f"  waiting for {row.waiting_for}"
        lines.append(f"  {row.name:<{width}}  {row.state}{extra}")
        lines += [f"  {'':<{width}}  └─ {note}" for note in notes(row)]
    return "\n".join(lines) + "\n"


def notes(row: services.StatusRow) -> list[str]:
    """The sub-lines of a row: the dependencies that changed since its start, and what they ask for."""
    out = []
    files = [f for f in row.stale or () if f != stamps.MIGRATIONS_KEY]
    if files:
        need = "install and restart needed" if stamps.needs_install(files) else "restart needed"
        out.append(f"changed since its start: {', '.join(files)} ({need}: pdv svc restart {row.name})")
    if stamps.MIGRATIONS_KEY in (row.stale or ()):
        out.append("its migrations changed since its start; they apply to the database every workspace "
                   "shares, and switching back does not undo them")
    if row.mode == "remote":
        out.append("a deployed backend: log in there; a browser profile of its own keeps its session "
                   "apart from the local workspaces' (D65)")
    return out


def run(ctx, args):
    inst, shell = ctx.require_svc(args.ws)
    rows = services.status_rows(shell, source=inst.source_path)
    if rows is None:
        raise PdvError(f"[{inst.name}] has no tmux session yet.", 1)

    if args.json:
        print(json.dumps([r.as_dict() for r in rows], indent=2))
    else:
        print(format_text(inst.name, rows, memory.container_mb(shell)), end="")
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
                "each service's readiness probe. Each running service shows its mode, its\n"
                "memory, and the dependency files changed since it started (restart it to\n"
                "take them); a deployed backend shows its address. The header has the\n"
                "container's memory. Exit 1 when the workspace or session is down, or a\n"
                "service has failed.",
    run=run,
    arguments=arguments,
    order=1,
)
