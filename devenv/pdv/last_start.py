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
        "opencode_config": None, "workdir": None, "gpu": False, "env": []}
# The options that select services: kept or given together, never mixed.
SELECTION = ("services", "profile", "with_services", "without_services")
FLAGS = {"with_services": "--with", "without_services": "--without"}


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
        getattr(args, key, None) is not None for key in SELECTION[1:])


def load(environ: Mapping[str, str], container: str) -> dict:
    try:
        found = json.loads(path(environ, container).read_text())
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in found.items() if k in KEPT} if isinstance(found, dict) else {}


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
            else:
                reused.append(flag if kept[key] is True else f"{flag} {kept[key]}")
    return reused


def save(environ: Mapping[str, str], container: str, args) -> None:
    record = {key: getattr(args, key) for key in KEPT if key != "services"}
    record["services"] = given_services(args, environ)
    target = path(environ, container)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record, indent=2) + "\n")
