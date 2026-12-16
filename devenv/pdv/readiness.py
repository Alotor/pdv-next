"""Readiness probes for `pdv svc ensure` / `status`."""

import re
from dataclasses import dataclass
from pathlib import Path

from . import devenv_dir, logs, tmux
from .docker import Docker

# Inside the container (defaults.env / nginx / shadow-cljs.edn).
BACKEND_READYZ = "http://127.0.0.1:6060/readyz"
SHADOW_HTTP = "http://127.0.0.1:3448"
FRONTEND_BUILDS = ("main", "worker")

_BUILD_LINE = re.compile(r"^\[:(\w+)\] Build (completed|failure)\.(.*)$")


@dataclass(frozen=True)
class BuildInfo:
    status: str  # ok | failed
    error: str | None = None


def backend_ready(docker: Docker, container: str) -> bool:
    """True when the local backend answers /readyz with success."""
    return docker.exec(
        container,
        "curl", "--fail", "--silent", "--max-time", "2", "--output", "/dev/null",
        BACKEND_READYZ,
        capture=True,
    ).ok


def shadow_http_up(docker: Docker, container: str) -> bool:
    """True when the shadow-cljs HTTP server on 3448 accepts a connection."""
    return docker.exec(
        container,
        "curl", "--silent", "--max-time", "2", "--output", "/dev/null",
        SHADOW_HTTP,
        capture=True,
    ).ok


def last_shadow_builds(text: str) -> dict[str, BuildInfo]:
    """Last `Build completed` / `Build failure` per build name, from pane or log text."""
    lines = text.splitlines()
    out: dict[str, BuildInfo] = {}
    i = 0
    while i < len(lines):
        m = _BUILD_LINE.match(lines[i])
        if not m:
            i += 1
            continue
        name, kind, rest = m.group(1), m.group(2), m.group(3).strip()
        if kind == "completed":
            out[name] = BuildInfo("ok")
            i += 1
            continue
        parts = [rest] if rest else []
        i += 1
        while i < len(lines) and lines[i].strip() and not lines[i].startswith("[:"):
            parts.append(lines[i].strip())
            i += 1
            if len(parts) >= 5:
                break
        error = " ".join(p for p in parts if p) or None
        out[name] = BuildInfo("failed", error)
    return out


def frontend_builds(docker: Docker, container: str, window: str,
                    source: Path | None = None) -> dict[str, BuildInfo]:
    """Shadow build outcomes from the log file, or the pane as a fallback."""
    if source is not None:
        path = devenv_dir.log_file(source, "frontend")
        if path.is_file():
            text = logs.strip_ansi(path.read_text(encoding="utf-8", errors="replace"))
            builds = last_shadow_builds(text)
            if builds:
                return builds
    text = tmux.capture_pane(docker, container, window) or ""
    return last_shadow_builds(text)


def frontend_probe(docker: Docker, container: str, window: str,
                   source: Path | None = None
                   ) -> tuple[str, dict | None, str | None]:
    """Classify a live frontend window: starting | ready, plus build JSON and waiting_for."""
    if not shadow_http_up(docker, container):
        return "starting", None, SHADOW_HTTP
    builds = frontend_builds(docker, container, window, source=source)
    missing = [name for name in FRONTEND_BUILDS if name not in builds]
    if missing:
        return "starting", None, "shadow builds " + ", ".join(f":{n}" for n in missing)
    failed = [name for name in FRONTEND_BUILDS if builds[name].status == "failed"]
    if failed:
        first = builds[failed[0]]
        error = first.error or f":{failed[0]} build failed"
        return "ready", {"status": "failed", "error": error}, None
    return "ready", {"status": "ok"}, None
