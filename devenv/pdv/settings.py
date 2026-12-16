"""The settings pdv gives Penpot's scripts, as PENPOT_DEVENV_* variables.

Penpot's scripts apply each setting only when its variable is set, so a
start without pdv runs as on develop (D43). pdv sets the values below
unless the caller already set the variable, to any value: an empty one
means none. The heap limits come from spike 0.2 (D41, D42), the test
limit from a run of the frontend, common and backend tests, and the
exporter's collector from spike 0.3 (D44). The start script installs
each module's dependencies, so the frontend watch skips its own install
(A4). The watches keep their compile caches unless a dependency changed,
after spike 0.5 (D46, D47).
"""

# Shenandoah gives the exporter's idle heap back a minute after the compile.
EXPORTER_GC = ("-XX:+UseShenandoahGC -XX:+UnlockExperimentalVMOptions "
               "-XX:ShenandoahUncommitDelay=60000 -XX:ShenandoahGuaranteedGCInterval=60000")

DEFAULTS = {
    "PENPOT_DEVENV_FRONTEND_HEAP": "1152m",
    "PENPOT_DEVENV_EXPORTER_HEAP": "1152m",
    "PENPOT_DEVENV_TEST_HEAP": "1536m",
    "PENPOT_DEVENV_EXPORTER_JVM_OPTS": EXPORTER_GC,
    "PENPOT_DEVENV_WATCH_INSTALL": "false",
    "PENPOT_DEVENV_CLEAN_CACHE": "auto",
}


def defaults(environ, given: set[str] = frozenset()) -> list[tuple[str, str]]:
    """The default settings the caller's environment and `given` keys leave unset."""
    return [(k, v) for k, v in DEFAULTS.items() if k not in environ and k not in given]
