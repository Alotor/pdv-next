"""`pdv svc logs`: print a service's `.devenv/logs/<name>.log`."""

from .. import devenv_dir, logs, services
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--since", metavar="DURATION",
                        help="tail roughly matching this age (e.g. 5m, 2h); no per-line timestamps yet")
    parser.add_argument("--follow", "-f", action="store_true",
                        help="keep printing new lines until interrupted")
    parser.add_argument("name", metavar="NAME",
                        help="service whose log to show: " + ", ".join(services.KNOWN))


def run(ctx, args):
    n = ctx.ws(args.ws)
    inst = ctx.instance(n)
    name = services.require_known([args.name])[0]
    path = devenv_dir.log_file(inst.source_path, name)
    if not path.is_file():
        raise PdvError(f"[{inst.name}] no log for {name} yet at {path}", 1)

    tail = None
    if args.since:
        _, tail = logs.parse_since(args.since)

    if args.follow:
        try:
            logs.follow(path, tail=tail)
        except KeyboardInterrupt:
            print()
            return 130
        return 0

    text = logs.read_plain(path, tail=tail)
    if text:
        print(text, end="" if text.endswith("\n") else "\n")
    return 0


COMMAND = Command(
    path=("svc", "logs"),
    summary="print a service's log file under .devenv/logs/",
    description="Show the log written by tmux pipe-pane for one service\n"
                f"(`<workspace>/.devenv/logs/<name>.log`). Escape sequences are stripped.\n"
                "--since keeps a scaled tail until lines carry timestamps. --follow keeps\n"
                "printing until Ctrl-C.",
    run=run,
    arguments=arguments,
    order=4,
)
