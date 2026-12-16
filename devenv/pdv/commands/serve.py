"""`pdv serve`: which checkout the workspace's nginx serves, the checkout's own or a worktree's."""

from .. import serving, services, worktrees
from ..command import Command, PdvError


def arguments(parser):
    parser.add_argument("name", nargs="?", metavar="NAME",
                        help=f"a worktree in <checkout>/.worktrees/, or {serving.CHECKOUT} for the checkout")
    parser.add_argument("--watch", action="store_true",
                        help="move the frontend watch to the worktree instead of building it once")
    parser.add_argument("--timeout", type=float, default=services.DEFAULT_ENSURE_TIMEOUT, metavar="SEC",
                        help="how long to wait for a moved frontend watch (default: %(default).0f)")


def show(ctx, lay, container: str) -> int:
    served = serving.name_of(worktrees.served(ctx, lay))
    watch = serving.watched(ctx.docker, container)
    print(f"[ws{lay.n}] serving {served}; the frontend watch "
          + ("is stopped" if watch is None else f"runs in {watch}"))
    return 0


def move_watch(ctx, lay, inst, name: str, timeout: float) -> None:
    """Moves the one frontend watch to the checkout `name` and waits until it has built."""
    docker, container = ctx.docker, inst.container
    if serving.watched(docker, container) is not None:
        services.stop(docker, container, ["frontend"])
    print(f"[serve] the frontend watch starts in {name}...")
    serving.start_watch(ctx, lay, container, name)
    state = serving.wait_ready(ctx, container, lay.checkout, inst.ports, timeout)
    if state != "ready":
        raise PdvError(f"the frontend watch in {name} is {state}; see pdv svc logs{lay.flag} frontend. "
                       "The served checkout is unchanged")


def run(ctx, args):
    lay = worktrees.layout(ctx)
    inst = ctx.instance(lay.n)
    container = inst.container
    if ctx.docker.state(container) != "running":
        raise PdvError(f"ws{lay.n} is not running; start it with pdv ws start{lay.flag}", 1)
    if args.name is None:
        if args.watch:
            raise PdvError("--watch needs the NAME of the checkout to watch", 2)
        return show(ctx, lay, container)
    name = args.name
    path = serving.check_name(lay, name)
    watch = serving.watched(ctx.docker, container)
    if name == serving.CHECKOUT:
        if watch not in (None, serving.CHECKOUT):
            move_watch(ctx, lay, inst, name, args.timeout)
    elif args.watch:
        if watch != name:
            move_watch(ctx, lay, inst, name, args.timeout)
    elif watch != name:
        serving.build(ctx, lay, container, name, path)
        if watch not in (None, serving.CHECKOUT):
            print(f"[serve] note: the frontend watch runs in {watch}; pdv serve {serving.CHECKOUT} "
                  "brings it back to the checkout")
    serving.select(ctx, lay, container, name)
    print(f"[ws{lay.n}] serving {name} at https://localhost:{inst.ports.public_https}")
    return 0


COMMAND = Command(
    path=("serve",),
    summary="serve a worktree's frontend against the workspace's backend, or the checkout's again",
    description="Make the workspace's nginx serve the frontend of a worktree of its checkout, or\n"
                "of the checkout itself (NAME penpot), against the same backend and data. Without\n"
                "--watch the worktree's frontend is built once (about 30 s with the compile cache\n"
                "pdv wt new copied), for a review; with --watch the frontend watch moves to the\n"
                "worktree, one watch at a time, for editing. pdv serve penpot serves the checkout\n"
                "again and moves the watch back. Without NAME, it prints what is served and where\n"
                "the frontend watch runs. A failed build leaves the served checkout as it was.",
    run=run,
    arguments=arguments,
)
