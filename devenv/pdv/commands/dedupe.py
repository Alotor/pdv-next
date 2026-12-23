"""`pdv dedupe`: share a copy's pnpm store files with the main checkout's (D79, D80)."""

import re

from .. import remotes, store
from ..command import Command, PdvError


def arguments(parser):
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--ws", metavar="N", help="the workspace whose store to share; a linked slot too")
    which.add_argument("--all", action="store_true", help="every copy pdv made (linked slots only when named)")
    parser.add_argument("--dry-run", action="store_true", help="count what would be shared and change nothing")


def copies(ctx) -> list[int]:
    """The slots holding a copy pdv made, in order."""
    root = ctx.workspaces_dir
    if not root.is_dir():
        return []
    found = []
    for entry in root.iterdir():
        m = re.fullmatch(r"ws(\d+)", entry.name)
        if m and remotes.is_copy(entry):
            found.append(int(m.group(1)))
    return sorted(found)


def run(ctx, args):
    if not remotes.applies(ctx):
        raise PdvError("pdv dedupe runs on the host, from the main checkout: its store is the one shared", 2)
    source = ctx.checkout / store.STORE
    if not store.versions(source):
        raise PdvError(f"{ctx.checkout} has no pnpm store to share yet; a start there fills it", 1)
    if args.all:
        numbers = copies(ctx)
        if not numbers:
            print("no copies to dedupe.")
            return 0
    else:
        numbers = [ctx.ws(args.ws)]
        if numbers[0] == 0:
            raise PdvError("ws0 is the main checkout, whose store is the one shared; name a workspace from 1", 2)
    status = 0
    for n in numbers:
        inst = ctx.instance(n)
        target = inst.source_path.resolve() / store.STORE
        if not store.versions(target):
            print(f"[{inst.name}] has no pnpm store; nothing to share.")
            continue
        out = store.dedupe(source, target, dry_run=args.dry_run)
        if not out.other_fs:
            out = out.add(store.relink_modules(source, inst.source_path.resolve(), dry_run=args.dry_run))
        if out.other_fs:
            print(f"[{inst.name}] is on another file system than {ctx.checkout}; its store stays its own.")
            status = 1
            continue
        print(out.summary(inst.name, dry_run=args.dry_run))
    return status


COMMAND = Command(
    path=("dedupe",),
    summary="share a copy's pnpm store files with the main checkout's",
    description="Replace the files of a workspace's pnpm store that the main checkout's store\n"
                "holds, same name and size, by hard links to them, so each is on disk once. The\n"
                "names are the files' content hashes, so nothing changes for pnpm; its index\n"
                "stays. A new copy is linked when pdv makes it; this command is for copies made\n"
                "before, and for a linked slot when named. Both stores must be on one file system.",
    run=run,
    arguments=arguments,
)
