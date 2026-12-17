"""`pdv profiles list`: the shipped (and developer) service profiles."""

import json

from .. import profiles
from ..command import Command


def arguments(parser):
    parser.add_argument("--json", action="store_true", help="print one JSON array of profiles")


def format_text(rows: list[profiles.Profile]) -> str:
    width = max(len(p.name) for p in rows)
    lines = []
    for p in rows:
        svc = ", ".join(p.services) if p.services else "(none)"
        mem = (f"{p.memory_mb / 1000:g} GiB" if p.memory_mb >= 1000
               else (f"{p.memory_mb} MiB" if p.memory_mb else "—"))
        src = "  (config)" if p.source == "config" else ""
        extra = f"  {p.summary}" if p.summary else ""
        lines.append(f"  {p.name:<{width}}  {mem:<8}  {svc}{src}{extra}")
    return "\n".join(lines) + "\n"


def run(ctx, args):
    rows = profiles.all_profiles(ctx.config)
    if args.json:
        print(json.dumps([p.as_dict() for p in rows], indent=2))
    else:
        print(format_text(rows), end="")
    return 0


COMMAND = Command(
    path=("profiles", "list"),
    summary="list the shipped service profiles",
    description="List profiles for `pdv ws start --profile NAME`: shipped ones plus any\n"
                "[profile.NAME] in ~/.config/pdv/config.toml. [defaults] profile makes\n"
                "`pdv ws start` use that profile when no --services / --profile is given.",
    run=run,
    arguments=arguments,
    order=1,
)
