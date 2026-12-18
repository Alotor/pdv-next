"""Paths under `<workspace>/.devenv/` shared by host and container."""

from pathlib import Path

# Inside the container the checkout is always mounted here.
CONTAINER_PENPOT = "/home/penpot/penpot"
CONTAINER_LOG_DIR = f"{CONTAINER_PENPOT}/.devenv/logs"

# pdv's local state; the file ignores itself, so a checkout pdv starts shows no change.
_GITIGNORE = """\
.gitignore
bin/
pdv/
.pdv.new/
.pdv.old/
logs/
locks/
run/
config.env
screenshots/
"""


def root(source: Path) -> Path:
    return source / ".devenv"


def logs_dir(source: Path) -> Path:
    return root(source) / "logs"


def locks_dir(source: Path) -> Path:
    return root(source) / "locks"


def log_file(source: Path, name: str) -> Path:
    return logs_dir(source) / f"{name}.log"


def lock_file(source: Path, name: str) -> Path:
    return locks_dir(source) / f"svc-{name}.lock"


def container_log(name: str) -> str:
    return f"{CONTAINER_LOG_DIR}/{name}.log"


def ensure_ignore(source: Path) -> None:
    """The local gitignore of `.devenv/`, with the lines an older one lacks."""
    root(source).mkdir(parents=True, exist_ok=True)
    ignore = root(source) / ".gitignore"
    try:
        have = ignore.read_text()
    except OSError:
        ignore.write_text(_GITIGNORE)
        return
    missing = [line for line in _GITIGNORE.splitlines() if line not in have.splitlines()]
    if missing:
        ignore.write_text(have + ("" if have.endswith("\n") or not have else "\n") + "\n".join(missing) + "\n")


def ensure_layout(source: Path) -> None:
    """Create `.devenv/{logs,locks}` and the local gitignore.

    Penpot commits files of its own in `.devenv/` (its README, the MCP
    templates): pdv writes only the entries its gitignore names.
    """
    logs_dir(source).mkdir(parents=True, exist_ok=True)
    locks_dir(source).mkdir(parents=True, exist_ok=True)
    ensure_ignore(source)
