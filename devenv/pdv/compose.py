"""The `docker compose` calls for the shared infra and for one instance.

Each call runs with exactly the environment it lists, as manage.sh's
`env -i` does, so nothing from the caller's shell reaches compose's
variable substitution by accident.
"""

import shlex
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .defaults import DEFAULTS_FILE
from .instance import Instance

INFRA_PROJECT = "penpotdev-infra"
INFRA_FILE = "docker/devenv/docker-compose.infra.yml"
MAIN_FILE = "docker/devenv/docker-compose.main.yml"
OPENCODE_FILE = "docker/devenv/docker-compose.opencode.yml"
WORKDIR_FILE = "docker/devenv/docker-compose.workdir.yml"
GPU_FILE = "docker/devenv/docker-compose.gpu.yml"


@dataclass(frozen=True)
class Host:
    """What every compose call takes from the host."""

    home: str
    path: str
    uid: int
    devenv_tag: str = "latest"


@dataclass(frozen=True)
class ComposeCall:
    argv: tuple[str, ...]
    env: dict[str, str] = field(hash=False)
    cwd: Path

    def shell(self) -> str:
        """The call as one shell line, for display."""
        env = " ".join(shlex.quote(f"{k}={v}") for k, v in self.env.items())
        return f"cd {shlex.quote(str(self.cwd))} && env -i {env} {shlex.join(self.argv)}"

    def run(self, **kwargs) -> subprocess.CompletedProcess:
        return subprocess.run(self.argv, env=self.env, cwd=self.cwd, **kwargs)


def infra(checkout: Path, host: Host, *args: str) -> ComposeCall:
    env = {"HOME": host.home, "PATH": host.path, "PWD": str(checkout)}
    argv = ("docker", "compose", "-p", INFRA_PROJECT, "--env-file", DEFAULTS_FILE, "-f", INFRA_FILE, *args)
    return ComposeCall(argv, env, checkout)


def instance(inst: Instance, host: Host, *args: str, opencode_config: Path | None = None,
             workdir: Path | None = None, source_path: Path | None = None, gpu: bool = False) -> ComposeCall:
    """A compose call for one instance; `source_path` replaces ws0's in workdir mode."""
    files = ["-f", MAIN_FILE]
    extra = {}
    if opencode_config is not None:
        files += ["-f", OPENCODE_FILE]
        extra["PENPOT_OPENCODE_CONFIG_DIR"] = str(opencode_config)
    if workdir is not None:
        files += ["-f", WORKDIR_FILE]
        extra["PENPOT_WORKDIR"] = str(workdir)
    if gpu:
        files += ["-f", GPU_FILE]
    env = {
        "HOME": host.home,
        "PATH": host.path,
        "PWD": str(inst.checkout),
        "CURRENT_USER_ID": str(host.uid),
        "PENPOT_SOURCE_PATH": str(source_path or inst.source_path),
        "DEVENV_TAG": host.devenv_tag,
        **extra,
        **dict(inst.env_overrides()),
    }
    argv = ("docker", "compose", "-p", inst.project, "--env-file", DEFAULTS_FILE, *files, *args)
    return ComposeCall(argv, env, inst.checkout)
