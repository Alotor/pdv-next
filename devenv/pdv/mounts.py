"""Extra host directories mounted in the container (item 4B.7, D63).

`pdv ws start --mount HOST[:CONTAINER][:ro]`, repeatable, and `mounts`, a list
of the same strings, in `[container]`, `[profile.NAME].container` and
`[ws.N].container` of the developer's file; the lists join in that order, the
flag's last. HOST is absolute or starts with `~`, and must be a directory;
CONTAINER is absolute or relative to `/home/penpot`, by default
`/home/penpot/mnt/<HOST's name>`. A compose file pdv writes adds them when the
container is created, and labels the container with them, so a later start
can tell a running container whose mounts differ.
"""

import json
import os
from dataclasses import dataclass
from pathlib import Path

HOME = "/home/penpot"
DEFAULT_PARENT = f"{HOME}/mnt"
# Paths pdv mounts or owns: a target on or under one is refused.
OWNED = (f"{HOME}/penpot", f"{HOME}/workdir", f"{HOME}/.config/opencode")
LABEL = "pdv.mounts"
FILE_NAME = "mounts.yml"


class MountError(ValueError):
    """A mount pdv refuses, with the reason."""


@dataclass(frozen=True)
class Mount:
    host: Path
    target: str
    readonly: bool
    source: str  # where it came from: "flag", "config [container]", …

    @property
    def text(self) -> str:
        return f"{self.host}:{self.target}" + (":ro" if self.readonly else "")


def parse(spec: str, source: str, home: str) -> Mount:
    """One `HOST[:CONTAINER][:ro]`; raises MountError."""
    if not isinstance(spec, str) or not spec.strip():
        raise MountError("must be a non-empty string HOST[:CONTAINER][:ro]")
    parts = spec.strip().split(":")
    readonly = False
    if len(parts) > 1 and parts[-1] in ("ro", "rw"):
        readonly = parts[-1] == "ro"
        parts = parts[:-1]
    if len(parts) > 2:
        raise MountError(f"'{spec}' is not HOST[:CONTAINER][:ro]")
    host_raw = parts[0]
    if host_raw.startswith("~"):
        host_raw = home + host_raw[1:] if host_raw in ("~",) or host_raw.startswith("~/") else ""
    if not host_raw.startswith("/"):
        raise MountError(f"'{parts[0]}': the host directory must be absolute or start with ~/")
    host = Path(os.path.normpath(host_raw))
    if not host.is_dir():
        raise MountError(f"'{parts[0]}': no such directory on the host")
    target_raw = parts[1] if len(parts) == 2 else ""
    if not target_raw:
        target = f"{DEFAULT_PARENT}/{host.name}"
    elif target_raw.startswith("/"):
        target = os.path.normpath(target_raw)
    else:
        rel = target_raw[2:] if target_raw.startswith("~/") else target_raw
        target = os.path.normpath(f"{HOME}/{rel}")
    if target in ("/", HOME) or not target.startswith("/"):
        raise MountError(f"'{target}' would hide the container's home or root")
    for owned in OWNED:
        if target == owned or target.startswith(owned + "/"):
            raise MountError(f"'{target}' is on or under {owned}, which pdv mounts itself")
    return Mount(host, target, readonly, source)


def check_targets(mounts: list[Mount]) -> None:
    """Two mounts on one target are refused, naming where each came from."""
    seen: dict[str, Mount] = {}
    for m in mounts:
        if m.target in seen:
            first = seen[m.target]
            raise MountError(f"two mounts on {m.target}: {first.text} ({first.source}) and "
                             f"{m.text} ({m.source})")
        seen[m.target] = m


def label(mounts: list[Mount]) -> str:
    """What the container's label records; empty for none."""
    return " ".join(m.text for m in mounts)


def compose_file(run_dir: Path, mounts: list[Mount]) -> Path | None:
    """Write the compose file for `mounts` in `run_dir`, or remove an old one when there are none."""
    path = run_dir / FILE_NAME
    if not mounts:
        try:
            path.unlink()
        except OSError:
            pass
        return None
    q = json.dumps  # a JSON string is a YAML string
    lines = ["# Written by pdv ws start: the extra mounts (item 4B.7, D63).", "services:", "  main:",
             "    labels:", f"      {q(LABEL)}: {q(label(mounts))}", "    volumes:"]
    for m in mounts:
        lines += ["      - type: bind", f"        source: {q(str(m.host))}", f"        target: {q(m.target)}"]
        if m.readonly:
            lines.append("        read_only: true")
    run_dir.mkdir(parents=True, exist_ok=True)
    tmp = run_dir / f".{FILE_NAME}.{os.getpid()}.tmp"
    tmp.write_text("\n".join(lines) + "\n")
    tmp.replace(path)
    return path
