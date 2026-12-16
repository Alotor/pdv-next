"""Service names for `--services`, and `pdv svc` start / stop / status / ensure.

A selection runs the branch's start-workspace.sh through the image's stub
when both support the same start version and the branch script knows every
selected service; otherwise it runs pdv's own start script inside the
container. A plain start uses the image's `/home/start-tmux.sh`.

Status: a missing window is `stopped`. A live window is `starting` /
`ready` / `failed` (pane dead or idle shell) via readiness probes.
Ensure waits on readiness for every known service.
"""

import re
import time
from collections.abc import Mapping
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path

from . import devenv_dir, locks, logs, readiness, tmux
from .command import PdvError
from .docker import Docker
from .instance import Ports

# Names `--services` accepts. Modes (`frontend:static`) come later in phase 3.
KNOWN = (
    "frontend", "storybook", "exporter", "backend", "mcp", "serena",
    "media-processor", "wasm", "plugins", "frontend-tests",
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

# tmux window name → service (as start-tmux.sh / start-workspace.sh name them).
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
# starts in /, while start-workspace.sh has already cd'd to ~.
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
EXPORTER_SECOND_PANE = ("cd ~/penpot/exporter", "./scripts/wait-and-start.sh")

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

# The branch's start script, its version line, and the image label that names the version it runs.
BRANCH_START = "docker/devenv/files/start-workspace.sh"
VERSION_LABEL = "penpot.devenv.start-version"
VERSION_LINE = re.compile(r"^# devenv-start-version: (\d+)$", re.M)
# The start versions whose variables this pdv sets.
SUPPORTED = {1}
# The services the branch's start script (version 1) can open.
BRANCH_KNOWN = frozenset(("frontend", "storybook", "exporter", "backend", "mcp", "serena"))

IMAGE_START = "/home/start-tmux.sh"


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


def parse(raw: str) -> tuple[list[str], bool]:
    """The window names in LIST, and whether `backend:remote` was asked for.

    `backend:remote` does not open a backend window; `--backend-uri` supplies
    the address. Other `name:mode` forms are refused until phase 3 modes land.
    """
    remote_backend = False
    names: list[str] = []
    seen: set[str] = set()
    unknown: set[str] = set()
    for part in (p.strip() for p in raw.split(",") if p.strip()):
        name, sep, mode = part.partition(":")
        name = ALIASES.get(name, name)
        if sep:
            if name == "backend" and mode == "remote":
                remote_backend = True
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
        known = ", ".join(KNOWN) + ", backend:remote"
        bad = ", ".join(sorted(unknown))
        raise PdvError(f"unknown service{'s' if len(unknown) > 1 else ''}: {bad} "
                       f"(known: {known})", 2)
    return names, remote_backend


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


def branch_version(tree: Path) -> int | None:
    """The start version the branch's start-workspace.sh declares, or None."""
    try:
        match = VERSION_LINE.search((tree / BRANCH_START).read_text())
    except OSError:
        return None
    return int(match.group(1)) if match else None


def image_version(docker: Docker, image: str) -> int | None:
    label = docker.image_label(image, VERSION_LABEL)
    return int(label) if label and label.isdigit() else None


def branch_start(docker: Docker, image: str, tree: Path, selected: list[str]) -> bool:
    """Whether the image's stub can run the branch's start script for this selection.

    True when the image and the branch declare the same supported start version and
    the branch script knows every selected service.
    """
    if not set(selected) <= BRANCH_KNOWN:
        return False
    version = branch_version(tree)
    return version in SUPPORTED and image_version(docker, image) == version


def start_session(docker: Docker, container: str, env: list[tuple[str, str]],
                  selected: list[str] | None, use_branch: bool = False,
                  source: Path | None = None) -> None:
    """Run the image's start, or open the selected services' windows as `pdv svc start` does.

    The image's start runs the branch's start script when the branch has one.
    """
    if selected is None or use_branch:
        docker.exec(container, "sudo", "-EH", "-u", "penpot", IMAGE_START, env=env, detach=True)
        return
    tmux.ensure_session(docker, container, env)
    started = start(docker, container, selected, dict(env), source=source)
    if started:
        tmux.select_window(docker, container, SERVICE_TO_WINDOW[started[0]])


def start_lines(name: str, environ: Mapping[str, str]) -> list[str]:
    """The shell lines that start a service in its window, its setup first."""
    if name == "serena":
        context = environ.get("SERENA_CONTEXT", "desktop-app")
        lines = [f"serena start-mcp-server --transport streamable-http --port 14281 "
                 f"--project penpot --context {context} --host 0.0.0.0"]
    else:
        lines = list(START_LINES[name])
    if name in SETUP:
        lines[-1] = f"{SETUP[name]} && {lines[-1]}"
    return lines


def _classify(docker: Docker, container: str, name: str, window: tmux.Window | None,
              source: Path | None = None, ports: Ports | None = None) -> StatusRow:
    if window is None:
        return StatusRow(name, "stopped")
    if tmux.pane_dead(docker, container, window.name) is True:
        return StatusRow(name, "failed", window.name, window.panes)
    # Typed start leaves a shell in the window; Ctrl-C / crash leaves it idle.
    if tmux.pane_busy(docker, container, window.name) is False:
        return StatusRow(name, "failed", window.name, window.panes)
    probe = readiness.probe(name, docker, container, window.name, source=source, ports=ports)
    return StatusRow(name, probe.state, window.name, window.panes,
                     build=probe.build, waiting_for=probe.waiting_for)


def status_rows(docker: Docker, container: str,
                source: Path | None = None,
                ports: Ports | None = None) -> list[StatusRow] | None:
    """One row per known service from the tmux session, or None if there is none."""
    windows = tmux.list_windows(docker, container)
    if windows is None:
        return None
    by_service: dict[str, tmux.Window] = {}
    for window in windows:
        name = WINDOW_TO_SERVICE.get(window.name)
        if name and name not in by_service:
            by_service[name] = window
    return [_classify(docker, container, name, by_service.get(name), source, ports)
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


def _windows_by_service(docker: Docker, container: str) -> dict[str, tmux.Window] | None:
    windows = tmux.list_windows(docker, container)
    if windows is None:
        return None
    by_service = {}
    for window in windows:
        name = WINDOW_TO_SERVICE.get(window.name)
        if name and name not in by_service:
            by_service[name] = window
    return by_service


def stop(docker: Docker, container: str, names: list[str]) -> list[str]:
    """Kill the tmux windows for `names` (and dependents). Returns what was stopped."""
    names = require_known(names)
    by_service = _windows_by_service(docker, container)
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

    windows = tmux.list_windows(docker, container) or []
    kill_names = {SERVICE_TO_WINDOW[n] for n in to_kill}
    remaining = [w for w in windows if w.name not in kill_names]
    if not remaining:
        # Killing the last window would end the session; keep a shell.
        tmux.new_window(docker, container, "shell")

    stopped = []
    for name in to_kill:
        window = SERVICE_TO_WINDOW[name]
        if tmux.kill_window(docker, container, window):
            stopped.append(name)
        else:
            raise PdvError(f"could not stop {name} (tmux window {window!r})")
    return stopped


def start(docker: Docker, container: str, names: list[str],
          environ: dict[str, str] | None = None,
          source: Path | None = None,
          locked: bool = False) -> list[str]:
    """Open tmux windows for stopped services and send their start lines. Returns started names.

    Needs are started first (storybook → frontend). Exporter pipes both panes
    into the same log; the service is failed when either pane goes idle.
    """
    names = with_needs(names)
    environ = environ or {}
    if source is not None:
        devenv_dir.ensure_layout(source)
    tmux.ensure_session(docker, container)
    by_service = _windows_by_service(docker, container) or {}

    started = []
    for name in names:
        if name in by_service:
            continue
        hold = nullcontext() if locked or source is None else locks.service_lock(source, name)
        with hold:
            window = SERVICE_TO_WINDOW[name]
            if not tmux.new_window(docker, container, window):
                raise PdvError(f"could not create the tmux window for {name}")
            logs.rotate_and_pipe(docker, container, name, window, pane=0)
            for line in start_lines(name, environ):
                if not tmux.send_line(docker, container, window, line):
                    raise PdvError(f"could not send start commands to {name}")
            if name == "exporter":
                if not tmux.split_window(docker, container, window):
                    raise PdvError("could not split the exporter window")
                for line in EXPORTER_SECOND_PANE:
                    if not tmux.send_line(docker, container, window, line):
                        raise PdvError("could not start the exporter's second pane")
                # Second pane is new; pipe it into the same log as the first.
                if not tmux.pipe_pane(docker, container, window,
                                      devenv_dir.container_log(name), pane=1):
                    raise PdvError("could not attach pipe-pane for the exporter's second pane")
            # Avoid a false "failed" (idle shell) while bashrc settles and the
            # command has not forked yet; ensure's wait loop classifies next.
            tmux.wait_pane_busy(docker, container, window, timeout=30)
            started.append(name)
            by_service[name] = tmux.Window(0, window, 2 if name == "exporter" else 1)
    return started


def _service_row(docker: Docker, container: str, name: str,
                 source: Path | None = None,
                 ports: Ports | None = None) -> StatusRow:
    by_service = _windows_by_service(docker, container) or {}
    return _classify(docker, container, name, by_service.get(name), source, ports)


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


def _ensure_one(docker: Docker, container: str, name: str,
                environ: dict[str, str] | None, timeout: float,
                url: str | None, source: Path | None,
                ports: Ports | None) -> EnsureResult:
    hold = locks.service_lock(source, name) if source is not None else nullcontext()
    with hold:
        row = _service_row(docker, container, name, source, ports)
        if row.state == "ready":
            return _ensure_exit_for_ready(row, url)
        if row.state == "failed":
            stop(docker, container, [name])
            start(docker, container, [name], environ, source=source, locked=True)
        elif row.state == "stopped":
            start(docker, container, [name], environ, source=source, locked=True)

        deadline = time.monotonic() + timeout
        try:
            while True:
                row = _service_row(docker, container, name, source, ports)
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
                stop(docker, container, [name])
            except PdvError:
                pass
            raise


def ensure(docker: Docker, container: str, names: list[str],
           environ: dict[str, str] | None = None,
           timeout: float = DEFAULT_ENSURE_TIMEOUT,
           urls: dict[str, str] | None = None,
           source: Path | None = None,
           ports: Ports | None = None) -> list[EnsureResult]:
    """Start each service if needed and wait until ready (needs first)."""
    names = with_needs(names)
    if source is not None:
        devenv_dir.ensure_layout(source)
    urls = urls or {}
    results = []
    for name in names:
        url = urls.get(name)
        results.append(_ensure_one(docker, container, name, environ, timeout, url, source, ports))
    return results
