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


def pairs_from_session(session: Sequence[tuple[str, str]]) -> list[tuple[str, str]]:
    """PENPOT_FLAGS and PENPOT_DEVENV_* from the start session environment."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for key, value in session:
        if key != "PENPOT_FLAGS" and not key.startswith("PENPOT_DEVENV_"):
            continue
        if key in seen:
            continue
        seen.add(key)
        out.append((key, value))
    return out
