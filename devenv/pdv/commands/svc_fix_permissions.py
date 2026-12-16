"""`pdv svc fix-permissions`: make build files writable by penpot again."""

from .. import permissions
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)


def run(ctx, args):
    inst, shell = ctx.require_svc(args.ws)
    try:
        summary = permissions.fix(shell)
    except PdvError as e:
        raise PdvError(f"[{inst.name}] {e}", e.status) from e

    print(f"[{inst.name}] {summary}")
    return 0


COMMAND = Command(
    path=("svc", "fix-permissions"),
    summary="make build files writable by penpot again",
    description="Repair build and cache paths that a root docker exec left unwritable\n"
                "for the penpot user (problem 24). Tests writability, not ownership, so\n"
                "rootless Docker host files are left alone when penpot can already write.\n"
                "Needs a running workspace.",
    run=run,
    arguments=arguments,
    order=5,
)
