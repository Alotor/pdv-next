"""`pdv svc ensure`: start if needed, wait until ready, print the URL."""

import json
import sys

from .. import infra, refresh, services
from ..command import Command, PdvError, add_ws


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--json", action="store_true",
                        help="print one JSON object per service (or one object for a single name)")
    parser.add_argument("--timeout", type=float, default=services.DEFAULT_ENSURE_TIMEOUT,
                        metavar="SEC",
                        help=f"seconds to wait for readiness (default {services.DEFAULT_ENSURE_TIMEOUT:g})")
    parser.add_argument("names", nargs="+", metavar="NAME",
                        help="services to ensure: " + ", ".join(services.KNOWN))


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
        if row.log_tail:
            lines.append("  --- log ---")
            lines.extend(f"  {line}" for line in row.log_tail.splitlines())
    return "\n".join(lines) + "\n"


def ensure_urls(inst) -> dict[str, str]:
    p = inst.ports
    return {
        "backend": services.BACKEND_URL,
        "frontend": inst.public_uri,
        "storybook": f"http://localhost:{p.storybook}",
        "exporter": services.EXPORTER_URL,
        "mcp": f"http://localhost:{p.mcp}/mcp",
        "serena": f"http://localhost:{p.serena}",
        "media-processor": services.MEDIA_PROCESSOR_URL,
        # What chrome://inspect takes, on the host (D75).
        "browser": f"localhost:{inst.browser_port}",
    }


def run(ctx, args):
    inst, shell = ctx.require_svc(args.ws)

    if args.timeout <= 0:
        raise PdvError("--timeout must be positive", 2)

    wanted, given = services.split(args.names)
    wanted = services.require_known(wanted)
    services.refuse_local_backend(shell, services.with_needs(wanted), inst.name)
    # Outside the try below: the infra's errors name the workspace themselves, when they concern it.
    try:
        infra.ensure_for(ctx, inst, services.with_needs(wanted))
    except KeyboardInterrupt:
        print(f"[{inst.name}] interrupted.", file=sys.stderr, flush=True)
        return 130
    refresh.before_start(ctx, inst, shell, services.with_needs(wanted),
                         stream=sys.stderr if args.json else None)
    try:
        results = services.ensure(shell, wanted, ctx.environ,
                                  timeout=args.timeout, urls=ensure_urls(inst),
                                  source=inst.source_path, given=given)
    except KeyboardInterrupt:
        print(f"[{inst.name}] interrupted; stopped {', '.join(wanted)}.", flush=True)
        return 130
    except PdvError as e:
        raise PdvError(f"[{inst.name}] {e}", e.status) from e

    if "browser" in wanted and not ctx.docker.publishes(inst.container, inst.browser_port):
        flag = "" if inst.n == 0 else f" --ws {inst.n}"
        print(f"[{inst.name}] note: the container does not publish the browser's port {inst.browser_port} "
              f"yet; agents in the container reach it, the host does not until "
              f"`pdv ws start{flag} --recreate`.", file=sys.stderr)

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
                "dead or idle), then wait until it answers. Needs are ensured first\n"
                "(storybook / frontend-tests → frontend). Every known service has a readiness\n"
                "probe. Exporter fails when either of its two panes ends. Failed starts include\n"
                "a log tail. Ctrl-C stops the service window. Exit 0 ready, 2 unknown, 3 build\n"
                "failed, 4 failed, 5 timeout, 130 interrupted.",
    run=run,
    arguments=arguments,
    order=2,
)
