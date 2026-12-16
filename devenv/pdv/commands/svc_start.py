"""`pdv svc start`: open tmux windows and send each service's start command."""

from .. import services
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("names", nargs="+", metavar="NAME",
                        help="services to start: " + ", ".join(services.KNOWN))


def run(ctx, args):
    n = ctx.ws(args.ws)
    inst = ctx.instance(n)
    state = ctx.docker.state(inst.container)
    if state != "running":
        raise PdvError(f"[{inst.name}] is not running"
                       + ("." if state is None else f" (state: {state})."), 1)

    wanted = services.require_known(args.names)
    try:
        started = services.start(ctx.docker, inst.container, wanted, ctx.environ,
                                 source=inst.source_path)
    except PdvError as e:
        raise PdvError(f"[{inst.name}] {e}", e.status) from e

    skipped = [name for name in wanted if name not in started]
    if started:
        print(f"[{inst.name}] started {', '.join(started)}.")
    if skipped:
        print(f"[{inst.name}] already running: {', '.join(skipped)}.")
    if not started and not skipped:
        print(f"[{inst.name}] nothing to start.")
    return 0


COMMAND = Command(
    path=("svc", "start"),
    summary="start services in new tmux windows",
    description="Start one or more services in a running workspace: create each missing tmux\n"
                "window and send the same commands start-workspace.sh uses. Already-running\n"
                "services are left alone. Returns immediately (no readiness wait yet).",
    run=run,
    arguments=arguments,
    order=3,
)
