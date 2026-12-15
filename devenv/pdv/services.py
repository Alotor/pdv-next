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
