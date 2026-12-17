"""Run commands in the workspace: `docker exec` on the host, locally inside."""

import os
import subprocess
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .docker import Docker
from .runner import Result, Runner


class Shell:
    """Commands as seen from inside the workspace container."""

    def exec(self, *command: str, env: Iterable[tuple[str, str]] = (),
             detach: bool = False, tty: bool = False, capture: bool = False) -> Result:
        raise NotImplementedError


@dataclass
class DockerShell(Shell):
    docker: Docker
    container: str

    def exec(self, *command: str, env: Iterable[tuple[str, str]] = (),
             detach: bool = False, tty: bool = False, capture: bool = False) -> Result:
        return self.docker.exec(self.container, *command, env=env, detach=detach,
                                tty=tty, capture=capture)


@dataclass
class LocalShell(Shell):
    """Run argv in this process's environment (already inside the container)."""

    run: Runner
    environ: Mapping[str, str] | None = None

    def exec(self, *command: str, env: Iterable[tuple[str, str]] = (),
             detach: bool = False, tty: bool = False, capture: bool = False) -> Result:
        base = dict(self.environ) if self.environ is not None else dict(os.environ)
        for k, v in env:
            base[k] = v
        argv = list(command)
        if detach:
            # Mirror `docker exec -d`: start and do not wait.
            kwargs: dict = {
                "env": base,
                "start_new_session": True,
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
            }
            if tty:
                kwargs.pop("stdin", None)
            subprocess.Popen(argv, **kwargs)
            return Result(0)
        return self.run(argv, env=base, capture=capture)
