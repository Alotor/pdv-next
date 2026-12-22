"""`<workspace>/.devenv/config.env`: resolved settings for scripts in the container."""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

from . import devenv_dir

VERSION = 1
HEADER = f"# pdv-config-env-version: {VERSION}"
PATH_NAME = "config.env"


def path_for(source: Path) -> Path:
    return devenv_dir.root(source) / PATH_NAME


def write(source: Path, pairs: Sequence[tuple[str, str]]) -> Path:
    """Atomically write config.env (mode 0664). First line is the format version."""
    devenv_dir.ensure_layout(source)
    path = path_for(source)
    lines = [HEADER]
    for key, value in pairs:
        if "\n" in key or "\n" in value or "=" in key:
            raise ValueError(f"refusing to write unsafe config.env entry: {key!r}")
        lines.append(f"{key}={value}")
    text = "\n".join(lines) + "\n"
    tmp = path.with_name(f".config.env.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.chmod(tmp, 0o664)
    tmp.replace(path)
    return path


# Read back by every later service start: a session pdv must create again gets
# them, and Serena starts with the session's context, not the caller's.
KEPT = ("PENPOT_FLAGS", "SERENA_ENABLED", "SERENA_CONTEXT",
        # A database of the workspace's own (D78).
        "PENPOT_DATABASE_URI", "PENPOT_OBJECTS_STORAGE_S3_BUCKET", "PENPOT_DB_NAME")
CONTAINER_PATH = f"{devenv_dir.CONTAINER_PENPOT}/.devenv/{PATH_NAME}"
# The workspace the file belongs to, for pdv run inside its container.
WORKSPACE_KEY = "PDV_WORKSPACE"
# The deployed backend a start with backend:remote points nginx at; absent with a local backend.
BACKEND_URI_KEY = "PDV_BACKEND_URI"


def parse(text: str) -> list[tuple[str, str]]:
    """The KEY=VALUE lines of a config.env, comments left out."""
    pairs = []
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep and key and not key.startswith("#"):
            pairs.append((key, value))
    return pairs


def session_settings(shell) -> list[tuple[str, str]]:
    """The settings the workspace's last start resolved, from its config.env; pdv's defaults without one."""
    from . import settings

    r = shell.exec("cat", CONTAINER_PATH, capture=True)
    pairs = parse(r.stdout) if r.ok else []
    return pairs or settings.defaults({})


def pairs_from_session(session: Sequence[tuple[str, str]]) -> list[tuple[str, str]]:
    """PENPOT_FLAGS, Serena's settings and PENPOT_DEVENV_* from the start session environment."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for key, value in session:
        if key not in KEPT and not key.startswith("PENPOT_DEVENV_"):
            continue
        if key in seen:
            continue
        seen.add(key)
        out.append((key, value))
    return out
