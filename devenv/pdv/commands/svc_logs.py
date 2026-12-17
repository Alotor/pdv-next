"""`pdv svc logs`: print a service's `.devenv/logs/<name>.log`."""

from .. import devenv_dir, logs, services
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--since", metavar="DURATION",
                        help="show lines from this age onward (e.g. 5m, 2h); uses per-line timestamps")
    parser.add_argument("--follow", "-f", action="store_true",
                        help="keep printing new lines until interrupted")
    parser.add_argument("name", metavar="NAME",
                        help="service whose log to show: " + ", ".join(services.KNOWN))


def run(ctx, args):
    # Logs are files on the checkout; readable when the container is stopped.
    # Inside, there is one workspace (`--ws` ignored).
    inst = (ctx.instance(ctx.default_ws) if ctx.in_container
            else ctx.instance(ctx.ws(args.ws)))
    name = services.require_known([args.name])[0]
    path = devenv_dir.log_file(inst.source_path, name)
    if not path.is_file():
        raise PdvError(f"[{inst.name}] no log for {name} yet at {path}", 1)

    since = None
    fallback = None
    if args.since:
        since, fallback = logs.parse_since(args.since)

    if args.follow:
        try:
            logs.follow(path, since=since, since_fallback_tail=fallback)
        except KeyboardInterrupt:
            print()
            return 130
        return 0

    text = logs.read_plain(path, since=since, since_fallback_tail=fallback)
    if text:
        print(text, end="" if text.endswith("\n") else "\n")
    return 0


COMMAND = Command(
    path=("svc", "logs"),
    summary="print a service's log file under .devenv/logs/",
    description="Show the log written by tmux pipe-pane for one service\n"
                f"(`<workspace>/.devenv/logs/<name>.log`). Escape sequences are stripped.\n"
                "Each line is prefixed with a timestamp; --since filters by that. Logs without\n"
                "timestamps fall back to a scaled tail. --follow keeps printing until Ctrl-C.",
    run=run,
    arguments=arguments,
    order=4,
)
