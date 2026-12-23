"""`pdv ws link`: give the checkout pdv runs from a workspace of its own."""

from ..command import Command, PdvError
from ..instance import max_index, parse_ws


def arguments(parser):
    parser.add_argument("n", nargs="?", metavar="N",
                        help="the workspace to link; default: the first free one from 1")


def taken(ctx, n: int, containers: set[int]) -> str | None:
    """Why wsN cannot be linked, or None when it is free."""
    slot = ctx.instance(n).source_path
    if slot.is_symlink():
        return f"it is linked to {slot.resolve()}"
    if slot.exists():
        return f"it has a copy at {slot}"
    if n in containers:
        return f"it has a container; stop it first: pdv ws stop --ws {n}"
    return None


def run(ctx, args):
    here = ctx.checkout
    if ctx.copy is not None:
        slot = ctx.instance(ctx.copy).source_path
        how = "linked to it" if slot.is_symlink() else "its copy"
        raise PdvError(f"{here} is already ws{ctx.copy} ({how}); pdv run in it uses ws{ctx.copy}", 1)
    containers = set(ctx.docker.workspaces(running_only=False))
    if args.n is not None:
        n = parse_ws(args.n, ctx.bases)
        if n == 0:
            raise PdvError("ws0 is the main checkout's; link to a workspace from 1", 2)
        why = taken(ctx, n, containers)
        if why:
            raise PdvError(f"ws{n} is taken: {why}", 1)
    else:
        n = next((i for i in range(1, max_index(ctx.bases) + 1) if not taken(ctx, i, containers)), None)
        if n is None:
            raise PdvError("no free workspace to link", 1)
    slot = ctx.instance(n).source_path
    slot.parent.mkdir(parents=True, exist_ok=True)
    slot.symlink_to(here)
    print(f"[ws{n}] linked to {here}.\n"
          f"pdv run in that checkout now acts on ws{n}: pdv ws start, pdv ws attach, ...\n"
          f"Undo with: pdv ws unlink --ws {n}\n"
          f"Its commits stay in {here}; pdv adds git remotes only for the copies it makes "
          f"(`git remote add ws{n} {here}` in another checkout fetches them).")
    return 0


COMMAND = Command(
    path=("ws", "link"),
    summary="give this checkout (a fork, another clone) a workspace of its own",
    description="Link a workspace slot to the checkout pdv runs from, so that pdv run in it\n"
                "acts on that workspace, with its own container, ports and volumes, instead of\n"
                "ws0. The checkout is mounted as it is: pdv never copies or syncs over it.\n"
                "N defaults to the first workspace from 1 with no copy, link or container.",
    run=run,
    arguments=arguments,
    order=8,
)
