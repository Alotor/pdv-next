"""frontend/resources/public/js/config.js: the frontend's runtime flags."""

import os
import re
from dataclasses import dataclass
from pathlib import Path

PATH = "frontend/resources/public/js/config.js"
MANAGED_MARK = "pdv:managed"
_FLAGS_LINE = re.compile(
    r'^(?P<pre>\s*var\s+penpotFlags\s*=\s*")(?P<value>[^"]*)(?P<suf>"\s*;?)'
    r'(?P<comment>\s*//[^\n]*)?\s*$',
    re.M,
)


def flags(penpot_flags: str, agentic: bool) -> str:
    """The words to write: PENPOT_FLAGS, with enable-mcp added in agentic mode."""
    words = penpot_flags.split()
    if agentic and "enable-mcp" not in words:
        words.append("enable-mcp")
    return " ".join(words)


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _plain_line(value: str) -> str:
    return f'var penpotFlags = "{_escape(value)}";\n'


def _managed_line(value: str) -> str:
    return f'var penpotFlags = "{_escape(value)}"; // {MANAGED_MARK}\n'


def _is_managed(comment: str | None) -> bool:
    return bool(comment) and MANAGED_MARK in comment


@dataclass(frozen=True)
class ApplyResult:
    path: Path | None = None
    backed_up: bool = False
    dropped: tuple[str, ...] = ()


def ensure(workspace: Path, penpot_flags: str, agentic: bool) -> Path | None:
    """Writes config.js when it is missing; an existing file is left alone."""
    path = workspace / PATH
    if path.exists() or path.is_symlink():
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".config.js.{os.getpid()}.tmp")
    tmp.write_text(_plain_line(flags(penpot_flags, agentic)))
    tmp.replace(path)
    return path


def add_words(workspace: Path, words: list[str]) -> list[str]:
    """Add `words` to an existing config.js's flags line, keeping every word it has; returns those added.

    A hand-written file stays hand-written: nothing is taken over or backed up.
    """
    path = workspace / PATH
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    match = _FLAGS_LINE.search(text)
    if not match:
        return []
    have = match.group("value").split()
    added = [w for w in words if w not in have]
    if not added:
        return []
    value = _escape(" ".join(have + added))
    # Only the quoted value changes; what follows it, the line's end included, stays.
    tmp = path.with_name(f".config.js.{os.getpid()}.tmp")
    tmp.write_text(text[:match.start("value")] + value + text[match.end("value"):])
    tmp.replace(path)
    return added


def apply(workspace: Path, penpot_flags: str, *, configured: bool,
          agentic: bool = False) -> ApplyResult:
    """Apply resolved flags to config.js.

    With no configuration about flags, keeps the phase-2 behaviour: write
    only when missing. When configured, rewrites the penpotFlags line
    (managed marker); a hand-written line is backed up first.
    """
    value = flags(penpot_flags, agentic)
    path = workspace / PATH
    if not configured:
        written = ensure(workspace, penpot_flags, agentic)
        return ApplyResult(path=written)

    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() and not path.is_symlink():
        tmp = path.with_name(f".config.js.{os.getpid()}.tmp")
        tmp.write_text(_managed_line(value))
        tmp.replace(path)
        return ApplyResult(path=path)

    text = path.read_text(encoding="utf-8")
    match = _FLAGS_LINE.search(text)

    def replace_line(src: str) -> str:
        if _FLAGS_LINE.search(src):
            out = _FLAGS_LINE.sub(_managed_line(value).rstrip("\n"), src, count=1)
        else:
            out = _managed_line(value) + src
        return out if out.endswith("\n") else out + "\n"

    if match and _is_managed(match.group("comment")):
        tmp = path.with_name(f".config.js.{os.getpid()}.tmp")
        tmp.write_text(replace_line(text))
        tmp.replace(path)
        return ApplyResult(path=path)

    bak = path.with_name(path.name + ".bak")
    bak.write_text(text)
    old_words = match.group("value").split() if match else []
    dropped = tuple(w for w in old_words if w not in value.split())
    tmp = path.with_name(f".config.js.{os.getpid()}.tmp")
    tmp.write_text(replace_line(text))
    tmp.replace(path)
    return ApplyResult(path=path, backed_up=True, dropped=dropped)
