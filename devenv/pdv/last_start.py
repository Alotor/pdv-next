"""The options a workspace's container was started with, kept for its next start.

A start that finds the container still there, recreating it or starting it
again after it exited, reuses each option it is not given; a start after
`pdv ws stop`, which removes the container, begins from its own options.
"""

import json
from pathlib import Path
from typing import Mapping

from . import services

# The options kept: each with the value that means "not given".
KEPT = {"services": None, "profile": None, "with_services": None, "without_services": None,
        "agentic": False, "backend_uri": None, "serena_context": None,
        "opencode_config": None, "workdir": None, "gpu": False, "env": [], "mount": [], "db": None}
# The options that select services: kept or given together, never mixed. A deployed
# backend goes with the selection that leaves the local one out.
SELECTION = ("services", "profile", "with_services", "without_services", "backend_uri")
FLAGS = {"with_services": "--with", "without_services": "--without", "backend_uri": "--backend-uri"}


# The start's own environment (PENPOT_DEVENV_*, PENPOT_FLAGS), kept beside its options.
ENVIRON = "environ"


def path(environ: Mapping[str, str], container: str) -> Path:
    home = Path(environ.get("HOME", "~")).expanduser()
    state = Path(environ["XDG_STATE_HOME"]) if environ.get("XDG_STATE_HOME") else home / ".local" / "state"
    return state / "pdv" / f"{container}.json"


def given_services(args, environ: Mapping[str, str]) -> str | None:
    """The service list this start names, as a raw list; None when it names none."""
    if args.no_services:
        return ""
    return args.services if args.services is not None else environ.get(services.VARIABLE)


def selects(args, environ: Mapping[str, str]) -> bool:
    """Whether this start names its services, by a list, a profile, --with or --without."""
    return given_services(args, environ) is not None or any(
        getattr(args, key, None) is not None for key in SELECTION[1:-1])


def load(environ: Mapping[str, str], container: str, container_id: str | None = None) -> dict:
    """The options kept for `container`; none when the record names another container than `container_id`."""
    try:
        found = json.loads(path(environ, container).read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(found, dict):
        return {}
    if container_id and found.get("container_id") not in (None, container_id):
        # Another container of that name, such as manage.sh's for the same slot.
        return {}
    return {k: v for k, v in found.items() if k in KEPT}


def load_environ(environ: Mapping[str, str], container: str,
                 container_id: str | None = None) -> dict[str, str] | None:
    """The environment the container's start read; None for a start that recorded none."""
    try:
        found = json.loads(path(environ, container).read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(found, dict) or not isinstance(found.get(ENVIRON), dict):
        return None
    if container_id and found.get("container_id") not in (None, container_id):
        return None
    return {str(k): str(v) for k, v in found[ENVIRON].items()}


def forget(environ: Mapping[str, str], container: str) -> None:
    """Delete the record: a container that is gone keeps no options."""
    try:
        path(environ, container).unlink()
    except OSError:
        pass


def fill(args, environ: Mapping[str, str], kept: dict) -> list[str]:
    """Sets each option the start does not give from `kept`; the flags reused, for a note."""
    reused = []
    selected = selects(args, environ)
    for key, empty in KEPT.items():
        if key not in kept or kept[key] == empty:
            continue
        if key in SELECTION:
            if selected:
                continue
            setattr(args, key, kept[key])
            if key == "services":
                reused.append(f"--services '{kept[key]}'" if kept[key] else "--no-services")
            else:
                reused.append(f"{FLAGS.get(key, '--' + key)} {kept[key]}")
        elif getattr(args, key) == empty:
            setattr(args, key, kept[key])
            flag = "--" + key.replace("_", "-")
            if key == "env":
                reused += [f"-e {e}" for e in kept[key]]
            elif key == "mount":
                reused += [f"--mount {m}" for m in kept[key]]
            else:
                reused.append(flag if kept[key] is True else f"{flag} {kept[key]}")
    return reused


def save(environ: Mapping[str, str], container: str, args, container_id: str | None = None,
         start_environ: Mapping[str, str] | None = None) -> None:
    record = {key: getattr(args, key) for key in KEPT if key != "services"}
    record["services"] = given_services(args, environ)
    if start_environ is not None:
        # Not an option: what a later service start resolves the developer's file again with.
        record[ENVIRON] = dict(start_environ)
    if container_id:
        record["container_id"] = container_id
    target = path(environ, container)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record, indent=2) + "\n")


def update(environ: Mapping[str, str], container: str, container_id: str | None = None, **options) -> bool:
    """Change kept options of the running container's record; False when there is no record of it."""
    target = path(environ, container)
    try:
        found = json.loads(target.read_text())
    except (OSError, ValueError):
        return False
    if not isinstance(found, dict) or (container_id and found.get("container_id") not in (None, container_id)):
        return False
    found.update({k: v for k, v in options.items() if k in KEPT})
    target.write_text(json.dumps(found, indent=2) + "\n")
    return True
