"""Readiness probes for `pdv svc ensure` / `status` (first cut: backend)."""

from .docker import Docker

# Inside the container the backend listens on 6060 (defaults.env / nginx).
BACKEND_READYZ = "http://127.0.0.1:6060/readyz"


def backend_ready(docker: Docker, container: str) -> bool:
    """True when the local backend answers /readyz with success."""
    return docker.exec(
        container,
        "curl", "--fail", "--silent", "--max-time", "2", "--output", "/dev/null",
        BACKEND_READYZ,
        capture=True,
    ).ok
