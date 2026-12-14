"""docker/devenv/defaults.env, read the way manage.sh reads it."""

from collections.abc import Mapping
from pathlib import Path

DEFAULTS_FILE = "docker/devenv/defaults.env"


def parse_env_file(text: str) -> dict[str, str]:
    """KEY=VALUE lines; blank lines and lines starting with # are skipped.

    The value is everything after the first `=`, unquoted and unexpanded,
    as manage.sh's `read` and compose's --env-file both take it here.
    """
    values = {}
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key:
            values[key] = value
    return values


def load_defaults(checkout: Path, environ: Mapping[str, str]) -> dict[str, str]:
    """The checkout's defaults, where a variable set in `environ` wins."""
    values = parse_env_file((checkout / DEFAULTS_FILE).read_text())
    return {k: environ.get(k, v) for k, v in values.items()}
