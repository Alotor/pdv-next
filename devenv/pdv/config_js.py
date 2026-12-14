"""frontend/resources/public/js/config.js: the frontend's runtime flags."""

import os
from pathlib import Path

PATH = "frontend/resources/public/js/config.js"


def flags(penpot_flags: str, agentic: bool) -> str:
    """The words to write: PENPOT_FLAGS, with enable-mcp added in agentic mode."""
    words = penpot_flags.split()
    if agentic and "enable-mcp" not in words:
        words.append("enable-mcp")
    return " ".join(words)


def ensure(workspace: Path, penpot_flags: str, agentic: bool) -> Path | None:
    """Writes config.js when it is missing; returns its path if written. An existing file is left alone."""
    path = workspace / PATH
    if path.exists() or path.is_symlink():
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    value = flags(penpot_flags, agentic).replace("\\", "\\\\").replace('"', '\\"')
    tmp = path.with_name(f".config.js.{os.getpid()}.tmp")
    tmp.write_text(f'var penpotFlags = "{value}";\n')
    tmp.replace(path)
    return path
