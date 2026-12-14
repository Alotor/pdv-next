"""The tmux session inside a workspace's container."""

import time
from collections.abc import Iterable

from .docker import Docker

SESSION = "penpot"


def has_session(docker: Docker, container: str) -> bool:
    return docker.exec(container, "sudo", "-EH", "-u", "penpot", "tmux", "has-session", "-t", SESSION,
                       capture=True).ok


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
