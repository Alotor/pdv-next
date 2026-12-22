"""Instance(n): the names, ports, paths and database numbers of workspace wsN.

Pure: everything is computed from n, the ws0 values of defaults.env, the
checkout and the workspaces directory.
"""

from collections.abc import Mapping
from dataclasses import dataclass, fields
from pathlib import Path

PORT_STRIDE = 10000
PORT_MAX = 65535
# ws0's host port for the backend's nREPL; docker-compose.nrepl.yml has the same default.
NREPL_BASE = 6064
# wsN's port for browse's relay, the same inside the container and on the host's
# loopback (D72): browse's fallback ports 19990-19997, which its extension finds by
# itself and a pairing link can carry. Not offset by PORT_STRIDE: those ports are browse's.
BROWSE_BASE = 19990
# ws0's host port for the `browser` service's debugging port, the same inside (D75);
# offset by PORT_STRIDE. Not 9222: on the host that is the developer's own Chrome.
BROWSER_BASE = 9223
# Where Chrome itself listens in the container, on loopback: Penpot's Playwright entry.
BROWSER_INNER_PORT = 9222


@dataclass(frozen=True)
class Ports:
    """Published host ports; ws0's are the bases in defaults.env."""

    public_https: int
    public_http: int
    mcp: int
    mcp_repl: int
    serena: int
    serena_dashboard: int
    opencode: int
    opencode_service: int
    mdts: int
    storybook: int

    def offset(self, n: int) -> "Ports":
        return Ports(**{f.name: getattr(self, f.name) + n * PORT_STRIDE for f in fields(self)})

    def highest(self) -> int:
        return max(getattr(self, f.name) for f in fields(self))


# The defaults.env variable that holds each port, in manage.sh's order.
PORT_VARS = {
    "public_https": "PENPOT_PUBLIC_HTTPS_PORT",
    "public_http": "PENPOT_PUBLIC_HTTP_PORT",
    "mcp": "PENPOT_MCP_SERVER_PORT",
    "mcp_repl": "PENPOT_MCP_REPL_PORT",
    "storybook": "PENPOT_STORYBOOK_PORT",
    "serena": "SERENA_EXTERNAL_PORT",
    "opencode": "OPENCODE_EXTERNAL_PORT",
    "opencode_service": "OPENCODE_SERVICE_EXTERNAL_PORT",
    "mdts": "MDTS_EXTERNAL_PORT",
    "serena_dashboard": "SERENA_DASHBOARD_EXTERNAL_PORT",
}


class InvalidWorkspace(ValueError):
    pass


def bases_from_defaults(defaults: Mapping[str, str]) -> Ports:
    missing = [v for v in PORT_VARS.values() if v not in defaults]
    if missing:
        raise KeyError(f"defaults.env has no {', '.join(missing)}")
    return Ports(**{name: int(defaults[var]) for name, var in PORT_VARS.items()})


def max_index(bases: Ports) -> int:
    """The highest n whose ports all fit in 16 bits."""
    return (PORT_MAX - bases.highest()) // PORT_STRIDE


def parse_ws(raw: str | int, bases: Ports) -> int:
    """A workspace number from --ws, checked against the port range."""
    text = str(raw)
    if not text.isdigit():
        raise InvalidWorkspace(f"invalid --ws value: '{text}' (expected a number, e.g. --ws 0, --ws 1)")
    n, top = int(text), max_index(bases)
    if n > top:
        raise InvalidWorkspace(
            f"invalid --ws value: '{text}' (the highest is --ws {top}; "
            f"higher numbers would overflow the 16-bit TCP port range)")
    return n


@dataclass(frozen=True)
class Instance:
    n: int
    bases: Ports
    checkout: Path
    workspaces_dir: Path

    def __post_init__(self):
        parse_ws(self.n, self.bases)

    @property
    def name(self) -> str:
        return f"ws{self.n}"

    @property
    def project(self) -> str:
        return f"penpotdev-{self.name}"

    @property
    def container(self) -> str:
        return f"penpot-devenv-{self.name}-main"

    @property
    def user_data_volume(self) -> str:
        return f"penpotdev_{self.name}_user_data"

    @property
    def ports(self) -> Ports:
        return self.bases.offset(self.n)

    @property
    def nrepl_port(self) -> int:
        return NREPL_BASE + self.n * PORT_STRIDE

    @property
    def browse_port(self) -> int:
        return BROWSE_BASE + self.n

    @property
    def browser_port(self) -> int:
        return BROWSER_BASE + self.n * PORT_STRIDE

    @property
    def source_path(self) -> Path:
        """The checkout mounted into the container: ws0's own, or wsN's copy."""
        return self.checkout if self.n == 0 else self.workspaces_dir / self.name

    @property
    def public_uri(self) -> str:
        return f"https://localhost:{self.ports.public_https}"

    @property
    def redis_db(self) -> int:
        return self.n

    @property
    def test_db(self) -> str:
        return "penpot_test" if self.n == 0 else f"penpot_test_{self.name}"

    @property
    def test_redis_db(self) -> int:
        """Test databases start after the ones every runtime backend can take."""
        return max_index(self.bases) + 1 + self.n

    @property
    def tenant(self) -> str:
        return f"devenv-{self.name}"

    def urls(self) -> list[tuple[str, str]]:
        """What a developer opens, as (label, URL)."""
        p = self.ports
        return [
            ("Penpot UI", self.public_uri),
            ("Penpot UI", f"http://localhost:{p.public_http}"),
            ("MCP stream", f"http://localhost:{p.mcp}/mcp"),
            ("OpenCode Server", f"http://localhost:{p.opencode}"),
            ("Serena MCP", f"http://localhost:{p.serena}"),
            ("Serena dashboard", f"http://localhost:{p.serena_dashboard}"),
        ]

    def env_overrides(self, bind: str | None = None) -> list[tuple[str, str]]:
        """The per-instance compose variables, which win over defaults.env.

        When `bind` is set (and not 0.0.0.0), public ports are published on that
        address. OpenCode ports stay loopback-only in the compose file itself.
        """
        p = self.ports

        def host(port: int) -> str:
            if bind and bind != "0.0.0.0":
                return f"{bind}:{port}"
            return str(port)

        return [
            ("PENPOT_MAIN_CONTAINER_NAME", self.container),
            ("PENPOT_USER_DATA_VOLUME", self.user_data_volume),
            ("PENPOT_PUBLIC_URI", self.public_uri),
            ("PENPOT_REDIS_URI", f"redis://valkey/{self.redis_db}"),
            ("PENPOT_TEST_DATABASE_URI", f"postgresql://postgres/{self.test_db}"),
            ("PENPOT_TEST_REDIS_URI", f"redis://valkey/{self.test_redis_db}"),
            ("PENPOT_PUBLIC_HTTPS_PORT", host(p.public_https)),
            ("PENPOT_PUBLIC_HTTP_PORT", host(p.public_http)),
            ("PENPOT_MCP_SERVER_PORT", host(p.mcp)),
            ("PENPOT_MCP_REPL_PORT", host(p.mcp_repl)),
            ("PENPOT_STORYBOOK_PORT", host(p.storybook)),
            ("SERENA_EXTERNAL_PORT", host(p.serena)),
            ("OPENCODE_EXTERNAL_PORT", str(p.opencode)),
            ("OPENCODE_SERVICE_EXTERNAL_PORT", str(p.opencode_service)),
            ("MDTS_EXTERNAL_PORT", host(p.mdts)),
            ("SERENA_DASHBOARD_EXTERNAL_PORT", host(p.serena_dashboard)),
            ("SHADOW_SERVER_URL", f"wss://localhost:{p.public_https}"),
            ("PENPOT_TENANT", self.tenant),
        ]


@dataclass(frozen=True)
class ContainerInstance(Instance):
    """The workspace pdv runs inside: the checkout at its mount, the ports unshifted, its own name.

    Paths and ports are ws0's, since inside the container they are the same for
    every workspace; only the name, read from config.env, says which one it is.
    """
    label: str = "ws0"

    @property
    def name(self) -> str:
        return self.label

    @property
    def ports(self) -> Ports:
        return self.bases.offset(0)

    @property
    def source_path(self) -> Path:
        return self.checkout
