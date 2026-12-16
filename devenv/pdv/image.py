"""The devenv image: whether a container or the local image is behind."""

import json
import os
import time
from collections.abc import Mapping
from pathlib import Path

from .docker import IMAGE, Docker

# Seconds a registry answer is reused before asking again.
REGISTRY_TTL = 12 * 3600


def name(tag: str) -> str:
    return f"{IMAGE}:{tag}"


def cache_file(environ: Mapping[str, str], tag: str) -> Path:
    base = environ.get("XDG_CACHE_HOME") or os.path.join(environ.get("HOME", "~"), ".cache")
    return Path(base) / "pdv" / f"registry-{tag}.json"


def registry_digest(docker: Docker, environ: Mapping[str, str], tag: str, now: float | None = None) -> str | None:
    """The registry's digest for the tag, asked at most once per REGISTRY_TTL."""
    now = time.time() if now is None else now
    path = cache_file(environ, tag)
    try:
        cached = json.loads(path.read_text())
        if now - cached["checked_at"] < REGISTRY_TTL:
            return cached["digest"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    digest = docker.registry_digest(name(tag))
    if digest:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps({"checked_at": now, "digest": digest}))
            tmp.replace(path)
        except OSError:
            pass
    return digest


def forget_registry(environ: Mapping[str, str], tag: str) -> None:
    try:
        cache_file(environ, tag).unlink()
    except OSError:
        pass


def behind_registry(docker: Docker, environ: Mapping[str, str], tag: str) -> bool:
    """True when the registry serves a digest the local image was not pulled as."""
    local = docker.repo_digests(name(tag))
    if not local:
        return False
    remote = registry_digest(docker, environ, tag)
    return bool(remote) and remote not in local


def container_behind(docker: Docker, container: str, tag: str) -> bool:
    """True when the container was created from another image than the local one."""
    used, local = docker.container_image(container), docker.image_id(name(tag))
    return bool(used and local) and used != local


def name_behind_containers(ctx, tag: str) -> None:
    """One line for each workspace whose container runs an older image than the local one."""
    docker = ctx.docker
    behind = sorted(n for n in docker.workspaces(running_only=False)
                    if container_behind(docker, ctx.instance(n).container, tag))
    for n in behind:
        flag = "" if n == 0 else f" --ws {n}"
        print(f"[ws{n}] its container keeps the older image until `pdv ws start{flag} --recreate`.")
