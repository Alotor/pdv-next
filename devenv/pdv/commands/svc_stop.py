"""`pdv svc stop`: close the tmux windows of named services."""

from .. import services
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("names", nargs="+", metavar="NAME",
                        help="services to stop: " + ", ".join(services.KNOWN))


def run(ctx, args):
    n = ctx.ws(args.ws)
    inst = ctx.instance(n)
    state = ctx.docker.state(inst.container)
    if state != "running":
        raise PdvError(f"[{inst.name}] is not running"
                       + ("." if state is None else f" (state: {state})."), 1)

    try:
        stopped = services.stop(ctx.docker, inst.container, args.names)
    except PdvError as e:
        raise PdvError(f"[{inst.name}] {e}", e.status) from e

    wanted = services.require_known(args.names)
    if not stopped:
        print(f"[{inst.name}] already stopped: {', '.join(wanted)}.")
        return 0
    extras = [s for s in stopped if s not in wanted]
    msg = f"[{inst.name}] stopped {', '.join(stopped)}."
    if extras:
        msg += f" (included {', '.join(extras)}, which depend on the service stopped)"
    print(msg)
    return 0


COMMAND = Command(
    path=("svc", "stop"),
    summary="stop services by closing their tmux windows",
    description="Stop one or more services in a running workspace by killing their tmux windows.\n"
                "Stopping frontend also stops storybook. Returns immediately.",
    run=run,
    arguments=arguments,
    order=2,
)
