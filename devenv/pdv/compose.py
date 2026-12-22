"""The `docker compose` calls for the shared infra and for one instance.

Each call runs with exactly the environment it lists, as manage.sh's
`env -i` does, so nothing from the caller's shell reaches compose's
variable substitution by accident. The variables that choose the Docker
daemon are the exception: compose talks to the same daemon as pdv's other
docker calls.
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
NREPL_FILE = "docker/devenv/docker-compose.nrepl.yml"
# pdv's own overlay for browse's relay (D73), shipped with pdv, not with Penpot.
BROWSE_FILE = Path(__file__).resolve().parent / "compose" / "browse.yml"
# And for the `browser` service's debugging port (D75).
BROWSER_FILE = Path(__file__).resolve().parent / "compose" / "browser.yml"

# The caller's variables that choose the daemon and how to reach it.
DAEMON_VARS = ("DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_CONFIG", "DOCKER_CERT_PATH", "DOCKER_TLS_VERIFY")


@dataclass(frozen=True)
class Host:
    """What every compose call takes from the host."""

    home: str
    path: str
    uid: int
    devenv_tag: str = "latest"
    # The DAEMON_VARS set in the caller's environment.
    daemon: tuple[tuple[str, str], ...] = ()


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
    env = {"HOME": host.home, "PATH": host.path, "PWD": str(checkout), **dict(host.daemon)}
    argv = ("docker", "compose", "-p", INFRA_PROJECT, "--env-file", DEFAULTS_FILE, "-f", INFRA_FILE, *args)
    return ComposeCall(argv, env, checkout)


def instance(inst: Instance, host: Host, *args: str, opencode_config: Path | None = None,
             workdir: Path | None = None, source_path: Path | None = None, gpu: bool = False,
             nrepl: bool = False, bind: str | None = None, browse: bool = False,
             mounts_file: Path | None = None) -> ComposeCall:
    """A compose call for one instance; `source_path` replaces ws0's in workdir mode.

    `nrepl` publishes the backend's nREPL on loopback, with a file manage.sh
    never adds, so its calls stay as they are. `browse` publishes browse's
    relay port and the `browser` service's debugging port with pdv's own
    files (D73, D75), which manage.sh never adds either.
    `bind` publishes the other public ports on that address (section 5.12).
    `mounts_file` is pdv's file of the extra mounts (item 4B.7, D63).
    """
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
    if nrepl:
        files += ["-f", NREPL_FILE]
        extra["PENPOT_NREPL_PORT"] = str(inst.nrepl_port)
    if browse:
        files += ["-f", str(BROWSE_FILE)]
        extra["PDV_BROWSE_PORT"] = str(inst.browse_port)
        files += ["-f", str(BROWSER_FILE)]
        extra["PDV_BROWSER_PORT"] = str(inst.browser_port)
    if mounts_file is not None:
        files += ["-f", str(mounts_file)]
    env = {
        "HOME": host.home,
        "PATH": host.path,
        "PWD": str(inst.checkout),
        **dict(host.daemon),
        "CURRENT_USER_ID": str(host.uid),
        "PENPOT_SOURCE_PATH": str(source_path or inst.source_path),
        "DEVENV_TAG": host.devenv_tag,
        **extra,
        **dict(inst.env_overrides(bind=bind)),
    }
    argv = ("docker", "compose", "-p", inst.project, "--env-file", DEFAULTS_FILE, *files, *args)
    return ComposeCall(argv, env, inst.checkout)
