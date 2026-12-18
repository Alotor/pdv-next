"""`pdv ws stop`: stop and remove workspace containers, keeping their volumes."""

from .. import infra, last_start
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--all", action="store_true", help="every workspace, then the shared infra")


def stop(ctx, n: int) -> None:
    ctx.docker.compose(ctx.compose_instance(n, "down", "-t", "2"))
    # The container is gone, and its options with it.
    last_start.forget(ctx.environ, ctx.instance(n).container)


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
    stopped = n in docker.workspaces(running_only=False)
    if stopped:
        stop(ctx, n)
    else:
        print(f"[ws{n}] has no container.")
    # The stop that leaves no running workspace with a local backend stops the shared infra,
    # whichever workspace it was (section 5.4).
    if stopped or n == 0:
        left = infra.users(ctx, docker)
        if not left:
            infra.down(ctx, docker)
    return 0


COMMAND = Command(
    path=("ws", "stop"),
    summary="stop a workspace, running or not; volumes are kept",
    description="Stop a workspace and remove its container, also when it is already stopped; its volumes\n"
                "are kept. The stop that leaves no running workspace with a local backend (or a\n"
                "test JVM) also stops the shared infra.",
    run=run,
    arguments=arguments,
    order=2,
)
