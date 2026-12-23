"""Rootless Docker: the container user's write access to the mounted tree.

With rootless Docker (or a user-namespace remap) the image's `penpot` maps
to a sub-uid that has no rights on a tree the host user owns, and every
watcher's install fails with EACCES. The grant, on every entry the host user
owns, without following symbolic links:

  user:<cuid>:rwX          the container user reads and writes
  default:user:<cuid>:rwx  and so does everything created later
  default:user:<me>:rwx    the host user keeps write access to what the
                           container creates

It runs before the container starts, since the watchers install within
seconds, and after a copy is made: rsync sets the mask from its own modes.
"""

import os
import shutil
import tempfile
from pathlib import Path

from .docker import Docker

# `docker info` security options that mean the container's uids are remapped.
REMAPPED = ("name=rootless", "name=userns")


def remapped(docker: Docker) -> bool:
    r = docker.run(["docker", "info", "--format", "{{json .SecurityOptions}}"], capture=True)
    return r.ok and any(opt in r.stdout for opt in REMAPPED)


def container_uid(docker: Docker, image: str) -> int | None:
    """The host uid that the image's penpot user writes as, measured with a one-shot container."""
    probe = Path(tempfile.mkdtemp(prefix="pdv-uid-"))
    try:
        probe.chmod(0o777)
        r = docker.run(["docker", "run", "--rm", "--network", "none", "--user", "penpot", "--entrypoint", "touch",
                        "-v", f"{probe}:/probe", image, "/probe/uid"], capture=True)
        return (probe / "uid").stat().st_uid if r.ok else None
    except OSError:
        return None
    finally:
        try:
            shutil.rmtree(probe)
        except OSError as e:
            print(f"warning: could not remove {probe}: {e}; remove it by hand")


def granted(docker: Docker, tree: Path, cuid: int) -> bool:
    r = docker.run(["getfacl", "-cpn", str(tree)], capture=True)
    lines = r.stdout.splitlines() if r.ok else []
    return f"user:{cuid}:rwx" in lines and f"default:user:{cuid}:rwx" in lines


def ensure_access(docker: Docker, tree: Path, image: str, label: str) -> None:
    """Grants the container user write access to `tree` when Docker remaps it; says why when it cannot."""
    if not remapped(docker):
        return
    tree = tree.resolve()
    cuid, me = container_uid(docker, image), os.getuid()
    if cuid is None:
        print(f"[{label}] warning: could not measure the container user's host uid; if the watchers fail "
              f"with EACCES, grant it write access to {tree}")
        return
    if cuid == me or granted(docker, tree, cuid):
        return
    if not shutil.which("setfacl"):
        print(f"[{label}] warning: setfacl is missing (install the acl package), so the container user "
              f"(host uid {cuid}) cannot write {tree}; the watchers will fail with EACCES")
        return
    print(f"[{label}] granting the container user (host uid {cuid}) write access to {tree} ...")
    run = docker.run
    run(["find", str(tree), "-user", str(me), "!", "-type", "l",
         "-exec", "setfacl", "-m", f"u:{cuid}:rwX", "{}", "+"])
    run(["find", str(tree), "-user", str(me), "-type", "d",
         "-exec", "setfacl", "-m", f"d:u:{cuid}:rwx,d:u:{me}:rwx", "{}", "+"])
    check = run(["docker", "run", "--rm", "--network", "none", "--user", "penpot", "--entrypoint", "sh",
                 "-v", f"{tree}:/w", image, "-c", "touch /w/.pdv-access && rm /w/.pdv-access"], capture=True)
    if not check.ok:
        print(f"[{label}] warning: the container user still cannot write {tree}; see getfacl -n {tree}")
