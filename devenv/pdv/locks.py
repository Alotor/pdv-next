"""Per-service `flock` under `.devenv/locks/` (section 5.2)."""

import fcntl
from contextlib import contextmanager
from pathlib import Path

from . import devenv_dir


@contextmanager
def service_lock(source: Path, name: str):
    """Exclusive lock for one service; released when the process exits."""
    devenv_dir.ensure_layout(source)
    path = devenv_dir.lock_file(source, name)
    with open(path, "a+", encoding="utf-8") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
