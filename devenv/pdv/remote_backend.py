"""Point the workspace nginx at a deployed backend (section 5.15 / spike 0.15).

Until the image fills a template from PENPOT_DEVENV_*, pdv rewrites the
running container's nginx.conf: backend and exporter proxy_pass targets
become the remote URI, with Host and TLS server name set. Local-only
routes (MCP, mailpit, /internal/assets, …) are left alone.
"""

import re
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from .command import PdvError
from .docker import Docker

NGINX_CONF = "/etc/nginx/nginx.conf"
CANDIDATE = "/tmp/pdv-nginx-remote.conf"

# Local backend (6060) and exporter (6061) upstreams that go remote.
_LOCAL_PASS = re.compile(r"proxy_pass http://127\.0\.0\.1:606[01]([^;]*);")


def normalize_uri(raw: str) -> str:
    """A remote origin with scheme and host, no trailing slash."""
    text = raw.strip().rstrip("/")
    if not text:
        raise PdvError("--backend-uri is empty; pass an https origin, e.g. https://hourly.penpot.dev", 2)
    parsed = urlparse(text)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.path not in ("", "/"):
        raise PdvError(f"--backend-uri must be an origin like https://hourly.penpot.dev, got '{raw}'", 2)
    return f"{parsed.scheme}://{parsed.netloc}"


def rewrite_nginx(text: str, uri: str) -> str:
    """Replace local backend/exporter proxy_pass lines with `uri`."""
    host = urlparse(uri).netloc
    headers = (
        f"proxy_set_header Host {host};\n"
        f"            proxy_ssl_server_name on;\n"
        f"            proxy_ssl_name {host};\n"
        f"            "
    )

    def repl(match: re.Match) -> str:
        # Keep any path suffix from the local proxy_pass (e.g. /api, /assets).
        return f"{headers}proxy_pass {uri}{match.group(1)};"

    out, n = _LOCAL_PASS.subn(repl, text)
    if n == 0:
        raise PdvError("nginx.conf has no local backend proxy_pass lines to rewrite; "
                       "is this an unexpected devenv image?")
    return out


def apply(docker: Docker, container: str, uri: str) -> None:
    """Rewrite nginx in the container and reload it (select-worktree style)."""
    uri = normalize_uri(uri)
    current = docker.exec(container, "cat", NGINX_CONF, capture=True)
    if not current.ok:
        raise PdvError(f"could not read {NGINX_CONF} in {container}")
    rewritten = rewrite_nginx(current.stdout, uri)
    with tempfile.NamedTemporaryFile("w", suffix=".nginx.conf", delete=False) as tmp:
        tmp.write(rewritten)
        host_path = Path(tmp.name)
    try:
        if not docker.cp(host_path, f"{container}:{CANDIDATE}").ok:
            raise PdvError(f"could not copy the nginx candidate into {container}")
    finally:
        host_path.unlink(missing_ok=True)

    test = docker.exec(container, "sudo", "nginx", "-t", "-c", CANDIDATE, capture=True)
    if not test.ok:
        raise PdvError(f"rewritten nginx config failed nginx -t:\n{test.stderr or test.stdout}")
    if not docker.exec(container, "sudo", "cp", CANDIDATE, NGINX_CONF, capture=True).ok:
        raise PdvError("could not install the rewritten nginx.conf")
    if not docker.exec(container, "sudo", "nginx", "-s", "reload", capture=True).ok:
        raise PdvError("nginx -s reload failed after installing the remote backend config")
