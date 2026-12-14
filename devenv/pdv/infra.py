"""The shared infra (postgres, valkey, rustfs, mailer, ldap) and each
workspace's test database on it."""

import os

from .command import PdvError
from .context import Context
from .docker import Docker
from .instance import Instance


def ensure_up(ctx: Context, docker: Docker) -> None:
    """Starts what is missing of the infra and waits until it is healthy.

    A service that exists is never recreated, so the backends connected to
    a running Postgres keep their connections, even when another checkout
    started it. The exception is a service that cannot start again: its
    bind-mounted files are gone (the checkout that started it was removed),
    or the network it was attached to was. It is recreated from this
    checkout.
    """
    wait = ("-d", "--wait", "--wait-timeout", "60")
    stale = stale_services(ctx, docker)
    if stale:
        for reason in sorted(set(stale.values())):
            services = ", ".join(s for s, r in stale.items() if r == reason)
            print(f"recreating {services} of the shared infra: {reason}")
        if not docker.compose(ctx.compose_infra("up", *wait, "--force-recreate", *stale)).ok:
            raise PdvError("the shared infra did not start; see the compose output above")
    if not docker.compose(ctx.compose_infra("up", *wait, "--remove-orphans", "--no-recreate")).ok:
        raise PdvError("the shared infra did not start; see the compose output above")


def stale_services(ctx: Context, docker: Docker) -> dict[str, str]:
    """The infra services that cannot start again, sorted, each with the reason.

    Call it after the shared network exists: a container attached to any
    other network id is stale.
    """
    r = docker.compose(ctx.compose_infra("ps", "-a", "--format", "{{.Service}}\t{{.ID}}"), capture=True)
    network = docker.network_id()
    stale = {}
    for line in sorted(r.stdout.splitlines()):
        service, _, cid = line.partition("\t")
        if not cid:
            continue
        attached = docker.container_network_id(cid)
        if any(not os.path.exists(src) for src in docker.bind_sources(cid)):
            stale[service] = "files it mounts are gone"
        elif attached and attached != network:
            stale[service] = "the network it was attached to is gone"
    return stale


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
