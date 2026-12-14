"""`pdv ws stop`: stop and remove workspace containers, keeping their volumes."""

from .. import infra
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--all", action="store_true", help="every workspace, then the shared infra")


def stop(ctx, n: int) -> None:
    ctx.docker.compose(ctx.compose_instance(n, "down", "-t", "2"))


def run(ctx, args):
    if args.all and args.ws is not None:
        raise PdvError("--ws and --all cannot go together", 2)
    docker = ctx.docker

    if args.all:
        for n in sorted(docker.workspaces(running_only=False), reverse=True):
            stop(ctx, n)
        infra.down(ctx, docker)
        return 0

    n = ctx.ws(args.ws)
    if n in docker.workspaces(running_only=False):
        stop(ctx, n)
    else:
        print(f"[ws{n}] has no container.")
    if n == 0 and not docker.workspaces(running_only=True):
        infra.down(ctx, docker)
    return 0


COMMAND = Command(
    path=("ws", "stop"),
    summary="stop a workspace, running or not; volumes are kept",
    description="Stop a workspace and remove its container, also when it is already stopped; its volumes\n"
                "are kept. Stopping ws0 also stops the shared infra when no other workspace runs.",
    run=run,
    arguments=arguments,
    order=2,
)
