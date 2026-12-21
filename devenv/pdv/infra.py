"""The shared infra (postgres, valkey, rustfs, mailer, ldap) and each
workspace's test database on it."""

import contextlib
import os
import sys
import urllib.parse

from . import tmux
from .command import PdvError
from .context import Context
from .docker import Docker
from .instance import Instance
from .shell import LocalShell, Shell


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
    # Captured: psql's command tag would land on stdout, inside `pdv svc ensure --json`'s output.
    created = docker.exec(postgres, *psql, f'CREATE DATABASE "{inst.test_db}"', env=env, capture=True)
    if not created.ok:
        detail = (created.stderr or created.stdout).strip()
        raise PdvError(f"[{inst.name}] could not create the test database {inst.test_db}"
                       + (f": {detail}" if detail else ""))


# The services that use the shared infra (section 5.4): the infra follows the workspaces running one.
LOCAL_BACKEND = ("backend", "testjvm")


def needed_by(names) -> bool:
    """Whether a start of `names` needs the shared infra; None (no selection) is the plain start's backend."""
    return names is None or any(n in LOCAL_BACKEND for n in names)


def is_up(ctx: Context, docker: Docker) -> bool:
    """Whether the infra's Postgres runs."""
    r = docker.compose(ctx.compose_infra("ps", "-q", "--status", "running", "postgres"), capture=True)
    return bool(r.stdout.strip())


def ensure_for(ctx: Context, inst: Instance, names) -> None:
    """Start the infra, and the workspace's test database, before a service that needs it.

    A workspace started with a deployed backend, or with none, has no infra, nor
    a test database; a later `pdv svc start backend` from the host brings them
    up first, and creates the test database also when another workspace started
    the infra. Inside the container there is no Docker: when Postgres does not
    answer, it says how to do it from the host.
    """
    if not needed_by(names):
        return
    wanted = [n for n in names if n in LOCAL_BACKEND]
    if ctx.in_container:
        shell = LocalShell(ctx.run, ctx.environ)
        ws = inst.name.removeprefix("ws")
        if not postgres_answers(shell):
            print(f"[{inst.name}] note: the shared infra does not answer, and pdv cannot start it from inside "
                  f"the container; run `pdv svc start {' '.join(wanted)} --ws {ws}` on the host",
                  file=sys.stderr)
        elif "testjvm" in wanted and test_database_missing(shell, ctx.environ):
            print(f"[{inst.name}] note: the test database {test_database_name(ctx.environ)} does not exist, and "
                  f"pdv makes it from the host; run `pdv svc start testjvm --ws {ws}` there",
                  file=sys.stderr)
        return
    docker = ctx.docker
    # What it says goes to stderr, so `pdv svc ensure --json` prints JSON alone.
    with contextlib.redirect_stdout(sys.stderr):
        if not is_up(ctx, docker):
            print(f"[{inst.name}] starting the shared infra first, for {', '.join(wanted)}...")
            docker.ensure_network()
            ensure_up(ctx, docker)
        # Also when the infra was up: a workspace started without a backend has no test database yet.
        # Only the test JVM uses it, so a backend alone starts with a warning when it cannot be made.
        try:
            ensure_test_database(ctx, docker, inst)
        except PdvError as e:
            if "testjvm" in wanted:
                raise
            print(f"warning: {e}; the backend starts, and `pdv svc start testjvm` tries again")


# Where the container reaches the infra's Postgres (PENPOT_DATABASE_URI in docker/devenv/defaults.env).
POSTGRES_HOST, POSTGRES_PORT = "postgres", 5432


def test_database_name(environ) -> str | None:
    """Inside the container: the workspace's test database, from the URI its start gave the container.

    Not `Instance.test_db`: inside, the instance is numbered as ws0 whichever workspace it is.
    """
    uri = environ.get("PENPOT_TEST_DATABASE_URI") or ""
    name = urllib.parse.urlparse(uri).path.lstrip("/")
    return name or None


def test_database_missing(shell: Shell, environ) -> bool:
    """Inside the container: True when Postgres says the test database is not there; False when unsure."""
    name = test_database_name(environ)
    if name is None:
        return False
    user = environ.get("PENPOT_DATABASE_USERNAME") or "penpot"
    password = environ.get("PENPOT_DATABASE_PASSWORD") or "penpot"
    r = shell.exec("psql", "-h", POSTGRES_HOST, "-U", user, "-d", "postgres", "-tA", "-c",
                   f"SELECT 1 FROM pg_database WHERE datname = '{name}'",
                   env=[("PGPASSWORD", password)], capture=True)
    return r.ok and r.stdout.strip() != "1"


def postgres_answers(shell: Shell) -> bool:
    """Inside the container: whether the infra's Postgres takes a connection."""
    probe = f"exec 3<>/dev/tcp/{POSTGRES_HOST}/{POSTGRES_PORT}"
    return shell.exec("timeout", "3", "bash", "-c", probe, capture=True).ok


def users(ctx: Context, docker: Docker) -> list[int]:
    """The running workspaces with a local backend, or a test JVM, in their session.

    A running workspace whose session cannot be read, as one still starting, counts as one.
    """
    found = []
    for n in sorted(docker.workspaces(running_only=True)):
        r = docker.exec(ctx.instance(n).container, "sudo", "-EH", "-u", "penpot", "tmux", "list-windows",
                        "-t", tmux.SESSION, "-F", "#{window_name}", capture=True)
        names = set(r.stdout.split("\n")) if r.ok else None
        if names is None or names & set(LOCAL_BACKEND):
            found.append(n)
    return found
