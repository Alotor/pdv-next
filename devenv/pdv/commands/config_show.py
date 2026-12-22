"""`pdv config`: the resolved settings for one workspace and where each came from."""

import json

from .. import config
from ..command import Command, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--json", action="store_true",
                        help="print the resolved settings as JSON")


def _fmt(value: str | None) -> str:
    if value is None:
        return "(none)"
    if value == "":
        return "(empty)"
    return value


def _database(n: int, setting: config.Setting) -> config.Setting:
    """`own` with the name it stands for in wsN."""
    name = config.database_name(setting.value, n)
    if setting.value == "own" and name:
        return config.Setting(f"own ({name})", setting.source)
    return setting


def format_text(n: int, resolved: config.Resolved, path: str | None) -> str:
    lines = [f"workspace ws{n}"]
    if path:
        lines.append(f"config    {path}")
    else:
        lines.append("config    (no ~/.config/pdv/config.toml)")
    rows = (
        ("profile", resolved.profile),
        ("services", resolved.services),
        ("flags", resolved.flags),
        ("frontend.shadow_heap", resolved.frontend_heap),
        ("exporter.shadow_heap", resolved.exporter_heap),
        ("backend.heap", resolved.backend_heap),
        ("tests.heap", resolved.test_heap),
        ("frontend.clean_cache", resolved.clean_cache),
        ("container.memory", resolved.memory),
        ("container.bind", resolved.bind),
        ("workdir", resolved.workdir),
        ("opencode_config", resolved.opencode_config),
        ("backend_uri", resolved.backend_uri),
        ("agents.default_profile", resolved.agent_profile),
        ("database", _database(n, resolved.database)),
    )
    mount_rows = [("container.mounts", config.Setting(m.text, m.source)) for m in resolved.mounts] \
        or [("container.mounts", config.Setting(None, "none"))]
    rows = rows + tuple(mount_rows)
    width = max(len(name) for name, _ in rows)
    for name, setting in rows:
        lines.append(f"  {name:<{width}}  {_fmt(setting.value):<40}  ({setting.source})")
    return "\n".join(lines) + "\n"


def run(ctx, args):
    n = ctx.ws(args.ws)
    resolved = config.resolve(ctx.config, n, environ=ctx.environ)
    path = str(ctx.config.path) if ctx.config.path else None
    if args.json:
        payload = {"workspace": n, "config": path, **resolved.as_dict()}
        print(json.dumps(payload, indent=2))
    else:
        print(format_text(n, resolved, path), end="")
    return 0


COMMAND = Command(
    path=("config",),
    summary="show resolved settings for a workspace",
    description="Print the settings that would apply to one workspace and where each\n"
                "came from: [defaults] / [profile.*] / [ws.N] / [frontend] / [backend] /\n"
                "[container] in ~/.config/pdv/config.toml, or the built-in default.\n"
                "`flags` are joined across layers. Flags of `ws start` are not shown here.",
    run=run,
    arguments=arguments,
    order=40,
)
