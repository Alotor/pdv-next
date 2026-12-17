"""The tmux session inside a workspace's container."""

import re
import shlex
import time
from collections.abc import Iterable
from dataclasses import dataclass

from .shell import Shell

SESSION = "penpot"
# The window a new session opens with.
FIRST_WINDOW = "shell"
# The developer's own tmux settings, kept in the home volume (the image replaces ~/.tmux.conf).
LOCAL_CONF = "/home/penpot/.tmux.conf.local"
_WINDOW_LINE = re.compile(r"^(\d+)\t(.*)\t(\d+)$")


@dataclass(frozen=True)
class Window:
    index: int
    name: str
    panes: int


def has_session(shell: Shell) -> bool:
    return shell.exec("sudo", "-EH", "-u", "penpot", "tmux", "has-session", "-t", SESSION,
                      capture=True).ok


def list_windows(shell: Shell) -> list[Window] | None:
    """The session's windows, or None when there is no session."""
    if not has_session(shell):
        return None
    r = shell.exec("sudo", "-EH", "-u", "penpot", "tmux", "list-windows", "-t", SESSION,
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


def wait_session(shell: Shell, timeout: float = 120) -> bool:
    deadline = time.monotonic() + timeout
    while not has_session(shell):
        if time.monotonic() >= deadline:
            return False
        time.sleep(2)
    return True


def attach(shell: Shell, env: Iterable[tuple[str, str]] = ()) -> int:
    return shell.exec("sudo", "-EH", "-u", "penpot", "tmux", "attach", "-t", SESSION,
                      env=env, tty=True).returncode


def _tmux(shell: Shell, *args: str, capture: bool = True):
    return shell.exec("sudo", "-EH", "-u", "penpot", "tmux", *args, capture=capture)


def target(window: str) -> str:
    """`session:window` for tmux -t (window names may contain spaces)."""
    return f"{SESSION}:{window}"


def ensure_session(shell: Shell, env: Iterable[tuple[str, str]] = ()) -> bool:
    """Create a detached session with a shell window when none exists; True when it created one.

    `env` becomes the tmux server's environment, which every window inherits.
    """
    if has_session(shell):
        return False
    r = shell.exec("sudo", "-EH", "-u", "penpot", "tmux", "new-session", "-d",
                   "-s", SESSION, "-n", FIRST_WINDOW, env=env, capture=True)
    if not r.ok:
        from .command import PdvError
        raise PdvError(f"could not create the tmux session: {r.stderr or r.stdout}")
    # -q says nothing when the file is missing.
    _tmux(shell, "source-file", "-q", LOCAL_CONF)
    return True


def select_window(shell: Shell, window: str) -> bool:
    return _tmux(shell, "select-window", "-t", target(window)).ok


def kill_window(shell: Shell, window: str) -> bool:
    return _tmux(shell, "kill-window", "-t", target(window)).ok


def rename_window(shell: Shell, old: str, new: str) -> bool:
    return _tmux(shell, "rename-window", "-t", target(old), new).ok


def new_window(shell: Shell, window: str) -> bool:
    return _tmux(shell, "new-window", "-t", SESSION, "-n", window).ok


def split_window(shell: Shell, window: str) -> bool:
    return _tmux(shell, "split-window", "-v", "-t", target(window)).ok


def send_line(shell: Shell, window: str, line: str) -> bool:
    """Type one shell line into the window and press Enter."""
    return _tmux(shell, "send-keys", "-t", target(window), line, "Enter").ok


def pane_dead(shell: Shell, window: str) -> bool | None:
    """True when any pane in the window is dead; None when the window is missing."""
    r = _tmux(shell, "list-panes", "-t", target(window), "-F", "#{pane_dead}")
    if not r.ok:
        return None
    values = [line.strip() for line in r.stdout.splitlines() if line.strip()]
    if not values:
        return None
    return any(v == "1" for v in values)


# Typed start leaves a shell in the window; idle shell ⇒ service exited (Ctrl-C).
# Every pane must be busy: exporter's two panes fail the service when either ends.
_PANE_BUSY_SCRIPT = r"""
for pid; do
  comm=$(ps -o comm= -p "$pid" 2>/dev/null) || exit 1
  [ -n "$comm" ] || exit 1
  case "$comm" in
    bash|sh|zsh|dash|fish)
      kids=$(ps --ppid "$pid" -o pid= 2>/dev/null || true)
      [ -n "$kids" ] || exit 1
      ;;
  esac
done
exit 0
"""


def pane_busy(shell: Shell, window: str) -> bool | None:
    """True when every pane runs work; False if any is an idle shell (or gone)."""
    r = _tmux(shell, "list-panes", "-t", target(window), "-F", "#{pane_pid}")
    if not r.ok:
        return None
    pids = [line.strip() for line in r.stdout.splitlines() if line.strip()]
    if not pids:
        return None
    check = shell.exec("bash", "-c", _PANE_BUSY_SCRIPT, "pane-busy", *pids, capture=True)
    return check.ok


def wait_pane_busy(shell: Shell, window: str, timeout: float = 30) -> bool:
    """True once every pane shows work after typing a start command (bashrc settle)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pane_dead(shell, window) is True:
            return False
        if pane_busy(shell, window) is True:
            return True
        time.sleep(0.2)
    return pane_busy(shell, window) is True


def capture_pane(shell: Shell, window: str, start: int = -400) -> str | None:
    """Recent pane text, or None when the window is missing."""
    r = _tmux(shell, "capture-pane", "-p", "-t", target(window), "-S", str(start))
    return r.stdout if r.ok else None


def pane_target(window: str, pane: int | None = None) -> str:
    """`session:window` or `session:window.N` for a specific pane."""
    base = target(window)
    return base if pane is None else f"{base}.{pane}"


# Prefix each line with a host timestamp so `pdv svc logs --since` can filter.
# stdbuf -oL: without line buffering the log stays empty until the buffer fills.
_PIPE_STAMP = (
    "stdbuf -oL -eL bash -c "
    "'while IFS= read -r line; do "
    "printf \"[%s] %s\\n\" \"$(date +%Y-%m-%dT%H:%M:%S%z)\" \"$line\"; "
    "done'"
)


def pipe_pane(shell: Shell, window: str, log_path: str,
              pane: int | None = None) -> bool:
    """Append a pane's output to `log_path` inside the container (timestamped)."""
    # -o keeps the pipe when the pane command exits (idle shell after crash).
    # tmux passes the command through strftime, so each % is doubled to reach the shell.
    cmd = f"{_PIPE_STAMP} >> {shlex.quote(log_path)}".replace("%", "%%")
    return _tmux(shell, "pipe-pane", "-o", "-t", pane_target(window, pane), cmd).ok
