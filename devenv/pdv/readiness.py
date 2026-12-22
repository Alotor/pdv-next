"""Readiness probes for `pdv svc ensure` / `status`."""

import re
from datetime import datetime
from dataclasses import dataclass
from pathlib import Path

from . import devenv_dir, logs, tmux
from .shell import Shell

# Inside the container (defaults.env / nginx / shadow-cljs.edn / start scripts).
BACKEND_READYZ = "http://127.0.0.1:6060/readyz"
SHADOW_HTTP = "http://127.0.0.1:3448"
EXPORTER_HTTP = "http://127.0.0.1:6061"
MEDIA_PROCESSOR_HTTP = "http://127.0.0.1:6065"
SERENA_HTTP = "http://127.0.0.1:14281"
# Compose publishes these on each workspace's own host port; inside the container they are fixed.
# The warm backend test JVM's nREPL (backend/scripts/test-repl's default port).
TESTJVM_PORT = 6067
STORYBOOK_HTTP = "http://127.0.0.1:3451"
MCP_HTTP = "http://127.0.0.1:4401/mcp"
# The browser service's Chrome, on its own loopback port in the container (D75).
BROWSER_HTTP = "http://127.0.0.1:9222/json/version"
FRONTEND_BUILDS = ("main", "worker")
STORYBOOK_BUILDS = ("storybook",)

# wasm: DONE after each cargo-watch rebuild; "cargo watch" marks the first build done.
_WASM_READY = re.compile(r"(?m)^DONE$|cargo watch")
_FRONTEND_TESTS_READY = re.compile(r"Ran \d+ tests")
# vite build --watch (plugins-runtime): first successful build, then the watcher line.
_PLUGINS_READY = re.compile(r"built in \d|watching for file changes")

# The `[N] ` before it is the prefix concurrently adds to each watch's lines.
# shadow-cljs ends a completed build's line with a period and a failure's with a colon
# ("[:main] Build failure:", then the error); pdv's frontend-watch writes the same.
_BUILD_LINE = re.compile(r"^(?:\[\d+\] )?\[:(\w+)\] Build (completed|failure)[.:](.*)$")
# Any line shadow-cljs prints about a build, which ends a failure's details.
_SHADOW_LINE = re.compile(r"^(?:\[\d+\] )?\[:")
_CONCURRENTLY = re.compile(r"^\[\d+\](?: |$)")
# The frame of shadow-cljs's error block, which says nothing by itself: its rulers
# ("------ ERROR ------", "----^----") and the source excerpt ("  12 | (code)").
_ERROR_FRAME = re.compile(r"^(?:-+(?: [A-Z ]+ -+)?|[-^ ]*\^[-^ ]*|\d+ \|.*)$")
# How far a failure's details are read, and how many of their lines are kept.
_DETAIL_SCAN, _DETAIL_KEEP = 40, 4


@dataclass(frozen=True)
class BuildInfo:
    status: str  # ok | failed
    error: str | None = None


@dataclass(frozen=True)
class Probe:
    state: str  # starting | ready
    build: dict | None = None
    waiting_for: str | None = None


def http_up(shell: Shell, url: str, *, fail: bool = False) -> bool:
    """True when curl reaches `url` (optionally requiring a 2xx with --fail)."""
    argv = ["curl", "--silent", "--max-time", "2", "--output", "/dev/null"]
    if fail:
        argv.insert(1, "--fail")
    argv.append(url)
    return shell.exec(*argv, capture=True).ok


def tcp_up(shell: Shell, port: int) -> bool:
    """True when something listens on the container's loopback `port`."""
    return shell.exec("bash", "-c", f"exec 3<>/dev/tcp/127.0.0.1/{port}", capture=True).ok


def backend_ready(shell: Shell) -> bool:
    return http_up(shell, BACKEND_READYZ, fail=True)


def shadow_http_up(shell: Shell) -> bool:
    return http_up(shell, SHADOW_HTTP)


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
        # concurrently interleaves its processes' lines: the details are the failure's process's.
        own = _CONCURRENTLY.match(lines[i])
        own = own.group(0).strip() if own else None
        i += 1
        scanned = 0
        while i < len(lines) and scanned < _DETAIL_SCAN and not _SHADOW_LINE.match(lines[i]):
            prefix = _CONCURRENTLY.match(lines[i])
            if prefix and prefix.group(0).strip() != own:
                i += 1
                scanned += 1
                continue
            line = _CONCURRENTLY.sub("", lines[i]).strip()
            if not line:
                break
            if not _ERROR_FRAME.match(line) and len(parts) < _DETAIL_KEEP:
                parts.append(line)
            i += 1
            scanned += 1
        error = " ".join(p for p in parts if p) or None
        out[name] = BuildInfo("failed", error)
    return out


def _plain_service_log(source: Path, service: str) -> str:
    path = devenv_dir.log_file(source, service)
    if not path.is_file():
        return ""
    text = logs.strip_ansi(path.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(logs.strip_line_timestamp(line) for line in text.splitlines())


def _shadow_log_builds(shell: Shell, window: str,
                       source: Path | None, service: str) -> dict[str, BuildInfo]:
    if source is not None:
        text = _plain_service_log(source, service)
        builds = last_shadow_builds(text)
        if builds:
            return builds
    text = tmux.capture_pane(shell, window) or ""
    return last_shadow_builds(text)


def _shadow_probe(shell: Shell, window: str, source: Path | None,
                  service: str, builds_needed: tuple[str, ...], http_url: str) -> Probe:
    if not http_up(shell, http_url):
        return Probe("starting", waiting_for=http_url)
    builds = _shadow_log_builds(shell, window, source, service)
    missing = [name for name in builds_needed if name not in builds]
    if missing:
        return Probe("starting", waiting_for="shadow builds " + ", ".join(f":{n}" for n in missing))
    failed = [name for name in builds_needed if builds[name].status == "failed"]
    if failed:
        first = builds[failed[0]]
        error = first.error or f":{failed[0]} build failed"
        return Probe("ready", build={"status": "failed", "error": error})
    return Probe("ready", build={"status": "ok"})


def frontend_probe(shell: Shell, window: str,
                   source: Path | None = None) -> Probe:
    return _shadow_probe(shell, window, source, "frontend",
                         FRONTEND_BUILDS, SHADOW_HTTP)


def _last_build_stamp(source: Path, service: str, name: str) -> datetime | None:
    """When the last `[:name] Build …` line of a service's log was written; None when it has none."""
    path = devenv_dir.log_file(source, service)
    if not path.is_file():
        return None
    stamp = last = None
    for raw in logs.strip_ansi(path.read_text(encoding="utf-8", errors="replace")).splitlines():
        stamp = logs.parse_line_time(raw) or stamp
        m = _BUILD_LINE.match(logs.strip_line_timestamp(raw))
        if m and m.group(1) == name:
            last = stamp
    return last


def _storybook_builds(shell: Shell, window: str, source: Path | None) -> dict[str, BuildInfo]:
    """Storybook's build, from its window's log, or from the frontend's when that log has it later.

    With a selection, pdv's frontend-watch adds :storybook to the frontend's server and
    prints its compiles in the storybook window. In a plain start the server builds it from
    its start, as develop's does, and its compiles are in the frontend's log.
    """
    own = _shadow_log_builds(shell, window, source, "storybook")
    if source is None:
        return own
    later = _last_build_stamp(source, "frontend", "storybook")
    own_at = _last_build_stamp(source, "storybook", "storybook")
    if later is not None and (own_at is None or later > own_at):
        server = last_shadow_builds(_plain_service_log(source, "frontend"))
        if "storybook" in server:
            return {**own, "storybook": server["storybook"]}
    return own


def storybook_probe(shell: Shell, window: str, source: Path | None) -> Probe:
    # Storybook UI; cljs may still log [:storybook] Build….
    url = STORYBOOK_HTTP
    if not http_up(shell, url):
        return Probe("starting", waiting_for=url)
    builds = _storybook_builds(shell, window, source)
    # UI up is enough when the cljs build lines are not in this log yet.
    if not any(name in builds for name in STORYBOOK_BUILDS):
        return Probe("ready", build={"status": "ok"})
    failed = [name for name in STORYBOOK_BUILDS if name in builds and builds[name].status == "failed"]
    if failed:
        first = builds[failed[0]]
        error = first.error or f":{failed[0]} build failed"
        return Probe("ready", build={"status": "failed", "error": error})
    return Probe("ready", build={"status": "ok"})


def port_probe(shell: Shell, url: str) -> Probe:
    if http_up(shell, url):
        return Probe("ready")
    return Probe("starting", waiting_for=url)


def _service_text(shell: Shell, window: str,
                  source: Path | None, service: str) -> str:
    if source is not None:
        text = _plain_service_log(source, service)
        if text.strip():
            return text
    return tmux.capture_pane(shell, window) or ""


def service_text(shell: Shell, window: str, source: Path | None, service: str) -> str:
    """The service's log, or its pane when the log is empty."""
    return _service_text(shell, window, source, service)


def log_probe(shell: Shell, window: str, source: Path | None,
              service: str, pattern: re.Pattern[str], waiting_for: str) -> Probe:
    text = _service_text(shell, window, source, service)
    if pattern.search(text):
        return Probe("ready")
    return Probe("starting", waiting_for=waiting_for)


def probe(name: str, shell: Shell, window: str,
          source: Path | None = None) -> Probe:
    """Classify a live (busy) service window."""
    if name == "backend":
        if backend_ready(shell):
            return Probe("ready")
        return Probe("starting", waiting_for=f"{BACKEND_READYZ}")
    if name == "frontend":
        return frontend_probe(shell, window, source=source)
    if name == "storybook":
        return storybook_probe(shell, window, source)
    if name == "exporter":
        return port_probe(shell, EXPORTER_HTTP)
    if name == "mcp":
        return port_probe(shell, MCP_HTTP)
    if name == "serena":
        return port_probe(shell, SERENA_HTTP)
    if name == "media-processor":
        return port_probe(shell, MEDIA_PROCESSOR_HTTP)
    if name == "browser":
        return port_probe(shell, BROWSER_HTTP)
    if name == "testjvm":
        if tcp_up(shell, TESTJVM_PORT):
            return Probe("ready")
        return Probe("starting", waiting_for=f"nREPL on 127.0.0.1:{TESTJVM_PORT}")
    if name == "wasm":
        return log_probe(shell, window, source, name,
                         _WASM_READY, "wasm build / cargo watch")
    if name == "frontend-tests":
        return log_probe(shell, window, source, name,
                         _FRONTEND_TESTS_READY, "test run")
    if name == "plugins":
        return log_probe(shell, window, source, name,
                         _PLUGINS_READY, "vite build")
    return Probe("ready")
