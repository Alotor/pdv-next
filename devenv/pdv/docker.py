"""Docker calls: images, the shared network, containers, exec and compose."""

import re
from collections.abc import Iterable

from .compose import ComposeCall
from .runner import Result, Runner

IMAGE = "penpotapp/devenv"
NETWORK = "penpot_shared"
PROJECT_LABEL = "com.docker.compose.project"


class Docker:
    def __init__(self, run: Runner):
        self.run = run

    def _capture(self, *args: str) -> Result:
        return self.run(["docker", *args], capture=True)

    def image_exists(self, image: str) -> bool:
        return self._capture("image", "inspect", image).ok

    def pull(self, image: str) -> Result:
        return self.run(["docker", "pull", image])

    def ensure_network(self) -> None:
        if not self._capture("network", "inspect", NETWORK).ok:
            self._capture("network", "create", NETWORK)

    def state(self, container: str) -> str | None:
        """The container's status (running, exited, created…), or None when it does not exist."""
        r = self._capture("inspect", "-f", "{{.State.Status}}", container)
        return r.stdout.strip() if r.ok else None

    def workspaces(self, running_only: bool) -> set[int]:
        """The numbers of the workspaces that have a container, or a running one."""
        args = ["ps", "--filter", f"label={PROJECT_LABEL}", "--format", f'{{{{.Label "{PROJECT_LABEL}"}}}}']
        if not running_only:
            args.insert(1, "-a")
        r = self._capture(*args)
        found = set()
        for line in r.stdout.splitlines():
            m = re.fullmatch(r"penpotdev-ws(\d+)", line.strip())
            if m:
                found.add(int(m.group(1)))
        return found

    def exec(self, container: str, *command: str, env: Iterable[tuple[str, str]] = (),
             detach: bool = False, tty: bool = False, capture: bool = False) -> Result:
        argv = ["docker", "exec"]
        if detach:
            argv.append("-d")
        if tty:
            argv.append("-ti")
        for k, v in env:
            argv += ["-e", f"{k}={v}"]
        return self.run([*argv, container, *command], capture=capture)

    def compose(self, call: ComposeCall, capture: bool = False) -> Result:
        return self.run(call.argv, env=call.env, cwd=call.cwd, capture=capture)
