"""The tmux session inside a workspace's container."""

import re
import time
from collections.abc import Iterable
from dataclasses import dataclass

from .docker import Docker

SESSION = "penpot"
_WINDOW_LINE = re.compile(r"^(\d+)\t(.*)\t(\d+)$")


@dataclass(frozen=True)
class Window:
    index: int
    name: str
    panes: int


def has_session(docker: Docker, container: str) -> bool:
    return docker.exec(container, "sudo", "-EH", "-u", "penpot", "tmux", "has-session", "-t", SESSION,
                       capture=True).ok


def list_windows(docker: Docker, container: str) -> list[Window] | None:
    """The session's windows, or None when there is no session."""
    if not has_session(docker, container):
        return None
    r = docker.exec(container, "sudo", "-EH", "-u", "penpot", "tmux", "list-windows", "-t", SESSION,
                    "-F", "#{window_index}\t#{window_name}\t#{window_panes}", capture=True)
    if not r.ok:
        return None
    windows = []
    for line in r.stdout.splitlines():
        m = _WINDOW_LINE.match(line)
        if not m:
            continue
        windows.append(Window(int(m.group(1)), m.group(2), int(m.group(3))))
    return windows


def wait_session(docker: Docker, container: str, timeout: float = 120) -> bool:
    deadline = time.monotonic() + timeout
    while not has_session(docker, container):
        if time.monotonic() >= deadline:
            return False
        time.sleep(2)
    return True


def attach(docker: Docker, container: str, env: Iterable[tuple[str, str]] = ()) -> int:
    return docker.exec(container, "sudo", "-EH", "-u", "penpot", "tmux", "attach", "-t", SESSION,
                       env=env, tty=True).returncode


def _tmux(docker: Docker, container: str, *args: str, capture: bool = True):
    return docker.exec(container, "sudo", "-EH", "-u", "penpot", "tmux", *args, capture=capture)


def target(window: str) -> str:
    """`session:window` for tmux -t (window names may contain spaces)."""
    return f"{SESSION}:{window}"


def ensure_session(docker: Docker, container: str) -> None:
    """Create a detached session with a shell window when none exists."""
    if has_session(docker, container):
        return
    r = _tmux(docker, container, "new-session", "-d", "-s", SESSION, "-n", "shell")
    if not r.ok:
        from .command import PdvError
        raise PdvError(f"could not create the tmux session: {r.stderr or r.stdout}")


def kill_window(docker: Docker, container: str, window: str) -> bool:
    return _tmux(docker, container, "kill-window", "-t", target(window)).ok


def new_window(docker: Docker, container: str, window: str) -> bool:
    return _tmux(docker, container, "new-window", "-t", SESSION, "-n", window).ok


def split_window(docker: Docker, container: str, window: str) -> bool:
    return _tmux(docker, container, "split-window", "-v", "-t", target(window)).ok


def send_line(docker: Docker, container: str, window: str, line: str) -> bool:
    """Type one shell line into the window and press Enter."""
    return _tmux(docker, container, "send-keys", "-t", target(window), line, "Enter").ok


def pane_dead(docker: Docker, container: str, window: str) -> bool | None:
    """True when any pane in the window is dead; None when the window is missing."""
    r = _tmux(docker, container, "list-panes", "-t", target(window), "-F", "#{pane_dead}")
    if not r.ok:
        return None
    values = [line.strip() for line in r.stdout.splitlines() if line.strip()]
    if not values:
        return None
    return any(v == "1" for v in values)
