"""Clear compile caches inside the container for `pdv svc restart --clean`."""

from . import devenv_dir
from .command import PdvError
from .docker import Docker

# Which named services trigger which clear steps (section 5.10).
_FRONTEND_SHADOW = frozenset({"frontend", "storybook", "frontend-tests"})
_FRONTEND_WASM = frozenset({"frontend", "wasm"})
_EXPORTER = frozenset({"exporter"})


def clear_for(docker: Docker, container: str, names: list[str]) -> list[str]:
    """Run the cache clears needed by `names`. Returns labels of what was cleared."""
    wanted = set(names)
    done: list[str] = []
    repo = devenv_dir.CONTAINER_PENPOT

    if wanted & _FRONTEND_SHADOW:
        r = docker.exec(
            container, "sudo", "-EH", "-u", "penpot", "bash", "-c",
            f'cd "{repo}/frontend" && rm -rf .shadow-cljs',
            capture=True,
        )
        if not r.ok:
            raise PdvError(
                f"could not clear frontend/.shadow-cljs: {(r.stderr or r.stdout).strip()}", 1)
        done.append("frontend/.shadow-cljs")

    if wanted & _FRONTEND_WASM:
        # Same entry as frontend's clear:wasm (render-wasm/clean frontend).
        r = docker.exec(
            container, "sudo", "-EH", "-u", "penpot", "bash", "-c",
            f'cd "{repo}/render-wasm" && ./clean frontend',
            capture=True,
        )
        if not r.ok:
            raise PdvError(
                f"could not clear render-wasm: {(r.stderr or r.stdout).strip()}", 1)
        done.append("render-wasm (frontend)")

    if wanted & _EXPORTER:
        r = docker.exec(
            container, "sudo", "-EH", "-u", "penpot", "bash", "-c",
            f'cd "{repo}/exporter" && rm -rf .shadow-cljs target',
            capture=True,
        )
        if not r.ok:
            raise PdvError(
                f"could not clear exporter caches: {(r.stderr or r.stdout).strip()}", 1)
        done.append("exporter/.shadow-cljs+target")

    return done
