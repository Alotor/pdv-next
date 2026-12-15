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
