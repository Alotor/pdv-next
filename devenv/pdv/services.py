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
from dataclasses import dataclass, replace
from pathlib import Path

from . import config_env, devenv_dir, locks, logs, memory, readiness, recipes, stamps, tmux
from .command import PdvError
from .docker import Docker
from .shell import DockerShell, Shell

# Names `--services` accepts; a service with modes takes one after a colon (`frontend:static`).
KNOWN = (
    "frontend", "storybook", "exporter", "backend", "mcp", "serena",
    "media-processor", "wasm", "plugins", "frontend-tests", "testjvm", "browser",
)

# Short names accepted wherever a service is named.
ALIASES = {"front": "frontend", "back": "backend"}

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
    # pdv's headless Chrome (item 4E.2): agents and chrome://inspect, off by default.
    "browser": "browser",
    # The frontend in static mode: one build of the workspace's checkout, which nginx serves.
    "frontend static": "frontend",
    # The exporter in run mode: compiled once, then node alone, with no shadow-cljs JVM.
    "exporter run": "exporter",
}
STATIC_WINDOW = "frontend static"
RUN_WINDOW = "exporter run"
# The window of a service in a mode other than its default.
MODE_WINDOWS = {("frontend", "static"): STATIC_WINDOW, ("exporter", "run"): RUN_WINDOW}
SERVICE_TO_WINDOW = {service: window for window, service in WINDOW_TO_SERVICE.items()
                     if window not in MODE_WINDOWS.values()}

# How a service may run, the default first (section 5.3). `backend:remote` is handled apart.
MODES = {"frontend": ("watch", "static"), "exporter": ("watch", "run")}


def window_for(name: str, mode: str | None = None) -> str:
    """The tmux window of a service in a mode."""
    return MODE_WINDOWS.get((name, mode), SERVICE_TO_WINDOW[name])


def mode_of(window: tmux.Window | None) -> str | None:
    """The mode a service's window runs in; None for one with a single mode."""
    if window is None:
        return None
    for (name, mode), mode_window in MODE_WINDOWS.items():
        if window.name == mode_window:
            return mode
    for name, modes in MODES.items():
        if window.name == SERVICE_TO_WINDOW[name]:
            return modes[0]
    return None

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
# The headless Chrome of pdv's script (D74, D75): Chrome on 127.0.0.1:9222, its forwarder on
# the published PDV_BROWSER_PORT, which the container's environment carries.
START_LINES["browser"] = ("cd ~", f"{recipes.CONTAINER_BIN}/browser-start")
# The frontend in static mode: pdv's one-off build of the workspace's checkout
# (renderer, assets, `compile main worker`, libraries); the window ends with it.
STATIC_FRONTEND = ("cd ~/penpot/frontend",
                   f"{recipes.CONTAINER_BIN}/frontend-build {devenv_dir.CONTAINER_PENPOT}")
STATIC_BUILT = "[frontend-build] built"
STATIC_LOG_WAIT = 5  # seconds an idle static window's log gets to show the build's last line
EXPORTER_SECOND_PANE = ("cd ~/penpot/exporter", "./scripts/wait-and-start.sh")
# The exporter in run mode: pdv's script compiles it once, then runs node alone.
EXPORTER_RUN = ("cd ~/penpot/exporter", f"{recipes.CONTAINER_BIN}/exporter-run")

# The lines that replace START_LINES' when pdv's scripts are installed (recipes).
PDV_LINES = {
    "frontend": ("cd ~/penpot/frontend", f"{recipes.CONTAINER_BIN}/frontend-watch app"),
    "storybook": ("cd ~/penpot/frontend", f"{recipes.CONTAINER_BIN}/frontend-watch storybook"),
    "exporter": ("cd ~/penpot/exporter", "rm -f target/app.js*", f"{recipes.CONTAINER_BIN}/exporter-watch"),
    "backend": ("cd ~/penpot/backend", f"{recipes.CONTAINER_BIN}/backend-start"),
    "frontend-tests": ("cd ~/penpot/frontend", f"{recipes.CONTAINER_BIN}/frontend-watch tests"),
}
# The shadow-cljs build each of these adds to the frontend's running server (section 5.4).
SERVER_BUILDS = {"storybook": "storybook", "frontend-tests": "test"}
SHADOW_NREPL_PORT = 3447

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
    mode: str | None = None  # watch | static | run | remote, for a service with modes
    rss_mb: int | None = None  # the memory of the window's processes
    stale: list[str] | None = None  # dependency files changed since the start (section 5.6)
    uri: str | None = None  # the deployed backend's address, for backend:remote

    def as_dict(self) -> dict:
        row = {"name": self.name, "state": self.state}
        for key in ("mode", "uri", "window", "panes", "build", "waiting_for", "rss_mb", "stale"):
            value = getattr(self, key)
            if value is not None:
                row[key] = value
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


def parse(raw: str) -> tuple[list[str], bool]:
    """The service names in LIST, and whether `backend:remote` was asked for.

    `backend:remote` does not open a backend window; `--backend-uri` supplies
    the address. A service's other modes (`frontend:static`) are read by `modes()`.
    """
    names, remote_backend, _ = _parse(raw)
    return names, remote_backend


def modes(raw: str) -> dict[str, str]:
    """The modes LIST gives its services, `frontend:static`; the default ones left out."""
    return _parse(raw)[2]


def split(words: list[str]) -> tuple[list[str], dict[str, str]]:
    """`pdv svc` names, some as `name:mode`: the names, and the modes asked for."""
    names, remote, given = _parse(",".join(words), keep_default=True)
    if remote:
        raise PdvError("backend:remote is chosen at `pdv ws start`, with --backend-uri", 2)
    return names, given


def _parse(raw: str, keep_default: bool = False) -> tuple[list[str], bool, dict[str, str]]:
    remote_backend = False
    names: list[str] = []
    given: dict[str, str] = {}
    seen: set[str] = set()
    unknown: set[str] = set()
    for part in (p.strip() for p in raw.split(",") if p.strip()):
        name, sep, mode = part.partition(":")
        name = ALIASES.get(name, name)
        if sep:
            if name == "backend" and mode == "remote":
                remote_backend = True
                continue
            if mode not in MODES.get(name, ()):
                unknown.add(part)
                continue
            if keep_default or mode != MODES[name][0]:
                given[name] = mode
        if name not in KNOWN:
            unknown.add(name)
            continue
        if name not in seen:
            seen.add(name)
            names.append(name)
    if unknown:
        known = ", ".join(KNOWN) + ", frontend:static, exporter:run, backend:remote"
        bad = ", ".join(sorted(unknown))
        raise PdvError(f"unknown service{'s' if len(unknown) > 1 else ''}: {bad} "
                       f"(known: {known})", 2)
    return names, remote_backend, given


def with_agentic(names: list[str], agentic: bool) -> list[str]:
    """`--agentic` adds mcp and serena when a list was given."""
    if not agentic:
        return names
    out = list(names)
    for extra in ("mcp", "serena"):
        if extra not in out:
            out.append(extra)
    return out


def tokens(names: list[str], given: Mapping[str, str] | None = None) -> list[str]:
    """The list's words, a service's mode with it: ["frontend:static", "backend"]."""
    given = given or {}
    return [f"{n}:{given[n]}" if n in given else n for n in names]


def from_tokens(words) -> tuple[list[str], dict[str, str]]:
    """A profile's or config.toml's list, `frontend:static` allowed: the names and their modes."""
    names, given, remote = start_tokens(words)
    if remote:
        raise PdvError("backend:remote is chosen at `pdv ws start`, with --backend-uri", 2)
    return names, given


def start_tokens(words) -> tuple[list[str], dict[str, str], bool]:
    """A start's list from a profile or config.toml: the names, their modes, and `backend:remote`."""
    names, remote, given = _parse(",".join(words))
    return names, given, remote


def encode(names: list[str], given: Mapping[str, str] | None = None) -> str:
    """The list as `--services` takes it, a service's mode with it: `frontend:static,backend`."""
    given = given or {}
    return ",".join(f"{n}:{given[n]}" if n in given else n for n in names)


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
                  first_in_shell: bool = False, once: list[tuple[str, str]] = (),
                  given: Mapping[str, str] | None = None, status_window: bool = False) -> None:
    """Open the services' windows in a new session, as `pdv svc start` does.

    With `first_in_shell`, the first service takes the session's first window,
    as in the image's start, instead of a window after a `shell` one. `once` are
    variables for these windows only, not the session: a later start does not see them.
    `status_window` adds the status window after the services' (section 5.5).
    """
    shell = DockerShell(docker, container)
    created = tmux.ensure_session(shell, env)
    started = start(shell, names, dict(env), source=source, first_in_shell=first_in_shell and created,
                    once=once, given=given)
    if status_window:
        tmux.open_status_window(shell)
    if started:
        tmux.select_window(shell, window_for(started[0], (given or {}).get(started[0])))


# A watcher for another checkout, which `pdv serve --watcher` has prepared:
# installed, with its renderer output, so the watch does neither.
OTHER_FRONTEND = ("PENPOT_DEVENV_WATCH_INSTALL=false PENPOT_DEVENV_WASM_BUILD=false "
                  f"{recipes.CONTAINER_BIN}/frontend-watch app")


def refuse_run_mode(tree: Path | None) -> None:
    """Refuse exporter:run on a branch whose exporter start differs from the one it copies."""
    found = recipes.run_differences(tree) if tree is not None else []
    if found:
        raise PdvError(f"exporter:run copies develop's exporter start, and this branch's differs "
                       f"({', '.join(found)}); the plain exporter runs its own")


def start_lines(name: str, environ: Mapping[str, str], tree: Path | None = None,
                checkout: str | None = None, mode: str | None = None) -> list[str]:
    """The shell lines that start a service in its window, its setup first.

    With the checkout's `tree`, where pdv's scripts are installed, a service they
    cover runs them while the branch's recipe is the one they copy. A frontend
    `checkout` other than the workspace's, by its container path, runs pdv's
    watch there (`pdv serve --watcher`).
    """
    if name == "frontend" and mode == "static":
        return list(STATIC_FRONTEND)
    if name == "exporter" and mode == "run":
        refuse_run_mode(tree)
        lines = list(EXPORTER_RUN)
        lines[-1] = f"{SETUP['exporter']} && {lines[-1]}"
        return lines
    if name == "frontend" and checkout is not None:
        return [f"cd {checkout}/frontend", OTHER_FRONTEND]
    if name == "serena":
        context = environ.get("SERENA_CONTEXT", "desktop-app")
        lines = [f"serena start-mcp-server --transport streamable-http --port 14281 "
                 f"--project penpot --context {context} --host 0.0.0.0"]
    elif tree is not None and name in PDV_LINES and (
            name not in recipes.MODULE or recipes.matches(tree, recipes.MODULE[name])):
        lines = list(PDV_LINES[name])
    else:
        lines = list(START_LINES[name])
    if name == "backend" and tree is not None and lines == list(PDV_LINES["backend"]) \
            and not recipes.backend_matches(tree):
        lines[-1] += " --branch"
    if name in SETUP:
        lines[-1] = f"{SETUP[name]} && {lines[-1]}"
    return lines


def _classify(shell: Shell, name: str, window: tmux.Window | None,
              source: Path | None = None) -> StatusRow:
    if window is None:
        return StatusRow(name, "stopped")
    if window.name == STATIC_WINDOW:
        return _classify_static(shell, window, source)
    if tmux.pane_dead(shell, window.name) is True:
        return StatusRow(name, "failed", window.name, window.panes)
    # Typed start leaves a shell in the window; Ctrl-C / crash leaves it idle.
    if tmux.pane_busy(shell, window.name) is False:
        return StatusRow(name, "failed", window.name, window.panes)
    probe = readiness.probe(name, shell, window.name, source=source)
    return StatusRow(name, probe.state, window.name, window.panes,
                     build=probe.build, waiting_for=probe.waiting_for)


def _classify_static(shell: Shell, window: tmux.Window, source: Path | None) -> StatusRow:
    """A static frontend is ready once its build has finished, though its window is idle then."""
    def built() -> bool:
        return STATIC_BUILT in readiness.service_text(shell, window.name, source, "frontend")

    ready = StatusRow("frontend", "ready", window.name, window.panes, build={"status": "ok", "mode": "static"})
    if built():
        return ready
    if tmux.pane_dead(shell, window.name) is not True and tmux.pane_busy(shell, window.name) is not False:
        return StatusRow("frontend", "starting", window.name, window.panes, waiting_for="the static build")
    # The pane goes idle as the build ends, a moment before tmux's pipe writes its last line.
    for _ in range(STATIC_LOG_WAIT):
        time.sleep(1)
        if built():
            return ready
    return StatusRow("frontend", "failed", window.name, window.panes,
                     build={"status": "failed", "mode": "static"})


def status_rows(shell: Shell,
                source: Path | None = None) -> list[StatusRow] | None:
    """One row per known service from the tmux session, or None if there is none.

    Each running service has its mode, its memory and its stale dependency
    files; a backend the workspace takes from a deployed one shows its address.
    """
    windows = tmux.list_windows(shell)
    if windows is None:
        return None
    by_service: dict[str, tmux.Window] = {}
    for window in windows:
        name = WINDOW_TO_SERVICE.get(window.name)
        if name and name not in by_service:
            by_service[name] = window
    rss = memory.by_window(shell)
    remote = remote_backend_uri(shell)
    rows = []
    for name in KNOWN:
        window = by_service.get(name)
        if name == "backend" and window is None and remote:
            rows.append(_remote_row(shell, remote))
            continue
        row = _classify(shell, name, window, source)
        if window is not None:
            row = replace(row, mode=mode_of(window), rss_mb=rss.get(window.name),
                          stale=(stamps.stale(source, name) or None) if source is not None else None)
        rows.append(row)
    return rows


def remote_backend_uri(shell: Shell) -> str | None:
    """The deployed backend the workspace's last start chose, from its config.env."""
    return dict(config_env.session_settings(shell)).get(config_env.BACKEND_URI_KEY) or None


def refuse_local_backend(shell: Shell, names, ws_name: str) -> None:
    """Refuse a local backend in a workspace whose start chose a deployed one.

    That start pointed the container's nginx at the deployed backend, and only a
    new container points it back: a local backend started beside it would get
    the infra and a window, while the browser kept talking to the deployed one.
    """
    if "backend" not in names or "backend" in (_windows_by_service(shell) or {}):
        return
    uri = remote_backend_uri(shell)
    if uri:
        raise PdvError(f"[{ws_name}] takes its backend from {uri} (backend:remote), and its nginx points there; "
                       f"a local backend needs a new container: `pdv ws start --ws {ws_name.removeprefix('ws')} "
                       f"--recreate` with backend in its services", 2)


def _remote_row(shell: Shell, uri: str) -> StatusRow:
    if readiness.http_up(shell, f"{uri}/readyz"):
        return StatusRow("backend", "ready", mode="remote", uri=uri)
    return StatusRow("backend", "failed", mode="remote", uri=uri, waiting_for=f"{uri}/readyz")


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
    kill_names = {by_service[n].name for n in to_kill}
    remaining = [w for w in windows if w.name not in kill_names]
    if not remaining:
        # Killing the last window would end the session; keep a shell.
        tmux.new_window(shell, "shell")

    stopped = []
    for name in to_kill:
        window = by_service[name].name
        if tmux.kill_window(shell, window):
            stopped.append(name)
        else:
            raise PdvError(f"could not stop {name} (tmux window {window!r})")
    # A build pdv's script added to the frontend's server goes with its service, while the
    # server keeps running; one the server had from its start (a plain start's :storybook,
    # or a branch's own watch's) stays.
    if "frontend" in stopped:
        shell.exec("sh", "-c", f"rm -f {SERVER_BUILD_MARK}*", capture=True)
    elif "frontend" in by_service:
        for name in stopped:
            if name in SERVER_BUILDS:
                stop_server_build(shell, SERVER_BUILDS[name])
    return stopped


# Left by pdv's frontend-watch when it adds a build to the server (scripts/frontend-watch).
SERVER_BUILD_MARK = f"{devenv_dir.CONTAINER_PENPOT}/.devenv/run/server-build-"


def stop_server_build(shell: Shell, build: str) -> bool:
    """Take a build pdv added out of the frontend's running shadow-cljs server.

    False when pdv did not add it, or the server would not let it go.
    """
    mark = f"{SERVER_BUILD_MARK}{build}"
    if not shell.exec("test", "-e", mark, capture=True).ok:
        return False
    shell.exec("rm", "-f", mark, capture=True)
    return shell.exec("sudo", "-EH", "-u", "penpot", f"{recipes.CONTAINER_BIN}/nrepl-eval",
                      str(SHADOW_NREPL_PORT), f"(shadow.cljs.devtools.api/stop-worker :{build})",
                      capture=True).ok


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
          once: list[tuple[str, str]] = (),
          given: Mapping[str, str] | None = None) -> list[str]:
    """Open tmux windows for stopped services and send their start lines. Returns started names.

    Needs are started first (storybook → frontend). Exporter pipes both panes
    into the same log; the service is failed when either pane goes idle.
    With `first_in_shell`, the first service renames the new session's `shell`
    window instead of opening one. `frontend_checkout` makes the frontend window
    watch another checkout, by its container path. `given` are the modes asked
    for (`{"frontend": "static"}`); a frontend running in another mode than the
    one asked for, the watch by default, is replaced.
    """
    names = with_needs(names)
    given = dict(given or {})
    if given.get("frontend") == "static":
        on_server = [n for n in names if n in ON_FRONTEND_SERVER]
        if on_server:
            raise PdvError(f"{', '.join(on_server)} runs on the frontend's watch; frontend:static has none")
    # Before anything stops or opens: a refused mode leaves the running service as it was.
    if given.get("exporter") == "run" and "exporter" in names:
        refuse_run_mode(source)
    # The session's own settings, as its start resolved them, before the caller's:
    # Serena's context, and the environment of a session that must be created again.
    saved = config_env.session_settings(shell)
    environ = {**(environ or {}), **dict(saved)}
    if source is not None:
        devenv_dir.ensure_layout(source)
        recipes.install(source)
    tmux.ensure_session(shell, saved)
    by_service = _windows_by_service(shell) or {}
    switch = [n for n in names if n in MODES and n in by_service
              and (mode_of(by_service[n]) or MODES[n][0]) != given.get(n, MODES[n][0])]
    if switch:
        # Another mode is asked for: what runs on the old one goes, then the service.
        stop(shell, switch)
        by_service = _windows_by_service(shell) or {}
    if given.get("frontend") == "static" and "frontend" not in by_service and recorded_watch(shell):
        raise PdvError(f"`pdv serve --watcher` has the frontend watch in {recorded_watch(shell)}; "
                       "`pdv serve penpot` brings it back before a static frontend")
    # A frontend started while `pdv serve --watcher` has the watch elsewhere starts there,
    # so svc start, ensure and restart keep it where nginx serves from.
    if frontend_checkout is None and "frontend" in names and "frontend" not in by_service \
            and given.get("frontend") != "static":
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
            window = window_for(name, given.get(name))
            if first_in_shell and not started:
                opened = tmux.rename_window(shell, tmux.FIRST_WINDOW, window)
            else:
                opened = tmux.new_window(shell, window)
            if not opened:
                raise PdvError(f"could not create the tmux window for {name}")
            logs.rotate_and_pipe(shell, name, window, pane=0)
            exports = [f"export {k}={shlex.quote(v)}" for k, v in once]
            for line in exports + start_lines(name, environ, source, frontend_checkout, given.get(name)):
                if not tmux.send_line(shell, window, line):
                    raise PdvError(f"could not send start commands to {name}")
            if name == "exporter" and given.get(name) != "run":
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
            tmux.wait_pane_busy(shell, window, timeout=30)
            if source is not None:
                stamps.record(source, name)
            started.append(name)
            by_service[name] = tmux.Window(0, window, 2 if window == SERVICE_TO_WINDOW["exporter"] else 1)
    return started


def watched_checkout(shell: Shell) -> str | None:
    """The checkout the frontend window runs in, by its container path; None without the window."""
    # tmux answers for the current pane when the target is missing, as inside the container.
    if "frontend" not in (_windows_by_service(shell) or {}) or \
            mode_of((_windows_by_service(shell) or {})["frontend"]) != "watch":
        return None
    r = shell.exec("sudo", "-EH", "-u", "penpot", "tmux", "display-message", "-p",
                   "-t", tmux.target(SERVICE_TO_WINDOW["frontend"]), "#{pane_current_path}", capture=True)
    path = r.stdout.strip() if r.ok else ""
    if not path:
        return None
    return path[:-len("/frontend")] if path.endswith("/frontend") else path


def _service_row(shell: Shell, name: str,
                 source: Path | None = None) -> StatusRow:
    by_service = _windows_by_service(shell) or {}
    window = by_service.get(name)
    return replace(_classify(shell, name, window, source), mode=mode_of(window))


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


def _ensure_one(shell: Shell, name: str,
                environ: dict[str, str] | None, timeout: float,
                url: str | None, source: Path | None,
                given: Mapping[str, str] | None = None) -> EnsureResult:
    hold = locks.service_lock(source, name) if source is not None else nullcontext()
    given = given or {}
    with hold:
        row = _service_row(shell, name, source)
        if name in MODES and row.state != "stopped" and \
                (row.mode or MODES[name][0]) != given.get(name, MODES[name][0]):
            # Running in another mode than the one asked for (the default when none is).
            start(shell, [name], environ, source=source, locked=True, given=given)
            row = _service_row(shell, name, source)
        if row.state == "ready":
            return _ensure_exit_for_ready(row, url)
        if row.state == "failed":
            stop(shell, [name])
            start(shell, [name], environ, source=source, locked=True, given=given)
        elif row.state == "stopped":
            start(shell, [name], environ, source=source, locked=True, given=given)

        deadline = time.monotonic() + timeout
        try:
            while True:
                row = _service_row(shell, name, source)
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
            # Ctrl-C on the host only killed the waiter before; the pane kept
            # starting. Stop the window so a later ensure starts clean.
            try:
                stop(shell, [name])
            except PdvError:
                pass
            raise


def ensure(shell: Shell, names: list[str],
           environ: dict[str, str] | None = None,
           timeout: float = DEFAULT_ENSURE_TIMEOUT,
           urls: dict[str, str] | None = None,
           source: Path | None = None,
           given: Mapping[str, str] | None = None) -> list[EnsureResult]:
    """Start each service if needed and wait until ready (needs first)."""
    names = with_needs(names)
    if source is not None:
        devenv_dir.ensure_layout(source)
    urls = urls or {}
    results = []
    for name in names:
        url = urls.get(name)
        results.append(_ensure_one(shell, name, environ, timeout, url, source, given))
    return results
