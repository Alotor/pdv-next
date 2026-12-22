"""`pdv svc start`: open tmux windows and send each service's start command."""

from .. import infra, refresh, services
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("names", nargs="+", metavar="NAME",
                        help="services to start: " + ", ".join(services.KNOWN))


def run(ctx, args):
    inst, shell = ctx.require_svc(args.ws)
    wanted, given = services.split(args.names)
    wanted = services.require_known(wanted)
    expanded = services.with_needs(wanted)
    services.refuse_local_backend(shell, services.with_needs(wanted), inst.name)
    # Outside the try below: the infra's errors name the workspace themselves, when they concern it.
    infra.ensure_for(ctx, inst, services.with_needs(wanted))
    refresh.before_start(ctx, inst, shell, services.with_needs(wanted))
    try:
        started = services.start(shell, wanted, ctx.environ, source=inst.source_path, given=given)
    except PdvError as e:
        raise PdvError(f"[{inst.name}] {e}", e.status) from e

    skipped = [name for name in expanded if name not in started]
    extras = [name for name in started if name not in wanted]
    if started:
        msg = f"[{inst.name}] started {', '.join(started)}."
        if extras:
            msg += f" (included {', '.join(extras)}, which the service needs)"
        print(msg)
    if skipped:
        print(f"[{inst.name}] already running: {', '.join(skipped)}.")
    if not started and not skipped:
        print(f"[{inst.name}] nothing to start.")
    return 0


COMMAND = Command(
    path=("svc", "start"),
    summary="start services in new tmux windows",
    description="Start one or more services in a running workspace: create each missing tmux\n"
                "window and send the lines `pdv ws start` sends. Needs are started\n"
                "first (storybook / frontend-tests → frontend). Already-running services are\n"
                "left alone. Returns immediately (no readiness wait).",
    run=run,
    arguments=arguments,
    order=4,
)
