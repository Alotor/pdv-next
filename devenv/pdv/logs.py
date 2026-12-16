"""Service log files under `.devenv/logs/` (tmux pipe-pane)."""

import re
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import devenv_dir, tmux
from .command import PdvError
from .docker import Docker

# CSI / OSC / CR — enough to make shadow-cljs / clojure lines readable.
_ANSI = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\r")

_DURATION = re.compile(r"^(\d+)([smhd])$")
_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}

# Written by tmux.pipe_pane: [2026-12-16T14:07:00+0100] line
_TS_PREFIX = re.compile(
    r"^\[(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{4})\] ?(.*)$"
)

# Fallback when a log has no timestamps (rotated older files, hand-written).
_SINCE_TAIL = {
    "s": 80,
    "m": 200,
    "h": 800,
    "d": 2000,
}


def strip_ansi(text: str) -> str:
    return _ANSI.sub("", text)


def parse_since(raw: str) -> tuple[timedelta, int]:
    """Duration and a fallback tail line count when the log has no timestamps."""
    m = _DURATION.fullmatch(raw.strip())
    if not m:
        raise PdvError(f"invalid --since value: '{raw}' (expected e.g. 5m, 2h, 30s)", 2)
    n, unit = int(m.group(1)), m.group(2)
    return timedelta(seconds=n * _UNITS[unit]), max(_SINCE_TAIL[unit], n * 4)


def parse_line_time(line: str) -> datetime | None:
    """The timestamp prefix of a pipe-pane line, or None."""
    m = _TS_PREFIX.match(line)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        return None


def strip_line_timestamp(line: str) -> str:
    """Remove the `[timestamp]` prefix when present."""
    m = _TS_PREFIX.match(line)
    return m.group(2) if m else line


def lines_since(lines: list[str], since: timedelta,
                now: datetime | None = None) -> tuple[list[str], bool]:
    """Lines at or after `now - since`. Second value is True when timestamps were used."""
    now = now or datetime.now().astimezone()
    cutoff = now - since
    kept: list[str] = []
    saw_ts = False
    for line in lines:
        ts = parse_line_time(line)
        if ts is None:
            if saw_ts and kept:
                kept.append(line)
            continue
        saw_ts = True
        if ts >= cutoff:
            kept.append(line)
    return kept, saw_ts


def rotate_and_pipe(docker: Docker, container: str, name: str, window: str,
                    pane: int | None = None) -> None:
    """Start a fresh log file in the container and attach pipe-pane to it.

    Create the file as `penpot`: a root-owned empty log makes pipe-pane's
    append fail and tmux drops the pipe (empty file, `pane_pipe=0`).
    `pane` selects a tmux pane index when the window has more than one.
    """
    log = devenv_dir.container_log(name)
    prev = f"{log}.1"
    script = (
        f'mkdir -p "{devenv_dir.CONTAINER_LOG_DIR}" && '
        f'if [ -f "{log}" ]; then mv -f "{log}" "{prev}"; fi && '
        f': > "{log}"'
    )
    # Same user as tmux / pipe-pane, so the append is allowed.
    r = docker.exec(container, "sudo", "-EH", "-u", "penpot", "bash", "-c", script, capture=True)
    if not r.ok:
        raise PdvError(f"could not prepare the log for {name}: {r.stderr or r.stdout}")
    if not tmux.pipe_pane(docker, container, window, log, pane=pane):
        raise PdvError(f"could not attach pipe-pane for {name}")


def read_plain(path: Path, *, tail: int | None = None,
               since: timedelta | None = None,
               since_fallback_tail: int | None = None,
               now: datetime | None = None) -> str:
    """Log text with escapes stripped; optional --since or last-N-lines tail."""
    if not path.is_file():
        return ""
    text = strip_ansi(path.read_text(encoding="utf-8", errors="replace"))
    lines = text.splitlines()
    if since is not None:
        kept, used_ts = lines_since(lines, since, now=now)
        if used_ts:
            lines = kept
        else:
            # No timestamps yet (old log): keep the scaled fallback tail.
            n = since_fallback_tail if since_fallback_tail is not None else 200
            lines = lines[-n:]
    elif tail is not None:
        lines = lines[-tail:]
    return "\n".join(lines) + ("\n" if lines else "")


def follow(path: Path, *, tail: int | None = None,
           since: timedelta | None = None,
           since_fallback_tail: int | None = None,
           now: datetime | None = None) -> None:
    """Print existing tail/since window, then new log lines until interrupted."""
    printed = read_plain(path, tail=tail, since=since,
                         since_fallback_tail=since_fallback_tail, now=now)
    if printed:
        print(printed, end="" if printed.endswith("\n") else "\n")
    offset = path.stat().st_size if path.is_file() else 0
    while True:
        time.sleep(0.4)
        if not path.is_file():
            continue
        size = path.stat().st_size
        if size < offset:
            offset = 0
        if size == offset:
            continue
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            fh.seek(offset)
            chunk = strip_ansi(fh.read())
            offset = fh.tell()
        if chunk:
            print(chunk, end="" if chunk.endswith("\n") else "\n", flush=True)
