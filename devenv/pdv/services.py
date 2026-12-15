"""Service names for `--services`, and a first cut of `pdv svc status`.

Until the image stub and the branch's start-workspace.sh land in Penpot
(items 1.26a / A1), a selection runs pdv's own start script inside the
container. A plain start still uses the image's `/home/start-tmux.sh`.

`status_rows` only looks at tmux windows: a present window is `running`,
an absent one is `stopped`. Readiness (ports, compiles) comes later.
"""

from dataclasses import dataclass
from pathlib import Path

from . import tmux
from .command import PdvError
from .docker import Docker

# Names `--services` accepts in phase 2. Modes (`frontend:static`) come in phase 3.
KNOWN = ("frontend", "storybook", "exporter", "backend", "mcp", "serena")

# tmux window name → service (as start-tmux.sh / start-workspace.sh name them).
WINDOW_TO_SERVICE = {
    "frontend watch": "frontend",
    "frontend storybook": "storybook",
    "exporter": "exporter",
    "backend": "backend",
    "mcp": "mcp",
    "serena": "serena",
}
SERVICE_TO_WINDOW = {service: window for window, service in WINDOW_TO_SERVICE.items()}

# Stopping a service also stops these (section 5.4).
DEPENDENTS = {
    "frontend": ("storybook",),
}

# Shell lines sent into a new window. Use ~/… : tmux new-window from docker exec
# starts in /, while start-workspace.sh has already cd'd to ~.
START_LINES = {
    "frontend": ("cd ~/penpot/frontend", "./scripts/watch app"),
    "storybook": ("cd ~/penpot/frontend", "./scripts/watch storybook"),
    "exporter": ("cd ~/penpot/exporter", "rm -f target/app.js*", "./scripts/watch"),
    "backend": ("cd ~/penpot/backend", "./scripts/start-dev"),
    "mcp": ("cd ~/penpot/mcp", "./scripts/start-mcp-devenv"),
    "serena": (),  # filled in start() with SERENA_CONTEXT
}
EXPORTER_SECOND_PANE = ("cd ~/penpot/exporter", "./scripts/wait-and-start.sh")

# Copied into the container when `--services` is used.
BUNDLED_START = Path(__file__).resolve().parent / "files" / "start-workspace.sh"
CONTAINER_START = "/tmp/pdv-start-workspace.sh"
IMAGE_START = "/home/start-tmux.sh"


@dataclass(frozen=True)
class StatusRow:
    name: str
    state: str  # running | stopped
    window: str | None = None
    panes: int | None = None

    def as_dict(self) -> dict:
        row = {"name": self.name, "state": self.state}
        if self.window is not None:
            row["window"] = self.window
        if self.panes is not None:
            row["panes"] = self.panes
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


def start_session(docker: Docker, container: str, env: list[tuple[str, str]],
                  selected: list[str] | None) -> None:
    """Run the image start, or pdv's selective script when a list was given."""
    if selected is None:
        docker.exec(container, "sudo", "-EH", "-u", "penpot", IMAGE_START, env=env, detach=True)
        return
    if not BUNDLED_START.is_file():
        raise PdvError(f"pdv's start script is missing at {BUNDLED_START}")
    if not docker.cp(BUNDLED_START, f"{container}:{CONTAINER_START}").ok:
        raise PdvError(f"could not copy the start script into {container}")
    docker.exec(container, "sudo", "-EH", "-u", "penpot", "bash", CONTAINER_START,
                env=env, detach=True)


def status_rows(docker: Docker, container: str) -> list[StatusRow] | None:
    """One row per known service from the tmux session, or None if there is none."""
    windows = tmux.list_windows(docker, container)
    if windows is None:
        return None
    by_service: dict[str, tmux.Window] = {}
    for window in windows:
        name = WINDOW_TO_SERVICE.get(window.name)
        if name and name not in by_service:
            by_service[name] = window
    rows = []
    for name in KNOWN:
        window = by_service.get(name)
        if window:
            rows.append(StatusRow(name, "running", window.name, window.panes))
        else:
            rows.append(StatusRow(name, "stopped"))
    return rows


def require_known(names: list[str]) -> list[str]:
    """Deduped known service names, or raise on an unknown one."""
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
          environ: dict[str, str] | None = None) -> list[str]:
    """Open tmux windows for stopped services and send their start lines. Returns started names."""
    names = require_known(names)
    environ = environ or {}
    tmux.ensure_session(docker, container)
    by_service = _windows_by_service(docker, container) or {}

    started = []
    for name in names:
        if name in by_service:
            continue
        window = SERVICE_TO_WINDOW[name]
        if not tmux.new_window(docker, container, window):
            raise PdvError(f"could not create the tmux window for {name}")
        lines = list(START_LINES[name])
        if name == "serena":
            ctx = environ.get("SERENA_CONTEXT", "desktop-app")
            lines = [
                f"serena start-mcp-server --transport streamable-http --port 14281 "
                f"--project penpot --context {ctx} --host 0.0.0.0",
            ]
        for line in lines:
            if not tmux.send_line(docker, container, window, line):
                raise PdvError(f"could not send start commands to {name}")
        if name == "exporter":
            if not tmux.split_window(docker, container, window):
                raise PdvError("could not split the exporter window")
            for line in EXPORTER_SECOND_PANE:
                if not tmux.send_line(docker, container, window, line):
                    raise PdvError("could not start the exporter's second pane")
        started.append(name)
    return started
