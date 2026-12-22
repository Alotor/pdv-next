"""`pdv svc restart`: stop then start; optional cache clear."""

from .. import infra, clean, refresh, services
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--clean", action="store_true",
                        help="clear this service's compile caches before starting again")
    parser.add_argument("names", nargs="+", metavar="NAME",
                        help="services to restart: " + ", ".join(services.KNOWN))


def run(ctx, args):
    inst, shell = ctx.require_svc(args.ws)
    wanted, given = services.split(args.names)
    wanted = services.require_known(wanted)
    # A service restarts in the mode it runs in, unless another is asked for.
    windows = services.windows_by_service(shell) or {}
    for name in wanted:
        if name in services.MODES and name not in given and services.mode_of(windows.get(name)):
            given[name] = services.mode_of(windows.get(name))
    services.refuse_local_backend(shell, services.with_needs(wanted), inst.name)
    # Outside the try below: the infra's errors name the workspace themselves, when they concern it.
    infra.ensure_for(ctx, inst, services.with_needs(wanted))
    refresh.before_start(ctx, inst, shell, services.with_needs(wanted))
    try:
        # Before the stop: a refused mode leaves the running service as it was.
        if given.get("exporter") == "run" and "exporter" in wanted:
            services.refuse_run_mode(inst.source_path)
        stopped = services.stop(shell, wanted)
        cleared: list[str] = []
        if args.clean:
            running = set(services.windows_by_service(shell) or {})
            cleared = clean.clear_for(shell, wanted, running)
        # What the stop took down with them (storybook and the tests with the frontend) comes back too.
        again = wanted + [name for name in stopped if name not in wanted]
        started = services.start(shell, again, ctx.environ, source=inst.source_path, given=given)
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
                "compile caches (--clean), then start again. Stopping the frontend also stops\n"
                "storybook and frontend-tests; the restart starts them again. Without --clean\n"
                "the caches follow PENPOT_DEVENV_CLEAN_CACHE (pdv sets auto: kept while the\n"
                "dependencies are the same). Storybook's cache is the frontend's: --clean on\n"
                "storybook alone keeps it while the frontend runs.",
    run=run,
    arguments=arguments,
    order=3,
)
