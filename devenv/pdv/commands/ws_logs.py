"""`pdv ws logs`: the log of a workspace's container."""

from ..command import Command, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--tail", metavar="N", type=int, default=50,
                        help="lines of the past to show first (default: 50)")
    parser.add_argument("--no-follow", dest="follow", action="store_false",
                        help="print and return instead of following the log")


def run(ctx, args):
    n = ctx.ws(args.ws)
    follow = ["-f"] if args.follow else []
    return ctx.docker.compose(ctx.compose_instance(n, "logs", *follow, f"--tail={args.tail}")).returncode


COMMAND = Command(
    path=("ws", "logs"),
    summary="show a workspace container's log",
    description="Show the log of a workspace's container: its last lines, then what it writes\n"
                "until interrupted. The services inside it log to their tmux windows.",
    run=run,
    arguments=arguments,
    order=5,
)
