"""The heap limits pdv gives the devenv's JVMs.

Penpot's scripts cap a JVM only when its variable is set, so a start
without pdv runs unlimited. pdv sets the values below unless the caller
already set the variable, to any value: an empty one means no limit.
The JVM values come from spike 0.2's trial (D41, D42); the test value
passed the frontend, common and backend tests (`scripts/ci --test`).
"""

DEFAULTS = {
    "PENPOT_DEVENV_FRONTEND_HEAP": "1152m",
    "PENPOT_DEVENV_EXPORTER_HEAP": "1152m",
    "PENPOT_DEVENV_TEST_HEAP": "1536m",
}


def defaults(environ, given: set[str] = frozenset()) -> list[tuple[str, str]]:
    """The default limits the caller's environment and `given` keys leave unset."""
    return [(k, v) for k, v in DEFAULTS.items() if k not in environ and k not in given]
