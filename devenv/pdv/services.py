"""Service names for `--services`, and `pdv svc` start / stop / status / ensure.

pdv opens every start's windows itself, a plain start's included, with the
lines below (D52, D53). The frontend, storybook and exporter windows run
pdv's watch scripts while the branch's recipe is develop's (`recipes`), and
the branch's own `./scripts/watch` otherwise; the backend window runs
`start-dev` through pdv's `backend-start`.

Status: a missing window is `stopped`. A live window is `starting` /
`ready` / `failed` (pane dead or idle shell) via readiness probes.
Ensure waits on readiness for every known service.
"""

import shlex
import time
from collections.abc import Mapping
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path

from . import config_env, devenv_dir, locks, logs, readiness, recipes, tmux
from .command import PdvError
from .docker import Docker
from .shell import DockerShell, Shell

# Names `--services` accepts. A name may carry its mode: `frontend:static`.
KNOWN = (
    "frontend", "storybook", "exporter", "backend", "mcp", "serena",
    "media-processor", "wasm", "plugins", "frontend-tests", "testjvm",
)

# Short names accepted wherever a service is named.
ALIASES = {"front": "frontend", "back": "backend"}

# Modes `--services` accepts after a colon (backend:remote is separate: no window).
MODES = {
    "frontend": frozenset({"watch", "static"}),
}
MODE_VARIABLE = "PENPOT_DEVENV_FRONTEND_MODE"
# storybook / frontend-tests need the frontend's shadow-cljs watch server.
NEEDS_FRONTEND_WATCH = frozenset({"storybook", "frontend-tests"})
STATIC_BUILT = "[frontend-build] built"

ENSURE_READY = frozenset(KNOWN)

BACKEND_URL = "http://127.0.0.1:6060"
EXPORTER_URL = readiness.EXPORTER_HTTP
MEDIA_PROCESSOR_URL = readiness.MEDIA_PROCESSOR_HTTP
DEFAULT_ENSURE_TIMEOUT = 300.0
ENSURE_POLL = 1.0
LOG_TAIL_LINES = 40

# tmux window name → service (as the image's start-tmux.sh names them).
WINDOW_TO_SERVICE = {
    "frontend watch": "frontend",
    "frontend storybook": "storybook",
    "exporter": "exporter",
    "backend": "backend",
    "mcp": "mcp",
    "serena": "serena",
    "media-processor": "media-processor",
    "wasm": "wasm",
    "plugins": "plugins",
    "frontend-tests": "frontend-tests",
    "testjvm": "testjvm",
}
SERVICE_TO_WINDOW = {service: window for window, service in WINDOW_TO_SERVICE.items()}

# Stopping a service also stops these (section 5.4).
DEPENDENTS = {
    "frontend": ("storybook", "frontend-tests"),
}

# Starting / ensuring a service also brings these up first (section 5.4 needs).
NEEDS = {
    "storybook": ("frontend",),
    "frontend-tests": ("frontend",),
}

# Shell lines sent into a new window. Use ~/… : tmux new-window from docker exec
# starts in /.
START_LINES = {
    "frontend": ("cd ~/penpot/frontend", "./scripts/watch app"),
    "storybook": ("cd ~/penpot/frontend", "./scripts/watch storybook"),
    "exporter": ("cd ~/penpot/exporter", "rm -f target/app.js*", "./scripts/watch"),
    "backend": ("cd ~/penpot/backend", "./scripts/start-dev"),
    "mcp": ("cd ~/penpot/mcp", "./scripts/start-mcp-devenv"),
    "serena": (),  # built by start_lines() from SERENA_CONTEXT
    "media-processor": ("cd ~/penpot/media-processor", "pnpm run start:dev"),
    "wasm": ("cd ~/penpot/render-wasm", "./watch frontend"),
    "plugins": ("cd ~/penpot/plugins",
                "pnpm --filter @penpot/plugins-runtime run build:watch"),
    "frontend-tests": (
        "cd ~/penpot/frontend",
        "nodemon -C -d 2 -w target/tests --exec 'node target/tests/test.js'",
    ),
}
# The warm backend test JVM: the JVM backend/scripts/test-repl starts, with its
# arguments, so test-repl finds it on its port and `test-repl stop` stops it. A
# JVM test-repl started on its own is stopped first: the window's replaces it.
TESTJVM = ("cd ~/penpot/backend",
           "./scripts/test-repl stop; PENPOT_FLAGS=enable-backend-asserts "
           'JDK_JAVA_OPTIONS="${PENPOT_DEVENV_TEST_HEAP:+-Xmx$PENPOT_DEVENV_TEST_HEAP }${JDK_JAVA_OPTIONS:-}" '
           "clojure -J-Dlog4j2.configurationFile=log4j2-devenv-repl.xml "
           f"-M:dev -m nrepl.cmdline --bind 127.0.0.1 --port {readiness.TESTJVM_PORT}")
START_LINES["testjvm"] = TESTJVM
EXPORTER_SECOND_PANE = ("cd ~/penpot/exporter", "./scripts/wait-and-start.sh")

# The lines that replace START_LINES' when pdv's scripts are installed (recipes).
PDV_LINES = {
    "frontend": ("cd ~/penpot/frontend", f"{recipes.CONTAINER_BIN}/frontend-watch app"),
    "storybook": ("cd ~/penpot/frontend", f"{recipes.CONTAINER_BIN}/frontend-watch storybook"),
    "exporter": ("cd ~/penpot/exporter", "rm -f target/app.js*", f"{recipes.CONTAINER_BIN}/exporter-watch"),
    "backend": ("cd ~/penpot/backend", f"{recipes.CONTAINER_BIN}/backend-start"),
}

# What a start with no selection opens, as the image's start-tmux.sh does; mcp and serena when asked for.
PLAIN = ("frontend", "storybook", "exporter", "backend")

# Run before a service's start line, which runs only when it succeeds. The lock
# keeps two windows of one folder from installing its dependencies at once.
_FRONTEND_SETUP = "flock /tmp/pdv-setup-frontend ./scripts/setup"
SETUP = {
    "frontend": _FRONTEND_SETUP,
    "storybook": _FRONTEND_SETUP,
    "frontend-tests": _FRONTEND_SETUP,
    "exporter": "flock /tmp/pdv-setup-exporter ./scripts/setup",
    "mcp": "flock /tmp/pdv-setup-mcp sh -c './scripts/setup && pnpm run build'",
    "serena": ('{ [ -z "${SERENA_UPDATE_VERSION:-}" ] || sudo -E uv tool install -p 3.13 '
               '"serena-agent@$SERENA_UPDATE_VERSION" --prerelease=allow; }'),
}

VARIABLE = "PENPOT_DEVENV_SERVICES"


@dataclass(frozen=True)
class StatusRow:
    name: str
    state: str  # stopped | running | starting | ready | failed
    window: str | None = None
    panes: int | None = None
    build: dict | None = None
    waiting_for: str | None = None

    def as_dict(self) -> dict:
        row = {"name": self.name, "state": self.state}
        if self.window is not None:
            row["window"] = self.window
        if self.panes is not None:
            row["panes"] = self.panes
        if self.build is not None:
            row["build"] = self.build
        if self.waiting_for is not None:
            row["waiting_for"] = self.waiting_for
        return row


@dataclass(frozen=True)
class EnsureResult:
    name: str
    state: str
    exit_status: int
    url: str | None = None
    waiting_for: str | None = None
    build: dict | None = None
    log_tail: str | None = None

    def as_dict(self) -> dict:
        row: dict = {"name": self.name, "state": self.state}
        if self.url is not None:
            row["url"] = self.url
        if self.build is not None:
            row["build"] = self.build
        elif self.state == "ready":
            row["build"] = {"status": "ok"}
        if self.waiting_for is not None:
            row["waiting_for"] = self.waiting_for
        if self.log_tail is not None:
            row["log_tail"] = self.log_tail
        return row


def parse(raw: str) -> tuple[list[str], bool, dict[str, str]]:
    """The window names in LIST, whether `backend:remote` was asked for, and modes.

    `backend:remote` does not open a backend window; `--backend-uri` supplies
    the address. `frontend:static` / `frontend:watch` set that service's mode.
    """
    remote_backend = False
    names: list[str] = []
    modes: dict[str, str] = {}
    seen: set[str] = set()
    unknown: set[str] = set()
    for part in (p.strip() for p in raw.split(",") if p.strip()):
        name, sep, mode = part.partition(":")
        name = ALIASES.get(name, name)
        if sep:
            if name == "backend" and mode == "remote":
                remote_backend = True
                continue
            allowed = MODES.get(name)
            if allowed is not None and mode in allowed:
                if name not in seen:
                    seen.add(name)
                    names.append(name)
                modes[name] = mode
                continue
            unknown.add(part)
            continue
        if name not in KNOWN:
            unknown.add(name)
            continue
        if name not in seen:
            seen.add(name)
            names.append(name)
    if unknown:
        mode_forms = [f"{n}:{m}" for n, ms in MODES.items() for m in sorted(ms)]
        known = ", ".join(KNOWN) + ", backend:remote, " + ", ".join(mode_forms)
        bad = ", ".join(sorted(unknown))
        raise PdvError(f"unknown service{'s' if len(unknown) > 1 else ''}: {bad} "
                       f"(known: {known})", 2)
    return names, remote_backend, modes


def assert_modes_ok(names: list[str], modes: Mapping[str, str]) -> None:
    """Refuse combinations the modes cannot support (storybook needs watch)."""
    if modes.get("frontend") == "static":
        bad = [n for n in names if n in NEEDS_FRONTEND_WATCH]
        if bad:
            raise PdvError(
                f"{', '.join(bad)} needs frontend in watch mode; "
                "omit them or use frontend:watch", 2)


def with_agentic(names: list[str], agentic: bool) -> list[str]:
    """`--agentic` adds mcp and serena when a list was given."""
    if not agentic:
        return names
    out = list(names)
    for extra in ("mcp", "serena"):
        if extra not in out:
            out.append(extra)
    return out


def encode(names: list[str]) -> str:
    return ",".join(names)


def plain(environ: Mapping[str, str], agentic: bool) -> list[str]:
    """The services a start with no selection opens: the image's start-tmux.sh's set."""
    names = list(PLAIN)
    if agentic or "enable-mcp" in environ.get("PENPOT_FLAGS", "").split():
        names.append("mcp")
    if agentic or environ.get("SERENA_ENABLED") == "true":
        names.append("serena")
    return names


def start_session(docker: Docker, container: str, env: list[tuple[str, str]],
                  names: list[str], source: Path | None = None,
                  first_in_shell: bool = False, once: list[tuple[str, str]] = ()) -> None:
    """Open the services' windows in a new session, as `pdv svc start` does.

    With `first_in_shell`, the first service takes the session's first window,
    as in the image's start, instead of a window after a `shell` one. `once` are
    variables for these windows only, not the session: a later start does not see them.
    """
    shell = DockerShell(docker, container)
    created = tmux.ensure_session(shell, env)
    started = start(shell, names, dict(env), source=source, first_in_shell=first_in_shell and created,
                    once=once)
    if started:
        tmux.select_window(shell, SERVICE_TO_WINDOW[started[0]])


# A watcher for another checkout, which `pdv serve --watcher` has prepared:
# installed, with its renderer output, so the watch does neither.
OTHER_FRONTEND = ("PENPOT_DEVENV_WATCH_INSTALL=false PENPOT_DEVENV_WASM_BUILD=false "
                  f"{recipes.CONTAINER_BIN}/frontend-watch app")


def start_lines(name: str, environ: Mapping[str, str], tree: Path | None = None,
                checkout: str | None = None) -> list[str]:
    """The shell lines that start a service in its window, its setup first.

    With the checkout's `tree`, where pdv's scripts are installed, a service they
    cover runs them while the branch's recipe is the one they copy. A frontend
    `checkout` other than the workspace's, by its container path, runs pdv's
    watch there (`pdv serve --watcher`). `frontend.mode=static` runs
    `frontend-build` once on the workspace checkout.
    """
    if name == "frontend" and checkout is not None:
        return [f"cd {checkout}/frontend", OTHER_FRONTEND]
    if name == "frontend" and environ.get(MODE_VARIABLE) == "static":
        lines = ["cd ~/penpot/frontend",
                 f"{recipes.CONTAINER_BIN}/frontend-build {devenv_dir.CONTAINER_PENPOT}"]
    elif name == "serena":
        context = environ.get("SERENA_CONTEXT", "desktop-app")
        lines = [f"serena start-mcp-server --transport streamable-http --port 14281 "
                 f"--project penpot --context {context} --host 0.0.0.0"]
    elif tree is not None and name in PDV_LINES and (
            name not in recipes.MODULE or recipes.matches(tree, recipes.MODULE[name])):
        lines = list(PDV_LINES[name])
    else:
        lines = list(START_LINES[name])
    if name in SETUP:
        lines[-1] = f"{SETUP[name]} && {lines[-1]}"
    return lines


def _frontend_static(environ: Mapping[str, str]) -> bool:
    return environ.get(MODE_VARIABLE) == "static"


def _static_build_ok(source: Path | None) -> bool | None:
    """True when the frontend log shows a finished frontend-build; False on failure text."""
    if source is None:
        return None
    text = logs.read_plain(devenv_dir.log_file(source, "frontend"), tail=200)
    if STATIC_BUILT in text:
        return True
    if "[frontend-build]" in text and ("error" in text.lower() or "failed" in text.lower()):
        return False
    return None


def _classify(shell: Shell, name: str, window: tmux.Window | None,
              source: Path | None = None,
              environ: Mapping[str, str] | None = None) -> StatusRow:
    environ = environ or {}
    static = name == "frontend" and _frontend_static(environ)
    if window is None:
        if static:
            ok = _static_build_ok(source)
            if ok is True:
                return StatusRow(name, "ready", build={"status": "ok"})
            if ok is False:
                return StatusRow(name, "failed", build={"status": "failed"})
        return StatusRow(name, "stopped")
    if tmux.pane_dead(shell, window.name) is True:
        if static:
            ok = _static_build_ok(source)
            if ok is True:
                return StatusRow(name, "ready", window.name, window.panes,
                                 build={"status": "ok"})
        return StatusRow(name, "failed", window.name, window.panes)
    # Typed start leaves a shell in the window; Ctrl-C / crash leaves it idle.
    if tmux.pane_busy(shell, window.name) is False:
        if static:
            ok = _static_build_ok(source)
            if ok is True:
                return StatusRow(name, "ready", window.name, window.panes,
                                 build={"status": "ok"})
            if ok is False:
                return StatusRow(name, "failed", window.name, window.panes,
                                 build={"status": "failed"})
        return StatusRow(name, "failed", window.name, window.panes)
    if static:
        return StatusRow(name, "starting", window.name, window.panes,
                         waiting_for="frontend-build")
    probe = readiness.probe(name, shell, window.name, source=source)
    return StatusRow(name, probe.state, window.name, window.panes,
                     build=probe.build, waiting_for=probe.waiting_for)


def status_rows(shell: Shell,
                source: Path | None = None,
                environ: Mapping[str, str] | None = None) -> list[StatusRow] | None:
    """One row per known service from the tmux session, or None if there is none."""
    windows = tmux.list_windows(shell)
    if windows is None:
        return None
    env = {**dict(config_env.session_settings(shell)), **(environ or {})}
    by_service: dict[str, tmux.Window] = {}
    for window in windows:
        name = WINDOW_TO_SERVICE.get(window.name)
        if name and name not in by_service:
            by_service[name] = window
    return [_classify(shell, name, by_service.get(name), source, env)
            for name in KNOWN]


def require_known(names: list[str]) -> list[str]:
    """Deduped known service names, aliases resolved, or raise on an unknown one."""
    names = [ALIASES.get(n, n) for n in names]
    unknown = sorted({n for n in names if n not in KNOWN})
    if unknown:
        raise PdvError(f"unknown service{'s' if len(unknown) > 1 else ''}: {', '.join(unknown)} "
                       f"(known: {', '.join(KNOWN)})", 2)
    seen: set[str] = set()
    out: list[str] = []
    for name in names:
        if name not in seen:
            seen.add(name)
            out.append(name)
    return out


def with_needs(names: list[str]) -> list[str]:
    """`names` plus each service's needs first (deduped, stable order)."""
    names = require_known(names)
    out: list[str] = []
    seen: set[str] = set()

    def add(name: str) -> None:
        if name in seen:
            return
        for dep in NEEDS.get(name, ()):
            add(dep)
        seen.add(name)
        out.append(name)

    for name in names:
        add(name)
    return out


def _windows_by_service(shell: Shell) -> dict[str, tmux.Window] | None:
    windows = tmux.list_windows(shell)
    if windows is None:
        return None
    by_service = {}
    for window in windows:
        name = WINDOW_TO_SERVICE.get(window.name)
        if name and name not in by_service:
            by_service[name] = window
    return by_service


def windows_by_service(shell: Shell) -> dict | None:
    """The services that have a window; None when there is no session."""
    return _windows_by_service(shell)


def stop(shell: Shell, names: list[str]) -> list[str]:
    """Kill the tmux windows for `names` (and dependents). Returns what was stopped."""
    names = require_known(names)
    by_service = _windows_by_service(shell)
    if by_service is None:
        raise PdvError("no tmux session yet.", 1)

    wanted: list[str] = []
    for name in names:
        if name not in wanted:
            wanted.append(name)
        for dep in DEPENDENTS.get(name, ()):
            if dep not in wanted:
                wanted.append(dep)

    to_kill = [n for n in wanted if n in by_service]
    if not to_kill:
        return []

    windows = tmux.list_windows(shell) or []
    kill_names = {SERVICE_TO_WINDOW[n] for n in to_kill}
    remaining = [w for w in windows if w.name not in kill_names]
    if not remaining:
        # Killing the last window would end the session; keep a shell.
        tmux.new_window(shell, "shell")

    stopped = []
    for name in to_kill:
        window = SERVICE_TO_WINDOW[name]
        if tmux.kill_window(shell, window):
            stopped.append(name)
        else:
            raise PdvError(f"could not stop {name} (tmux window {window!r})")
    return stopped


# Where the frontend watch runs while `pdv serve --watcher` has moved it to another
# checkout: that checkout's container path. No file: the workspace's own checkout.
WATCH_RECORD = f"{devenv_dir.CONTAINER_PENPOT}/.devenv/run/frontend.checkout"
# What runs on the frontend's shadow-cljs server, and so cannot start while it watches elsewhere.
ON_FRONTEND_SERVER = ("storybook", "frontend-tests")


def recorded_watch(shell: Shell) -> str | None:
    """The checkout the frontend watch was moved to, while it is still there; None for the workspace's own."""
    r = shell.exec("cat", WATCH_RECORD, capture=True)
    path = r.stdout.strip() if r.ok else ""
    if not path or path == devenv_dir.CONTAINER_PENPOT:
        return None
    return path if shell.exec("test", "-e", f"{path}/.git", capture=True).ok else None


def record_watch(shell: Shell, checkout: str | None) -> None:
    """Record where the frontend watch runs; None: the workspace's own checkout."""
    if checkout is None or checkout == devenv_dir.CONTAINER_PENPOT:
        shell.exec("rm", "-f", WATCH_RECORD, capture=True)
    else:
        shell.exec("sudo", "-EH", "-u", "penpot", "bash", "-c",
                   f'mkdir -p "$(dirname {WATCH_RECORD})" && printf "%s\\n" "$1" > {WATCH_RECORD}',
                   "pdv", checkout, capture=True)


def start(shell: Shell, names: list[str],
          environ: dict[str, str] | None = None,
          source: Path | None = None,
          locked: bool = False,
          first_in_shell: bool = False,
          frontend_checkout: str | None = None,
          once: list[tuple[str, str]] = ()) -> list[str]:
    """Open tmux windows for stopped services and send their start lines. Returns started names.

    Needs are started first (storybook → frontend). Exporter pipes both panes
    into the same log; the service is failed when either pane goes idle.
    With `first_in_shell`, the first service renames the new session's `shell`
    window instead of opening one. `frontend_checkout` makes the frontend window
    watch another checkout, by its container path.
    """
    names = with_needs(names)
    # The session's own settings, as its start resolved them, win over the caller's:
    # Serena's context, and the environment of a session that must be created again.
    # `frontend.mode=watch` from the caller still wins: ensure uses it to bring the
    # watcher back after a static build.
    saved = config_env.session_settings(shell)
    force_watch = (environ or {}).get(MODE_VARIABLE) == "watch"
    environ = {**(environ or {}), **dict(saved)}
    if force_watch:
        environ = {**environ, MODE_VARIABLE: "watch"}
    if source is not None:
        devenv_dir.ensure_layout(source)
        recipes.install(source)
    tmux.ensure_session(shell, saved)
    by_service = _windows_by_service(shell) or {}
    # A frontend started while `pdv serve --watcher` has the watch elsewhere starts there,
    # so svc start, ensure and restart keep it where nginx serves from.
    if frontend_checkout is None and "frontend" in names and "frontend" not in by_service:
        frontend_checkout = recorded_watch(shell)
    away = frontend_checkout or (recorded_watch(shell) if "frontend" in by_service else None)
    blocked = [n for n in names if n in ON_FRONTEND_SERVER and n not in by_service]
    if away and blocked:
        raise PdvError(f"{', '.join(blocked)} runs on the frontend's shadow-cljs server, which watches "
                       f"{away}; `pdv serve penpot` brings the watch back, and storybook with it")

    started = []
    for name in names:
        if name in by_service:
            continue
        hold = nullcontext() if locked or source is None else locks.service_lock(source, name)
        with hold:
            window = SERVICE_TO_WINDOW[name]
            if first_in_shell and not started:
                opened = tmux.rename_window(shell, tmux.FIRST_WINDOW, window)
            else:
                opened = tmux.new_window(shell, window)
            if not opened:
                raise PdvError(f"could not create the tmux window for {name}")
            logs.rotate_and_pipe(shell, name, window, pane=0)
            exports = [f"export {k}={shlex.quote(v)}" for k, v in once]
            for line in exports + start_lines(name, environ, source, frontend_checkout):
                if not tmux.send_line(shell, window, line):
                    raise PdvError(f"could not send start commands to {name}")
            if name == "exporter":
                if not tmux.split_window(shell, window):
                    raise PdvError("could not split the exporter window")
                for line in EXPORTER_SECOND_PANE:
                    if not tmux.send_line(shell, window, line):
                        raise PdvError("could not start the exporter's second pane")
                # Second pane is new; pipe it into the same log as the first.
                if not tmux.pipe_pane(shell, window,
                                      devenv_dir.container_log(name), pane=1):
                    raise PdvError("could not attach pipe-pane for the exporter's second pane")
            # Avoid a false "failed" (idle shell) while bashrc settles and the
            # command has not forked yet; ensure's wait loop classifies next.
            # static's frontend-build finishes on its own; status treats idle+ok as ready.
            tmux.wait_pane_busy(shell, window, timeout=30)
            started.append(name)
            by_service[name] = tmux.Window(0, window, 2 if name == "exporter" else 1)
    return started


def watched_checkout(shell: Shell) -> str | None:
    """The checkout the frontend window runs in, by its container path; None without the window."""
    r = shell.exec("sudo", "-EH", "-u", "penpot", "tmux", "display-message", "-p",
                   "-t", tmux.target(SERVICE_TO_WINDOW["frontend"]), "#{pane_current_path}", capture=True)
    path = r.stdout.strip() if r.ok else ""
    if not path:
        return None
    return path[:-len("/frontend")] if path.endswith("/frontend") else path


def _service_row(shell: Shell, name: str,
                 source: Path | None = None,
                 environ: Mapping[str, str] | None = None) -> StatusRow:
    by_service = _windows_by_service(shell) or {}
    return _classify(shell, name, by_service.get(name), source, environ)


def _log_tail(source: Path | None, name: str) -> str | None:
    if source is None:
        return None
    path = devenv_dir.log_file(source, name)
    text = logs.read_plain(path, tail=LOG_TAIL_LINES).strip()
    return text or None


def _ensure_exit_for_ready(row: StatusRow, url: str | None) -> EnsureResult:
    build = row.build
    if build and build.get("status") == "failed":
        return EnsureResult(row.name, "ready", 3, url=url, build=build)
    return EnsureResult(row.name, "ready", 0, url=url, build=build or {"status": "ok"})


def _ensure_failed(name: str, source: Path | None) -> EnsureResult:
    return EnsureResult(name, "failed", 4, log_tail=_log_tail(source, name))


def _wait_ready(shell: Shell, name: str, environ: Mapping[str, str],
                timeout: float, url: str | None, source: Path | None) -> EnsureResult:
    deadline = time.monotonic() + timeout
    try:
        while True:
            row = _service_row(shell, name, source, environ)
            if row.state == "ready":
                return _ensure_exit_for_ready(row, url)
            if row.state in ("failed", "stopped"):
                return _ensure_failed(name, source)
            if time.monotonic() >= deadline:
                return EnsureResult(
                    name, "starting", 5,
                    waiting_for=row.waiting_for or "readiness",
                    log_tail=_log_tail(source, name),
                )
            time.sleep(ENSURE_POLL)
    except KeyboardInterrupt:
        try:
            stop(shell, [name])
        except PdvError:
            pass
        raise


def _ensure_one(shell: Shell, name: str,
                environ: dict[str, str] | None, timeout: float,
                url: str | None, source: Path | None) -> EnsureResult:
    hold = locks.service_lock(source, name) if source is not None else nullcontext()
    with hold:
        saved = dict(config_env.session_settings(shell))
        environ = {**saved, **(environ or {})}
        # ensure frontend always brings the watcher, even after a static build.
        if name == "frontend" and environ.get(MODE_VARIABLE) == "static":
            watch_env = {**environ, MODE_VARIABLE: "watch"}
            by_service = _windows_by_service(shell) or {}
            if name in by_service:
                stop(shell, [name])
            start(shell, [name], watch_env, source=source, locked=True)
            return _wait_ready(shell, name, watch_env, timeout, url, source)

        row = _service_row(shell, name, source, environ)
        if row.state == "ready":
            return _ensure_exit_for_ready(row, url)
        if row.state == "failed":
            stop(shell, [name])
            start(shell, [name], environ, source=source, locked=True)
        elif row.state == "stopped":
            start(shell, [name], environ, source=source, locked=True)

        return _wait_ready(shell, name, environ, timeout, url, source)


def ensure(shell: Shell, names: list[str],
           environ: dict[str, str] | None = None,
           timeout: float = DEFAULT_ENSURE_TIMEOUT,
           urls: dict[str, str] | None = None,
           source: Path | None = None) -> list[EnsureResult]:
    """Start each service if needed and wait until ready (needs first)."""
    names = with_needs(names)
    if source is not None:
        devenv_dir.ensure_layout(source)
    urls = urls or {}
    results = []
    for name in names:
        url = urls.get(name)
        results.append(_ensure_one(shell, name, environ, timeout, url, source))
    return results
