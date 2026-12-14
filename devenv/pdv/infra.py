"""The shared infra (postgres, valkey, rustfs, mailer, ldap) and each
workspace's test database on it."""

from .command import PdvError
from .context import Context
from .docker import Docker
from .instance import Instance


def ensure_up(ctx: Context, docker: Docker) -> None:
    """Starts the infra and waits until the services with a health check are healthy."""
    r = docker.compose(ctx.compose_infra("up", "-d", "--wait", "--wait-timeout", "60", "--remove-orphans"))
    if not r.ok:
        raise PdvError("the shared infra did not start; see the compose output above")


def down(ctx: Context, docker: Docker) -> None:
    docker.compose(ctx.compose_infra("down", "-t", "2"))


def ensure_test_database(ctx: Context, docker: Docker, inst: Instance) -> None:
    """Creates the workspace's backend-test database when it does not exist."""
    r = docker.compose(ctx.compose_infra("ps", "-q", "postgres"), capture=True)
    postgres = r.stdout.strip()
    if not postgres:
        raise PdvError(f"[{inst.name}] the postgres container was not found; is the shared infra up?")
    user = ctx.defaults.get("PENPOT_DATABASE_USERNAME", "penpot")
    password = ctx.defaults.get("PENPOT_DATABASE_PASSWORD", "penpot")
    psql = ("psql", "-h", "127.0.0.1", "-U", user, "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-tA", "-c")
    env = [("PGPASSWORD", password)]
    exists = docker.exec(postgres, *psql, f"SELECT 1 FROM pg_database WHERE datname = '{inst.test_db}'",
                         env=env, capture=True)
    if exists.stdout.strip() == "1":
        return
    print(f"[{inst.name}] creating test database {inst.test_db} ...")
    if not docker.exec(postgres, *psql, f'CREATE DATABASE "{inst.test_db}"', env=env).ok:
        raise PdvError(f"[{inst.name}] could not create the test database {inst.test_db}")
