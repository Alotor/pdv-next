"""`pdv svc fix-permissions`: make build files writable by penpot again."""

from .. import permissions
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)


def run(ctx, args):
    n = ctx.ws(args.ws)
    inst = ctx.instance(n)
    state = ctx.docker.state(inst.container)
    if state != "running":
        raise PdvError(f"[{inst.name}] is not running"
                       + ("." if state is None else f" (state: {state})."), 1)

    try:
        summary = permissions.fix(ctx.docker, inst.container)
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
