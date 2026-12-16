"""Readiness probes for `pdv svc ensure` / `status`."""

import re
from dataclasses import dataclass
from pathlib import Path

from . import devenv_dir, logs, tmux
from .docker import Docker
from .instance import Ports

# Inside the container (defaults.env / nginx / shadow-cljs.edn / start scripts).
BACKEND_READYZ = "http://127.0.0.1:6060/readyz"
SHADOW_HTTP = "http://127.0.0.1:3448"
EXPORTER_HTTP = "http://127.0.0.1:6061"
MEDIA_PROCESSOR_HTTP = "http://127.0.0.1:6065"
SERENA_HTTP = "http://127.0.0.1:14281"
FRONTEND_BUILDS = ("main", "worker")
STORYBOOK_BUILDS = ("storybook",)

# wasm: DONE after each cargo-watch rebuild; "cargo watch" marks the first build done.
_WASM_READY = re.compile(r"(?m)^DONE$|cargo watch")
_FRONTEND_TESTS_READY = re.compile(r"Ran \d+ tests")
# vite build --watch (plugins-runtime): first successful build, then the watcher line.
_PLUGINS_READY = re.compile(r"built in \d|watching for file changes")

# The `[N] ` before it is the prefix concurrently adds to each watch's lines.
_BUILD_LINE = re.compile(r"^(?:\[\d+\] )?\[:(\w+)\] Build (completed|failure)\.(.*)$")
# Any line shadow-cljs prints about a build, which ends a failure's details.
_SHADOW_LINE = re.compile(r"^(?:\[\d+\] )?\[:")


@dataclass(frozen=True)
class BuildInfo:
    status: str  # ok | failed
    error: str | None = None


@dataclass(frozen=True)
class Probe:
    state: str  # starting | ready
    build: dict | None = None
    waiting_for: str | None = None


def http_up(docker: Docker, container: str, url: str, *, fail: bool = False) -> bool:
    """True when curl reaches `url` (optionally requiring a 2xx with --fail)."""
    argv = ["curl", "--silent", "--max-time", "2", "--output", "/dev/null"]
    if fail:
        argv.insert(1, "--fail")
    argv.append(url)
    return docker.exec(container, *argv, capture=True).ok


def backend_ready(docker: Docker, container: str) -> bool:
    return http_up(docker, container, BACKEND_READYZ, fail=True)


def shadow_http_up(docker: Docker, container: str) -> bool:
    return http_up(docker, container, SHADOW_HTTP)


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
        while i < len(lines) and lines[i].strip() and not _SHADOW_LINE.match(lines[i]):
            parts.append(lines[i].strip())
            i += 1
            if len(parts) >= 5:
                break
        error = " ".join(p for p in parts if p) or None
        out[name] = BuildInfo("failed", error)
    return out


def _plain_service_log(source: Path, service: str) -> str:
    path = devenv_dir.log_file(source, service)
    if not path.is_file():
        return ""
    text = logs.strip_ansi(path.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(logs.strip_line_timestamp(line) for line in text.splitlines())


def _shadow_log_builds(docker: Docker, container: str, window: str,
                       source: Path | None, service: str) -> dict[str, BuildInfo]:
    if source is not None:
        text = _plain_service_log(source, service)
        builds = last_shadow_builds(text)
        if builds:
            return builds
    text = tmux.capture_pane(docker, container, window) or ""
    return last_shadow_builds(text)


def _shadow_probe(docker: Docker, container: str, window: str, source: Path | None,
                  service: str, builds_needed: tuple[str, ...], http_url: str) -> Probe:
    if not http_up(docker, container, http_url):
        return Probe("starting", waiting_for=http_url)
    builds = _shadow_log_builds(docker, container, window, source, service)
    missing = [name for name in builds_needed if name not in builds]
    if missing:
        return Probe("starting", waiting_for="shadow builds " + ", ".join(f":{n}" for n in missing))
    failed = [name for name in builds_needed if builds[name].status == "failed"]
    if failed:
        first = builds[failed[0]]
        error = first.error or f":{failed[0]} build failed"
        return Probe("ready", build={"status": "failed", "error": error})
    return Probe("ready", build={"status": "ok"})


def frontend_probe(docker: Docker, container: str, window: str,
                   source: Path | None = None) -> Probe:
    return _shadow_probe(docker, container, window, source, "frontend",
                         FRONTEND_BUILDS, SHADOW_HTTP)


def storybook_probe(docker: Docker, container: str, window: str,
                    source: Path | None, storybook_port: int) -> Probe:
    # Storybook UI on 3451 (+ offset); cljs may still log [:storybook] Build….
    url = f"http://127.0.0.1:{storybook_port}"
    if not http_up(docker, container, url):
        return Probe("starting", waiting_for=url)
    builds = _shadow_log_builds(docker, container, window, source, "storybook")
    # UI up is enough when the cljs build lines are not in this log yet.
    if not any(name in builds for name in STORYBOOK_BUILDS):
        return Probe("ready", build={"status": "ok"})
    failed = [name for name in STORYBOOK_BUILDS if name in builds and builds[name].status == "failed"]
    if failed:
        first = builds[failed[0]]
        error = first.error or f":{failed[0]} build failed"
        return Probe("ready", build={"status": "failed", "error": error})
    return Probe("ready", build={"status": "ok"})


def port_probe(docker: Docker, container: str, url: str) -> Probe:
    if http_up(docker, container, url):
        return Probe("ready")
    return Probe("starting", waiting_for=url)


def _service_text(docker: Docker, container: str, window: str,
                  source: Path | None, service: str) -> str:
    if source is not None:
        text = _plain_service_log(source, service)
        if text.strip():
            return text
    return tmux.capture_pane(docker, container, window) or ""


def log_probe(docker: Docker, container: str, window: str, source: Path | None,
              service: str, pattern: re.Pattern[str], waiting_for: str) -> Probe:
    text = _service_text(docker, container, window, source, service)
    if pattern.search(text):
        return Probe("ready")
    return Probe("starting", waiting_for=waiting_for)


def probe(name: str, docker: Docker, container: str, window: str,
          source: Path | None = None, ports: Ports | None = None) -> Probe:
    """Classify a live (busy) service window."""
    if name == "backend":
        if backend_ready(docker, container):
            return Probe("ready")
        return Probe("starting", waiting_for=f"{BACKEND_READYZ}")
    if name == "frontend":
        return frontend_probe(docker, container, window, source=source)
    if name == "storybook":
        port = ports.storybook if ports is not None else 3451
        return storybook_probe(docker, container, window, source, port)
    if name == "exporter":
        return port_probe(docker, container, EXPORTER_HTTP)
    if name == "mcp":
        port = ports.mcp if ports is not None else 4401
        return port_probe(docker, container, f"http://127.0.0.1:{port}/mcp")
    if name == "serena":
        return port_probe(docker, container, SERENA_HTTP)
    if name == "media-processor":
        return port_probe(docker, container, MEDIA_PROCESSOR_HTTP)
    if name == "wasm":
        return log_probe(docker, container, window, source, name,
                         _WASM_READY, "wasm build / cargo watch")
    if name == "frontend-tests":
        return log_probe(docker, container, window, source, name,
                         _FRONTEND_TESTS_READY, "test run")
    if name == "plugins":
        return log_probe(docker, container, window, source, name,
                         _PLUGINS_READY, "vite build")
    return Probe("ready")
