"""`pdv du`: what each workspace takes on disk, by category (D80)."""

import json
import re

from .. import databases, disk, store
from ..command import Command, PdvError
from .db import size_text


def arguments(parser):
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--ws", metavar="N", help="only this workspace (default: every workspace)")
    which.add_argument("--all", action="store_true", help="every workspace, the default")
    parser.add_argument("--json", action="store_true", help="print the sizes as JSON, in bytes")


def workspaces(ctx, only: int | None) -> list[tuple[str, object, bool]]:
    """(name, checkout, linked) for ws0 and each slot of the workspaces folder, or the one asked for."""
    found = [("ws0", ctx.checkout.resolve(), False)]
    root = ctx.workspaces_dir
    if root.is_dir():
        slots = sorted((int(m.group(1)), e) for e in root.iterdir() if (m := re.fullmatch(r"ws(\d+)", e.name)))
        found += [(f"ws{n}", entry.resolve(), entry.is_symlink()) for n, entry in slots if entry.resolve().is_dir()]
    if only is not None:
        found = [w for w in found if w[0] == f"ws{only}"]
        if not found:
            raise PdvError(f"ws{only} has no checkout to measure", 1)
    return found


def short(n: int) -> str:
    """A size in four or five characters, for the table: 512K, 38M, 1.2G."""
    for unit in ("K", "M", "G", "T"):
        n /= 1024
        if n < 1024 or unit == "T":
            return f"{n:.1f}{unit}" if n < 10 else f"{n:.0f}{unit}"
    return f"{n:.0f}T"


def kb_text(kb: int) -> str:
    return short(kb * 1024) if kb else "-"


def text(usages, apart: int, volumes: dict[str, int], dbs, db_note: str | None) -> str:
    columns = [*disk.CATEGORIES, disk.OTHER]
    head = ["WORKSPACE", "CHECKOUT", *columns, "HOME"]
    rows = []
    for u in usages:
        name = u.name + (" (linked)" if u.linked else "")
        home = short(u.home_bytes) if u.home_bytes else "-"
        rows.append([name, kb_text(u.checkout_kb), *(kb_text(u.kb[c]) for c in columns), home])
    widths = [max(len(r[i]) for r in [head, *rows]) for i in range(len(head))]
    out = ["  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() for r in [head, *rows]]
    total = sum(u.checkout_kb * 1024 + (u.home_bytes or 0) for u in usages)
    out.append(f"total: {size_text(total)}, each file counted once; a store file a copy shares with the "
               "main checkout counts in ws0's pnpm-store")
    if apart:
        out.append(f"shared with the main checkout's pnpm store (not counted above): {size_text(apart * 1024)}")
    homes = {u.name for u in usages}
    shared = {name: size for name, size in volumes.items()
              if name.startswith("penpotdev_") and not re.fullmatch(r"penpotdev_ws\d+_user_data", name)}
    if shared:
        out.append("shared volumes: " + ", ".join(f"{n} {size_text(s)}" for n, s in sorted(shared.items())))
    unlisted = [n for n in volumes if (m := re.fullmatch(r"penpotdev_(ws\d+)_user_data", n)) and m.group(1) not in homes]
    if unlisted and len(usages) > 1:
        out.append("home volumes without a checkout: " + ", ".join(f"{n} {size_text(volumes[n])}" for n in sorted(unlisted)))
    if dbs:
        out.append("databases: " + ", ".join(f"{d.name} {size_text(d.size)}" for d in dbs))
    elif db_note:
        out.append(f"databases: {db_note}")
    return "\n".join(out)


def run(ctx, args):
    if ctx.in_container or ctx.checkout is None:
        raise PdvError("pdv du runs on the host, where every checkout and volume is", 2)
    if ctx.copy is not None:
        raise PdvError(f"run pdv du from the main checkout; this is ws{ctx.copy}'s", 2)
    only = ctx.ws(args.ws) if args.ws is not None else None
    found = workspaces(ctx, only)
    usages, apart = disk.measure(ctx.run, found, ctx.checkout.resolve() / store.STORE)
    volumes = disk.volume_sizes(ctx.docker)
    for u in usages:
        u.home_bytes = volumes.get(f"penpotdev_{u.name}_user_data")
    dbs, db_note = [], None
    try:
        dbs = databases.Server(ctx).databases()
    except PdvError:
        db_note = "the shared Postgres is not running"
    if args.json:
        print(json.dumps({"workspaces": [u.as_dict() for u in usages], "shared_store_bytes": apart * 1024,
                          "volumes": volumes, "databases": [d.as_dict() for d in dbs]}, indent=2))
    else:
        print(text(usages, apart, volumes, dbs, db_note))
    return 0


COMMAND = Command(
    path=("du",),
    summary="what each workspace takes on disk, by category",
    description="The size of each workspace's checkout by category (the pnpm store, node_modules,\n"
                "the renderer's build, compile caches, build output, logs, worktrees, .git and\n"
                "the rest), its home volume, the shared volumes and the databases. One du run\n"
                "counts every file once: a store file a copy shares with the main checkout is\n"
                "counted in ws0's row. `pdv clean` removes the categories that can be rebuilt.",
    run=run,
    arguments=arguments,
)
