"""`pdv test`: run a module's tests in the workspace, without a JVM it already has."""

import json
import re
import sys
import time

from .. import devenv_dir, recipes, report, services
from ..command import Command, PdvError, add_ws
from ..devenv_dir import CONTAINER_PENPOT
from . import serve as serve_command
from . import ws_exec

MODULES = ("backend", "frontend", "common", "exporter", "e2e")
SCRIPT = f"{recipes.CONTAINER_BIN}/run-tests"
# run-tests' exit statuses (plans/new-devenv-test.md).
STATUS = {0: "passed", 1: "failed", 2: "build-failed", 3: "busy", 64: "usage", 130: "interrupted"}
ENSURE_TIMEOUT = 600.0
_WITH_BASHRC = 'source "$HOME/.bashrc" >/dev/null 2>&1; exec "$@"'


def arguments(parser):
    add_ws(parser)
    parser.add_argument("module", choices=MODULES, help="the module whose tests run")
    parser.add_argument("--focus", action="append", default=[], metavar="ID",
                        help="a namespace or a namespace/var; repeat for more")
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--isolated", action="store_true",
                     help="backend: run under scripts/run-isolated, with a private PostgreSQL and Valkey "
                          "(the default for the whole suite)")
    how.add_argument("--warm", action="store_true",
                     help="backend: run in the warm test JVM (the default with --focus)")
    parser.add_argument("--postgres-version", choices=("16", "18"), help="the PostgreSQL of an isolated run")
    parser.add_argument("--wait", action="store_true",
                        help="wait for another run in this checkout, or for a free test JVM slot, "
                             "instead of exiting 3")
    parser.add_argument("--json", action="store_true",
                        help="print the runner's output on stderr and one JSON object on stdout")
    parser.add_argument("--project", metavar="P", help="e2e: the Playwright project (default)")
    parser.add_argument("--grep", metavar="G", help="e2e: only the tests whose title matches")
    parser.add_argument("extra", nargs="*", metavar="-- ARGS",
                        help="e2e: more arguments for `playwright test`, after --")


def container_checkout(ctx) -> str:
    """The checkout to test, by its container path: a worktree pdv runs from, or the workspace's own."""
    if ctx.worktree is None:
        return CONTAINER_PENPOT
    return f"{CONTAINER_PENPOT}/{ctx.worktree.relative_to(ctx.checkout).as_posix()}"


def on_server(shell, module: str, checkout: str) -> bool:
    """Whether the module's running shadow-cljs server watches `checkout`, so its compile can be reused."""
    if module not in ("frontend", "exporter"):
        return False
    windows = services.windows_by_service(shell) or {}
    if module not in windows or services.mode_of(windows[module]) == "static":
        return False
    if module == "exporter":
        return checkout == CONTAINER_PENPOT
    watched = services.recorded_watch(shell) or services.watched_checkout(shell) or CONTAINER_PENPOT
    return watched == checkout


def counts(output: str) -> dict:
    """The tests, assertions, failures and errors the runners printed, summed over their summaries."""
    total = {"tests": 0, "assertions": 0, "fail": 0, "error": 0}
    found = False
    # clojure.test and cljs.test: "Ran 3 tests containing 6 assertions." then "1 failures, 0 errors."
    for m in re.finditer(r"Ran (\d+) tests containing (\d+) assertions\.\s*\n\s*(\d+) failures, (\d+) errors", output):
        found = True
        for key, value in zip(total, m.groups()):
            total[key] += int(value)
    # kaocha: "3 tests, 6 assertions, 1 errors, 1 failures." (errors only when there are some)
    for m in re.finditer(r"(\d+) tests, (\d+) assertions(?:, (\d+) errors)?(?:, (\d+) pending)?, (\d+) failures", output):
        found = True
        tests, assertions, errors, _pending, failures = m.groups()
        total["tests"] += int(tests)
        total["assertions"] += int(assertions)
        total["error"] += int(errors or 0)
        total["fail"] += int(failures)
    # The warm JVM's user/run-tests!: "=> {:test 2, :pass 5, :fail 0, :error 0}" when it passes,
    # "1 failures, 0 errors in 3 tests" in the exception when it does not.
    if not found:
        m = re.search(r"\{:test (\d+), :pass (\d+), :fail (\d+), :error (\d+)\}", output)
        if m:
            tests, passed, failures, errors = map(int, m.groups())
            return {"tests": tests, "assertions": passed + failures + errors, "fail": failures, "error": errors}
        m = re.search(r"(\d+) failures, (\d+) errors in (\d+) tests", output)
        if m:
            failures, errors, tests = map(int, m.groups())
            return {"tests": tests, "fail": failures, "error": errors}
    return total if found else {}


def warm_run(args) -> bool:
    """Whether the run goes to the warm backend test JVM."""
    return args.module == "backend" and bool(args.warm or (args.focus and not args.isolated))


def ensure_testjvm(ctx, inst, shell, env) -> None:
    """The workspace's warm JVM as the testjvm service, started when it is not ready.

    A worktree's warm JVM is test-repl's own, on a port of its own (run-tests).
    """
    result = services.ensure(shell, ["testjvm"], dict(env), timeout=ENSURE_TIMEOUT,
                             source=inst.source_path)[-1]
    if result.exit_status not in (0, 3):
        tail = f"\n{result.log_tail}" if result.log_tail else ""
        raise PdvError(f"[{inst.name}] the warm test JVM (pdv svc testjvm) did not start: {result.state}{tail}", 2)


def compiler(module: str, args, server: bool) -> str:
    if module == "backend":
        return "warm" if warm_run(args) else "isolated"
    if module == "common":
        return "jvm"
    return "server" if server else "jvm"


def ensure_frontend(ctx, inst, shell, env) -> None:
    """The compiled frontend the e2e server serves: the frontend in the mode it runs in, or static."""
    windows = services.windows_by_service(shell) or {}
    mode = services.mode_of(windows["frontend"]) if "frontend" in windows else "static"
    if "frontend" not in windows:
        print(f"[{inst.name}] the e2e suite needs a compiled frontend: starting frontend:static",
              file=sys.stderr, flush=True)
    [result] = [r for r in services.ensure(shell, ["frontend"], dict(env), timeout=ENSURE_TIMEOUT,
                                           source=inst.source_path, given={"frontend": mode})
                if r.name == "frontend"]
    if result.state != "ready":
        flag = "" if inst.n == 0 or ctx.in_container else f" --ws {inst.n}"
        raise PdvError(f"[{inst.name}] the frontend is {result.state}; see `pdv svc logs{flag} frontend`", 2)


def run_e2e(ctx, args, inst, shell, checkout, env) -> int:
    if checkout == CONTAINER_PENPOT:
        ensure_frontend(ctx, inst, shell, env)
    report.serve(shell)
    env += [("PDV_TEST_REPORT_DIR", f"{CONTAINER_PENPOT}/{report.REPORT_DIR}"),
            ("PDV_TEST_JSON", f"{CONTAINER_PENPOT}/{report.JSON_FILE}")]
    argv = [SCRIPT, checkout, "e2e"]
    if args.project:
        argv += ["--project", args.project]
    if args.grep:
        argv += ["--grep", args.grep]
    if args.extra:
        argv += ["--", *args.extra]
    command = ("sudo", "-EH", "-u", "penpot", "bash", "-c", _WITH_BASHRC, "pdv", *argv)
    started = time.monotonic()
    if args.json:
        r = shell.exec(*command, env=env, capture=True)
        sys.stderr.write(r.stdout)
        sys.stderr.write(r.stderr)
        status = r.returncode
    else:
        status = shell.exec(*command, env=env, tty=sys.stdin.isatty() and sys.stdout.isatty()).returncode
    host = str(inst.source_path)
    to_host = (lambda p: p) if ctx.in_container else (
        lambda p: host + p[len(CONTAINER_PENPOT):] if p.startswith(CONTAINER_PENPOT + "/") else p)
    data = report.read(inst.source_path / report.JSON_FILE) or {}
    failed = report.failures(data, to_host)
    stats = data.get("stats", {})
    address = report.url(inst.ports.public_http)
    if args.json:
        print(json.dumps({
            "workspace": inst.name, "module": "e2e", "checkout": checkout,
            "project": args.project or "default", "grep": args.grep,
            "status": STATUS.get(status, "error"), "exit": status,
            "seconds": round(time.monotonic() - started, 1),
            "passed": stats.get("expected"), "failed": stats.get("unexpected"),
            "flaky": stats.get("flaky"), "skipped": stats.get("skipped"),
            "report": address, "failures": failed,
        }, indent=2))
        return status
    for f in failed:
        print(f"\nFAILED {f['test']}\n  {f['error']}")
        for kind, path in f.get("files", {}).items():
            print(f"  {kind + ':':<10}{path}")
    if data:
        print(f"\nReport: {address}")
    return status


def run(ctx, args):
    inst, shell = ctx.require_svc(args.ws)
    e2e_only = [o for o, v in (("--project", args.project), ("--grep", args.grep), ("ARGS", args.extra)) if v]
    if args.module != "e2e" and e2e_only:
        raise PdvError(f"{', '.join(e2e_only)} are for the e2e tests", 64)
    if args.module == "e2e" and args.focus:
        raise PdvError("--focus is for the unit tests; the e2e tests take --grep", 64)
    if args.module != "backend" and (args.isolated or args.warm or args.postgres_version):
        raise PdvError("--isolated, --warm and --postgres-version are for the backend's tests", 64)
    if args.postgres_version and args.warm:
        raise PdvError("--postgres-version is for an isolated run", 64)
    devenv_dir.ensure_layout(inst.source_path)
    recipes.install(inst.source_path)
    checkout = container_checkout(ctx)
    server = on_server(shell, args.module, checkout)

    env = serve_command.build_env(ctx.environ, ws_exec.config_pairs(ctx, inst.n))
    env += [("PDV_TEST_MODE", "isolated" if args.isolated else "warm" if args.warm else "default"),
            ("PDV_TEST_SERVER", "1" if server else "0"),
            ("PDV_TEST_WAIT", "1" if args.wait else "0")]
    if args.postgres_version:
        env.append(("PDV_TEST_PG_VERSION", args.postgres_version))
    if args.module == "e2e":
        return run_e2e(ctx, args, inst, shell, checkout, env)
    argv = [SCRIPT, checkout, args.module]
    for f in args.focus:
        argv += ["--focus", f]
    command = ("sudo", "-EH", "-u", "penpot", "bash", "-c", _WITH_BASHRC, "pdv", *argv)

    started = time.monotonic()
    if warm_run(args) and checkout == CONTAINER_PENPOT:
        ensure_testjvm(ctx, inst, shell, env)
    if not args.json:
        terminal = sys.stdin.isatty() and sys.stdout.isatty()
        return shell.exec(*command, env=env, tty=terminal).returncode
    r = shell.exec(*command, env=env, capture=True)
    sys.stderr.write(r.stdout)
    sys.stderr.write(r.stderr)
    status = r.returncode
    print(json.dumps({
        "workspace": inst.name,
        "module": args.module,
        "focus": args.focus,
        "checkout": checkout,
        "compiler": compiler(args.module, args, server),
        "status": STATUS.get(status, "error"),
        "exit": status,
        "seconds": round(time.monotonic() - started, 1),
        **counts(r.stdout + r.stderr),
    }, indent=2))
    return status


COMMAND = Command(
    path=("test",),
    summary="run a module's tests in the workspace",
    description="Run the tests of backend, frontend, common or exporter, or the e2e suite, in the\n"
                "workspace's container,\n"
                "reusing what runs there:\n\n"
                "  backend   --focus runs in a warm test JVM (backend/scripts/test-repl), after it\n"
                "            reloads what changed; the whole suite runs under scripts/run-isolated,\n"
                "            with a private PostgreSQL and Valkey\n"
                "  frontend  the :test build on the running watcher's shadow-cljs server, or in a\n"
                "  exporter  JVM of its own when the watcher is down; then node runs the tests\n"
                "  common    kaocha, then the ClojureScript tests, in a JVM of its own\n"
                "  e2e       the frontend's Playwright suite (--project default), against the compiled\n"
                "            frontend, started static when it is down; prints each failed test with its\n"
                "            expected, actual and diff images, and the HTML report's address, which the\n"
                "            workspace's nginx serves at /playwright-report/\n\n"
                "Run from a worktree, it tests the worktree. One run at a time per checkout, and\n"
                "at most [tests] max_parallel test JVMs in the container (2); a JVM it starts gets\n"
                "[tests] heap.\n\n"
                "Exit status: 0 passed, 1 a test failed or none matched, 2 the build, the reload\n"
                "or a JVM's start failed, 3 busy (see --wait), 64 bad usage, 130 interrupted.\n\n"
                "  pdv test backend --focus backend-tests.rpc-team-test\n"
                "  pdv test frontend --focus frontend-tests.logic.groups-test --json\n"
                "  pdv test e2e --grep \"text editor\"",
    run=run,
    arguments=arguments,
    order=5,
)
