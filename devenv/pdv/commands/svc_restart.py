"""`pdv svc restart`: stop then start; optional cache clear."""

from .. import clean, services
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--clean", action="store_true",
                        help="clear this service's compile caches before starting again")
    parser.add_argument("names", nargs="+", metavar="NAME",
                        help="services to restart: " + ", ".join(services.KNOWN))


def run(ctx, args):
    n = ctx.ws(args.ws)
    inst = ctx.instance(n)
    state = ctx.docker.state(inst.container)
    if state != "running":
        raise PdvError(f"[{inst.name}] is not running"
                       + ("." if state is None else f" (state: {state})."), 1)

    wanted = services.require_known(args.names)
    try:
        stopped = services.stop(ctx.docker, inst.container, wanted)
        cleared: list[str] = []
        if args.clean:
            # Clear for the services the caller named (and their needs' caches
            # when those services are in the restart set).
            cleared = clean.clear_for(ctx.docker, inst.container, wanted)
        started = services.start(ctx.docker, inst.container, wanted, ctx.environ,
                                 source=inst.source_path)
    except PdvError as e:
        raise PdvError(f"[{inst.name}] {e}", e.status) from e

    parts = []
    if stopped:
        parts.append(f"stopped {', '.join(stopped)}")
    else:
        parts.append(f"already stopped: {', '.join(wanted)}")
    if cleared:
        parts.append(f"cleared {', '.join(cleared)}")
    if started:
        parts.append(f"started {', '.join(started)}")
    else:
        parts.append("nothing to start")
    print(f"[{inst.name}] " + "; ".join(parts) + ".")
    return 0


COMMAND = Command(
    path=("svc", "restart"),
    summary="stop then start services (optionally clearing caches)",
    description="Restart one or more services: stop their tmux windows, optionally clear\n"
                "compile caches (--clean), then start again. Needs and dependents follow\n"
                "start/stop. Until Penpot keeps caches by default, a frontend restart still\n"
                "clears via watch:app even without --clean.",
    run=run,
    arguments=arguments,
    order=3,
)
