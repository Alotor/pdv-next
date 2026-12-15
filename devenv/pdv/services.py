"""The service list for `pdv ws start --services` (item 1.8).

Until the image stub and the branch's start-workspace.sh land in Penpot
(items 1.26a / A1), a selection runs pdv's own start script inside the
container. A plain start still calls the image's `/home/start-tmux.sh`.
"""

from pathlib import Path

from .command import PdvError
from .docker import Docker

# Names `--services` accepts in phase 2. Modes (`frontend:static`) come in phase 3.
KNOWN = ("frontend", "storybook", "exporter", "backend", "mcp", "serena")

# Copied into the container when `--services` is used.
BUNDLED_START = Path(__file__).resolve().parent / "files" / "start-workspace.sh"
CONTAINER_START = "/tmp/pdv-start-workspace.sh"
IMAGE_START = "/home/start-tmux.sh"


def parse(raw: str) -> list[str]:
    """The names in LIST, in order, without duplicates. Raises on an unknown name."""
    names = [part.strip() for part in raw.split(",") if part.strip()]
    unknown = sorted({n for n in names if n not in KNOWN})
    if unknown:
        known = ", ".join(KNOWN)
        bad = ", ".join(unknown)
        raise PdvError(f"unknown service{'s' if len(unknown) > 1 else ''}: {bad} "
                       f"(known: {known})", 2)
    seen: set[str] = set()
    out: list[str] = []
    for name in names:
        if name not in seen:
            seen.add(name)
            out.append(name)
    return out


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
