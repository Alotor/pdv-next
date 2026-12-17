"""Runs external commands; tests replace it with a fake that records calls."""

import os
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Result:
    returncode: int
    stdout: str = ""
    stderr: str = ""

    @property
    def ok(self) -> bool:
        return self.returncode == 0


class Runner:
    def __call__(self, argv: Sequence[str], *, env: Mapping[str, str] | None = None,
                 cwd: Path | None = None, capture: bool = False) -> Result:
        """Runs `argv`; with `capture`, returns its output instead of showing it.

        pdv's own output is flushed first, so it stays in order with the
        command's when both go to a file or a pipe.
        """
        if not capture:
            sys.stdout.flush()
            sys.stderr.flush()
        pipe = subprocess.PIPE if capture else None
        try:
            r = subprocess.run(list(argv), env=None if env is None else dict(env), cwd=cwd,
                               text=True, stdout=pipe, stderr=pipe)
        except FileNotFoundError:
            raise _missing(argv[0]) from None
        return Result(r.returncode, r.stdout or "", r.stderr or "")

    def exec(self, argv: Sequence[str], *, env: Mapping[str, str] | None = None, cwd: Path | None = None):
        """Replaces pdv with `argv`, as a shell's exec does; does not return."""
        sys.stdout.flush()
        sys.stderr.flush()
        if cwd is not None:
            os.chdir(cwd)
        try:
            os.execvpe(argv[0], list(argv), dict(os.environ if env is None else env))
        except FileNotFoundError:
            raise _missing(argv[0]) from None


def _missing(program: str):
    """The error for a program that is not installed: pdv's own, with no traceback."""
    from .command import PdvError

    hint = " (inside the devenv container there is no Docker CLI)" if program == "docker" else ""
    return PdvError(f"'{program}' is not installed or not on the PATH{hint}", 127)
