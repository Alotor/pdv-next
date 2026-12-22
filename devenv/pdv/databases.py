"""The databases on the shared Postgres, for `pdv db` (4C, D78).

pdv reaches the server from either side: on the host through the infra's
Postgres container, inside a workspace's container through the `postgres`
host its backend uses. A database is pdv's when it has a `devenv_meta` table,
which `db-ensure` writes when it makes one; a workspace records the database it
uses in its `config.env`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from . import config, config_env, workspaces
from .command import PdvError

# Penpot's and Postgres's own, never a workspace's: left out of `db status`.
HIDDEN_PREFIXES = ("penpot_test",)
HIDDEN = frozenset({"postgres", "template0", "template1", "penpot_nexus"})
SHARED = "penpot"


@dataclass
class Database:
    name: str
    size: int  # bytes
    meta: dict | None = None  # devenv_meta's rows, None when the database is not pdv's
    used_by: list[str] = field(default_factory=list)

    @property
    def pdvs(self) -> bool:
        return self.meta is not None

    def as_dict(self) -> dict:
        return {"name": self.name, "size": self.size, "pdv": self.pdvs, "used_by": self.used_by,
                "created_by": (self.meta or {}).get("workspace") or None,
                "created_at": (self.meta or {}).get("created_at"),
                "seeded_at": (self.meta or {}).get("seeded_at"),
                "bucket": config.bucket_name(self.name) if self.name != SHARED else SHARED}


class Server:
    """psql on the shared Postgres, from the host or from inside a workspace's container."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.user = ctx.environ.get("PENPOT_DATABASE_USERNAME") or ctx.defaults.get(
            "PENPOT_DATABASE_USERNAME", "penpot")
        self.password = ctx.environ.get("PENPOT_DATABASE_PASSWORD") or ctx.defaults.get(
            "PENPOT_DATABASE_PASSWORD", "penpot")
        self._container: str | None = None

    def _postgres(self) -> str:
        if self._container is None:
            r = self.ctx.docker.compose(self.ctx.compose_infra("ps", "-q", "--status", "running", "postgres"),
                                        capture=True)
            self._container = r.stdout.strip().splitlines()[0] if r.ok and r.stdout.strip() else ""
        if not self._container:
            raise PdvError("the shared infra's Postgres is not running; `pdv svc ensure backend` starts it")
        return self._container

    def run(self, sql: str, database: str = "postgres"):
        argv = ("psql", "-U", self.user, "-d", database, "-XAtq", "-v", "ON_ERROR_STOP=1", "-c", sql)
        env = [("PGPASSWORD", self.password)]
        if self.ctx.in_container:
            from .infra import POSTGRES_HOST
            return self.ctx.run(["psql", "-h", POSTGRES_HOST, *argv[1:]], capture=True,
                                env={**self.ctx.environ, **dict(env)})
        return self.ctx.docker.exec(self._postgres(), argv[0], "-h", "127.0.0.1", *argv[1:], env=env,
                                    capture=True)

    def query(self, sql: str, database: str = "postgres") -> str:
        r = self.run(sql, database)
        if not r.ok:
            raise PdvError(f"Postgres refused `{sql.split()[0]} …` on {database}: "
                           f"{(r.stderr or r.stdout).strip()[:300]}")
        return r.stdout.strip()

    def exists(self, name: str) -> bool:
        return self.query(f"SELECT 1 FROM pg_database WHERE datname = '{name}'") == "1"

    def meta(self, name: str) -> dict | None:
        if self.query("SELECT to_regclass('public.devenv_meta') IS NOT NULL", name) != "t":
            return None
        found = self.query("SELECT coalesce(json_object_agg(key, value), '{}') FROM devenv_meta", name)
        return json.loads(found or "{}")

    def connections(self, name: str) -> int:
        return int(self.query("SELECT count(*) FROM pg_stat_activity "
                              f"WHERE datname = '{name}' AND pid <> pg_backend_pid()") or 0)

    def databases(self) -> list[Database]:
        rows = self.query("SELECT datname, pg_database_size(datname) FROM pg_database "
                          "WHERE NOT datistemplate ORDER BY datname")
        out = []
        for line in rows.splitlines():
            name, _, size = line.partition("|")
            if name in HIDDEN or name.startswith(HIDDEN_PREFIXES):
                continue
            out.append(Database(name, int(size or 0), None if name == SHARED else self.meta(name)))
        return out


def recorded(source: Path) -> str:
    """The database a checkout's last start recorded: its own, or `penpot` for the shared one."""
    try:
        pairs = dict(config_env.parse(config_env.path_for(source).read_text(encoding="utf-8")))
    except OSError:
        return SHARED
    return pairs.get(config.DATABASE_KEY) or SHARED


def users(ctx) -> dict[str, list[str]]:
    """Which workspaces record each database, running or not (from inside the container: its own)."""
    found: dict[str, list[str]] = {}
    if ctx.in_container:
        inst = ctx.container_instance()
        found.setdefault(recorded(inst.source_path), []).append(inst.name)
        return found
    numbers = [0] + [n for n in workspaces.slots(ctx.workspaces_dir) if n]
    for n in numbers:
        inst = ctx.instance(n)
        if not (config_env.path_for(inst.source_path)).is_file():
            continue
        found.setdefault(recorded(inst.source_path), []).append(inst.name)
    return found
