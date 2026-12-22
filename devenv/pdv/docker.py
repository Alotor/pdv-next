"""Docker calls: images, the shared network, containers, exec and compose."""

import re
from collections.abc import Iterable
from pathlib import Path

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

    def image_id(self, image: str) -> str | None:
        r = self._capture("image", "inspect", "-f", "{{.Id}}", image)
        return r.stdout.strip() if r.ok else None

    def repo_digests(self, image: str) -> list[str]:
        """The registry digests the local image was pulled as."""
        r = self._capture("image", "inspect", "-f", "{{range .RepoDigests}}{{println .}}{{end}}", image)
        return [line.split("@", 1)[1] for line in r.stdout.split() if "@" in line] if r.ok else []

    def registry_digest(self, image: str) -> str | None:
        """The digest the registry serves for `image`, or None when it cannot be asked."""
        r = self.run(["timeout", "10", "docker", "buildx", "imagetools", "inspect", image,
                      "--format", "{{.Manifest.Digest}}"], capture=True)
        out = r.stdout.strip()
        return out if r.ok and out.startswith("sha256:") else None

    def network_id(self) -> str | None:
        r = self._capture("network", "inspect", "-f", "{{.Id}}", NETWORK)
        return r.stdout.strip() if r.ok else None

    def ensure_network(self) -> str | None:
        """Creates the shared network when missing; returns its id."""
        if self.network_id() is None:
            self._capture("network", "create", NETWORK)
        return self.network_id()

    def container_image(self, container: str) -> str | None:
        r = self._capture("inspect", "-f", "{{.Image}}", container)
        return r.stdout.strip() if r.ok else None

    def container_network_id(self, container: str) -> str:
        """The id of the shared network the container was attached to; empty if it never ran."""
        r = self._capture("inspect", "-f", f'{{{{with index .NetworkSettings.Networks "{NETWORK}"}}}}'
                          "{{.NetworkID}}{{end}}", container)
        return r.stdout.strip() if r.ok else ""

    def bind_sources(self, container: str) -> list[str]:
        """The host paths the container bind-mounts."""
        r = self._capture("inspect", "-f", '{{range .Mounts}}{{if eq .Type "bind"}}{{println .Source}}{{end}}{{end}}',
                          container)
        return r.stdout.split() if r.ok else []

    def state(self, container: str) -> str | None:
        """The container's status (running, exited, created…), or None when it does not exist."""
        r = self._capture("inspect", "-f", "{{.State.Status}}", container)
        return r.stdout.strip() if r.ok else None

    def container_id(self, container: str) -> str | None:
        """The container's id, or None when it does not exist."""
        r = self._capture("inspect", "-f", "{{.Id}}", container)
        return r.stdout.strip() or None if r.ok else None

    def exit_code(self, container: str) -> int | None:
        """The container's last exit code, or None when it does not exist."""
        r = self._capture("inspect", "-f", "{{.State.ExitCode}}", container)
        if not r.ok:
            return None
        text = r.stdout.strip()
        return int(text) if text.isdigit() else None

    def logs_tail(self, container: str, lines: int = 40) -> str:
        """The last lines of the container's docker logs (empty when missing)."""
        r = self._capture("logs", "--tail", str(lines), container)
        return r.stdout if r.ok else ""

    def memory_current_bytes(self, container: str) -> int | None:
        """cgroup memory.current inside the container, or None when unavailable."""
        r = self.exec(container, "cat", "/sys/fs/cgroup/memory.current", capture=True)
        if not r.ok:
            return None
        text = r.stdout.strip()
        return int(text) if text.isdigit() else None

    def memory_max_bytes(self, container: str) -> int | None:
        """cgroup memory.max when a finite limit is set; None if max/missing."""
        r = self.exec(container, "cat", "/sys/fs/cgroup/memory.max", capture=True)
        if not r.ok:
            return None
        text = r.stdout.strip()
        if text in ("", "max"):
            return None
        return int(text) if text.isdigit() else None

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

    def project_containers(self, project: str) -> list[tuple[str, str]] | None:
        """Each container of a compose project as (service, state), by service; None when Docker
        cannot be asked. A running container whose health check fails or has not passed yet is
        `unhealthy` or `starting`."""
        r = self._capture("ps", "-a", "--filter", f"label={PROJECT_LABEL}={project}", "--format",
                          '{{.Label "com.docker.compose.service"}}\t{{.State}}\t{{.Status}}')
        if not r.ok:
            return None
        found = []
        for line in r.stdout.splitlines():
            service, _, rest = line.partition("\t")
            state, _, status = rest.partition("\t")
            if not service:
                continue
            if state == "running" and "(unhealthy)" in status:
                state = "unhealthy"
            elif state == "running" and "(health: starting)" in status:
                state = "starting"
            found.append((service, state))
        return sorted(found)

    def cp(self, source: str | Path, destination: str) -> Result:
        """`docker cp` from a host path into a container path (`name:path`)."""
        return self.run(["docker", "cp", str(source), destination])

    def exec(self, container: str, *command: str, env: Iterable[tuple[str, str]] = (),
             detach: bool = False, tty: bool = False, interactive: bool = False, user: str | None = None,
             workdir: str | None = None, capture: bool = False) -> Result:
        """`docker exec`; `tty` gives a terminal and stdin, `interactive` stdin alone."""
        argv = ["docker", "exec"]
        if detach:
            argv.append("-d")
        if tty:
            argv.append("-ti")
        elif interactive:
            argv.append("-i")
        if user:
            argv += ["-u", user]
        if workdir:
            argv += ["-w", workdir]
        for k, v in env:
            argv += ["-e", f"{k}={v}"]
        return self.run([*argv, container, *command], capture=capture)

    def images(self, repository: str) -> list[str]:
        """The ids of every local image of `repository`, any tag."""
        r = self._capture("images", repository, "-q")
        return sorted(set(r.stdout.split())) if r.ok else []

    def image_tags(self, repository: str) -> list[str]:
        """The tags of every local image of `repository`."""
        r = self._capture("images", repository, "--format", "{{.Tag}}")
        return sorted({t for t in r.stdout.split() if t != "<none>"}) if r.ok else []

    def remove_images(self, ids: list[str]) -> Result:
        return self.run(["docker", "rmi", *ids])

    def runtimes(self) -> list[str] | None:
        """The daemon's container runtimes, or None when it cannot be asked."""
        r = self._capture("info", "--format", "{{range $name, $_ := .Runtimes}}{{$name}} {{end}}")
        return r.stdout.split() if r.ok else None

    def mount_source(self, container: str, destination: str) -> str | None:
        """The host path bind-mounted at `destination`, if any."""
        r = self._capture("inspect", "-f", '{{range .Mounts}}{{if eq .Type "bind"}}'
                          '{{.Destination}}\t{{.Source}}{{println}}{{end}}{{end}}', container)
        for line in r.stdout.splitlines() if r.ok else []:
            dest, _, source = line.partition("\t")
            if dest == destination:
                return source
        return None

    def label(self, container: str, key: str) -> str:
        """The container's label `key`, or "" when it has none."""
        r = self._capture("inspect", "-f", f'{{{{index .Config.Labels "{key}"}}}}', container)
        value = r.stdout.strip() if r.ok else ""
        return "" if value == "<no value>" else value

    def publishes(self, container: str, port: int) -> bool:
        """Whether the container publishes its TCP `port` on the host."""
        r = self._capture("port", container, f"{port}/tcp")
        return r.ok and bool(r.stdout.strip())

    def volume_exists(self, name: str) -> bool:
        return self._capture("volume", "inspect", "--format", "{{.Name}}", name).ok

    def update_memory(self, container: str, size: str) -> Result:
        """Set the container's memory limit (`docker update --memory`).

        `--memory-swap` matches `--memory` so swap cannot bypass the ceiling.
        """
        return self.run(
            ["docker", "update", f"--memory={size}", f"--memory-swap={size}", container],
            capture=True)

    def compose(self, call: ComposeCall, capture: bool = False) -> Result:
        return self.run(call.argv, env=call.env, cwd=call.cwd, capture=capture)
