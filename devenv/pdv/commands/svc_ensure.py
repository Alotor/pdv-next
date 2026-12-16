"""`pdv svc ensure`: start if needed, wait until ready, print the URL."""

import json

from .. import services
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--json", action="store_true",
                        help="print one JSON object per service (or one object for a single name)")
    parser.add_argument("--timeout", type=float, default=services.DEFAULT_ENSURE_TIMEOUT,
                        metavar="SEC",
                        help=f"seconds to wait for readiness (default {services.DEFAULT_ENSURE_TIMEOUT:g})")
    parser.add_argument("names", nargs="+", metavar="NAME",
                        help="services to ensure (readiness wait: backend, frontend)")


def format_text(ws_name: str, results: list[services.EnsureResult]) -> str:
    lines = []
    for row in results:
        lines.append(f"[{ws_name}] {row.name} {row.state}")
        if row.url:
            lines.append(f"  url: {row.url}")
        if row.build and row.build.get("status") == "failed":
            lines.append(f"  build failed: {row.build.get('error') or ''}")
        if row.waiting_for:
            lines.append(f"  waiting for: {row.waiting_for}")
    return "\n".join(lines) + "\n"


def run(ctx, args):
    n = ctx.ws(args.ws)
    inst = ctx.instance(n)
    state = ctx.docker.state(inst.container)
    if state != "running":
        raise PdvError(f"[{inst.name}] is not running"
                       + ("." if state is None else f" (state: {state})."), 1)

    if args.timeout <= 0:
        raise PdvError("--timeout must be positive", 2)

    wanted = services.require_known(args.names)
    urls = {
        "backend": services.BACKEND_URL,
        "frontend": inst.public_uri,
    }
    try:
        results = services.ensure(ctx.docker, inst.container, wanted, ctx.environ,
                                  timeout=args.timeout, urls=urls,
                                  source=inst.source_path)
    except KeyboardInterrupt:
        print(f"[{inst.name}] interrupted; stopped {', '.join(wanted)}.", flush=True)
        return 130
    except PdvError as e:
        raise PdvError(f"[{inst.name}] {e}", e.status) from e

    if args.json:
        payload = results[0].as_dict() if len(results) == 1 else [r.as_dict() for r in results]
        print(json.dumps(payload, indent=2))
    else:
        print(format_text(inst.name, results), end="")

    return max((r.exit_status for r in results), default=0)


COMMAND = Command(
    path=("svc", "ensure"),
    summary="start a service if needed and wait until it is ready",
    description="Start each named service when it is stopped (or restart it when its pane is\n"
                "dead or idle), then wait until it answers. Readiness: backend (/readyz on\n"
                "6060), frontend (shadow-cljs on 3448 and first :main/:worker compile).\n"
                "Ctrl-C stops the service window (not only the waiter). Exit 0 ready, 2\n"
                "unknown/unsupported, 3 ready with a failed build, 4 failed, 5 timeout, 130\n"
                "interrupted.",
    run=run,
    arguments=arguments,
    order=2,
)
