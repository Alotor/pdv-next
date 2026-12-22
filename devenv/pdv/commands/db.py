"""`pdv db`: the databases of the workspaces (4C, D78).

`status` lists the databases on the shared Postgres and who uses them; `reset`
empties a workspace's own database and seeds it again; `drop` removes one no
workspace uses; `verify` opens every file of a workspace's database with its
branch's code; `psql` opens Penpot's `scripts/psql` on it.
"""

import argparse
import json
import sys
from pathlib import Path

from .. import config, confirm, databases, infra, recipes, services
from ..command import Command, PdvError, add_ws
from ..shell import DockerShell

VERIFY_CLJ = f"{recipes.CONTAINER_BIN}/verify.clj"
NREPL_PORT = "6064"
CHECKOUT_MOUNT = "/home/penpot/penpot"
AGENT_JSON = Path(".devenv") / "agent.json"
WITH_BASHRC = 'source "$HOME/.bashrc" >/dev/null 2>&1; exec "$@"'
S3 = 'aws --endpoint-url "$PENPOT_OBJECTS_STORAGE_S3_ENDPOINT" --region "$PENPOT_OBJECTS_STORAGE_S3_REGION" s3'


def _flag(inst) -> str:
    return "" if inst.n == 0 else f" --ws {inst.n}"


def size_text(n: int) -> str:
    for unit in ("B", "kB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n} B"


# --- status

def status_arguments(parser):
    parser.add_argument("--json", action="store_true", help="print the databases as JSON")


def status_rows(ctx) -> list[databases.Database]:
    rows = databases.Server(ctx).databases()
    used = databases.users(ctx)
    for row in rows:
        row.used_by = sorted(used.get(row.name, []), key=lambda w: int(w[2:]) if w[2:].isdigit() else 0)
    return rows


def status_text(rows: list[databases.Database]) -> str:
    head = ("DATABASE", "SIZE", "USED BY", "MADE BY", "MADE AT")
    lines = []
    for r in rows:
        if r.name == databases.SHARED:
            made, at = "(shared)", ""
        elif r.pdvs:
            made, at = (r.meta.get("workspace") or "pdv"), (r.meta.get("created_at") or "")[:16]
        else:
            made, at = "(not pdv's)", ""
        lines.append((r.name, size_text(r.size), ", ".join(r.used_by) or "unused", made, at))
    widths = [max(len(c[i]) for c in [head, *lines]) for i in range(len(head))]
    out = ["  ".join(c.ljust(w) for c, w in zip(cells, widths)).rstrip() for cells in [head, *lines]]
    unused = [r.name for r in rows if r.pdvs and not r.used_by]
    if unused:
        out.append(f"unused: {', '.join(unused)}; `pdv db drop NAME` removes one with its bucket")
    return "\n".join(out)


def status_run(ctx, args):
    rows = status_rows(ctx)
    if args.json:
        print(json.dumps({"databases": [r.as_dict() for r in rows]}, indent=2))
    else:
        print(status_text(rows))
    return 0


# --- reset

def reset_arguments(parser):
    add_ws(parser)
    parser.add_argument("--yes", action="store_true", help="answer yes to the confirmation, as a script must")


def _bucket_shell(ctx, inst=None):
    """A shell with the `aws` client and the object store's settings: a workspace's container."""
    if ctx.in_container:
        from ..shell import LocalShell
        return LocalShell(ctx.run, ctx.environ)
    if inst is not None:
        return DockerShell(ctx.docker, inst.container)
    for n in sorted(ctx.docker.workspaces(running_only=True)):
        return DockerShell(ctx.docker, ctx.instance(n).container)
    return None


def reset_run(ctx, args):
    inst, shell = ctx.require_svc(args.ws)
    db = databases.recorded(inst.source_path)
    if db == databases.SHARED:
        raise PdvError(f"[{inst.name}] uses the shared database, which db reset never empties; "
                       f"`pdv ws start{_flag(inst)} --db own` gives it one of its own", 2)
    others = [w for w in databases.users(ctx).get(db, []) if w != inst.name]
    if others:
        raise PdvError(f"[{inst.name}] {db} is also recorded by {', '.join(others)}; move "
                       f"{'it' if len(others) == 1 else 'them'} to another database first", 2)
    bucket = config.bucket_name(db)
    confirm.ask(f"[{inst.name}] db reset drops {db} and empties the bucket {bucket}; the backend then "
                "makes it again, empty, and the seed runs.", args.yes, nothing="nothing was changed")
    windows = services.windows_by_service(shell) or {}
    running = "backend" in windows
    mode = services.mode_of(windows.get("backend"))
    if running:
        services.stop(shell, ["backend"])
    server = databases.Server(ctx)
    server.query(f"DROP DATABASE IF EXISTS {db} WITH (FORCE)")
    emptied = shell.exec("bash", "-c", f"{S3} rm --recursive --quiet s3://{bucket}", capture=True)
    (inst.source_path / AGENT_JSON).unlink(missing_ok=True)
    note = "" if emptied.ok else f"; the bucket could not be emptied: {(emptied.stderr or '').strip()[:200]}"
    if running:
        infra.ensure_for(ctx, inst, ["backend"])
        services.start(shell, ["backend"], ctx.environ, source=inst.source_path,
                       given={"backend": mode} if mode else {})
        print(f"[{inst.name}] dropped {db} and emptied {bucket}{note}; the backend is starting on it "
              "again, and the seed writes .devenv/agent.json once it answers.")
    else:
        print(f"[{inst.name}] dropped {db} and emptied {bucket}{note}; the backend makes it again when "
              f"it starts (`pdv svc start{_flag(inst)} backend`).")
    return 0


# --- drop

def drop_arguments(parser):
    parser.add_argument("name", metavar="NAME", help="the database, as `pdv db status` names it")
    parser.add_argument("--yes", action="store_true", help="answer yes to the confirmation, as a script must")


def drop_run(ctx, args):
    name = args.name
    if name in ("shared", "own", databases.SHARED):
        raise PdvError(f"db drop takes a database's name, not '{name}'; `pdv db status` lists them", 2)
    problem = config.database_problem(name)
    if problem:
        raise PdvError(f"db drop {name}: {problem}", 2)
    server = databases.Server(ctx)
    if not server.exists(name):
        raise PdvError(f"no database {name} on the shared Postgres; `pdv db status` lists them")
    used = databases.users(ctx).get(name)
    if used:
        raise PdvError(f"{name} is recorded by {', '.join(used)}; move "
                       f"{'it' if len(used) == 1 else 'them'} to another database first "
                       f"(`pdv ws start --ws N --db own`, or shared)", 2)
    if server.meta(name) is None:
        raise PdvError(f"{name} has no devenv_meta table: pdv did not make it, so pdv does not drop it", 2)
    connected = server.connections(name)
    if connected:
        raise PdvError(f"{name} has {connected} open connection{'s' if connected > 1 else ''}; "
                       "stop what uses it first", 2)
    bucket = config.bucket_name(name)
    confirm.ask(f"db drop removes the database {name} and the bucket {bucket}, with everything in them.",
                args.yes, nothing="nothing was changed")
    server.query(f"DROP DATABASE {name}")
    shell = _bucket_shell(ctx)
    if shell is None:
        print(f"dropped {name}; the bucket {bucket} stays: no workspace runs to remove it from "
              "(start any, and run db drop again)")
        return 0
    removed = shell.exec("bash", "-c", f"{S3} rb --force s3://{bucket}", capture=True)
    if removed.ok or "NoSuchBucket" in (removed.stderr or ""):
        print(f"dropped {name} and its bucket {bucket}.")
    else:
        print(f"dropped {name}; the bucket {bucket} could not be removed: {(removed.stderr or '').strip()[:200]}")
    return 0


# --- verify

def verify_arguments(parser):
    add_ws(parser)
    parser.add_argument("--json", action="store_true", help="print one object per file, as JSON")


def parse_verify(output: str) -> list[dict]:
    rows = []
    for line in output.splitlines():
        parts = line.split("\t")
        if parts[0] != "pdv-verify" or len(parts) < 6:
            continue
        rows.append({"id": parts[1], "verdict": parts[2], "project": parts[3], "name": parts[4],
                     "error": parts[5] or None})
    return rows


def verify_run(ctx, args):
    inst, shell = ctx.require_svc(args.ws)
    db = databases.recorded(inst.source_path)
    code = f'(do (load-file "{VERIFY_CLJ}") (pdv.verify/verify))'
    r = shell.exec("sudo", "-EH", "-u", "penpot", f"{recipes.CONTAINER_BIN}/nrepl-eval", NREPL_PORT, code,
                   capture=True)
    if r.returncode == 2:
        raise PdvError(f"[{inst.name}] the backend's nREPL does not answer; "
                       f"`pdv svc ensure{_flag(inst)} backend` starts the backend")
    rows = parse_verify(r.stdout)
    if r.returncode != 0 and not rows:
        raise PdvError(f"[{inst.name}] db verify failed in the backend: {(r.stdout + r.stderr).strip()[-400:]}")
    failed = [row for row in rows if row["verdict"] != "passed"]
    if args.json:
        print(json.dumps({"workspace": inst.name, "database": db, "files": rows}, indent=2))
    else:
        print(f"[{inst.name}] {len(rows)} file{'s' if len(rows) != 1 else ''} of {db}, opened read-only "
              "with this branch's code")
        for row in rows:
            line = f"  {row['verdict']:<6}  {row['project']} / {row['name']}  {row['id']}"
            print(line + (f"\n          {row['error']}" if row["error"] else ""))
        if failed:
            print(f"[{inst.name}] {len(failed)} failed")
    return 3 if failed else 0


# --- psql

def psql_arguments(parser):
    add_ws(parser)
    parser.add_argument("words", nargs=argparse.REMAINDER, metavar="ARGS",
                        help="more arguments for psql, as `-c 'select 1'`")


def psql_run(ctx, args):
    words = args.words[1:] if args.words[:1] == ["--"] else args.words
    if ctx.in_container:
        inst = ctx.container_instance()
        db = databases.recorded(inst.source_path)
        return ctx.run(["scripts/psql", "--db", db, *words], cwd=Path(CHECKOUT_MOUNT)).returncode
    n = ctx.ws(args.ws)
    inst = ctx.instance(n)
    if ctx.docker.state(inst.container) != "running":
        raise PdvError(f"[{inst.name}] is not running; start it with `pdv ws start{_flag(inst)}`")
    db = databases.recorded(inst.source_path)
    terminal = sys.stdin.isatty() and sys.stdout.isatty()
    return ctx.docker.exec(inst.container, "bash", "-c", WITH_BASHRC, "pdv", "scripts/psql", "--db", db, *words,
                           user="penpot", workdir=CHECKOUT_MOUNT, tty=terminal,
                           interactive=not terminal).returncode


COMMANDS = [
    Command(path=("db", "status"), summary="the databases on the shared Postgres, and who uses each",
            description="List the databases on the shared Postgres, Penpot's test databases left out:\n"
                        "each one's size, the workspaces that record it (running or not), and whether pdv\n"
                        "made it, by which workspace and when. The ones pdv made that no workspace uses\n"
                        "are named at the end: only `pdv db drop` removes them.",
            run=status_run, arguments=status_arguments, order=1),
    Command(path=("db", "reset"), summary="empty the workspace's own database and seed it again",
            description="Drop the workspace's own database and empty its bucket, after you confirm (--yes\n"
                        "for a script), then start the backend again if it ran: it makes the database\n"
                        "afresh and the seed writes a new .devenv/agent.json. Refuses the shared database\n"
                        "and one another workspace records.",
            run=reset_run, arguments=reset_arguments, order=2),
    Command(path=("db", "drop"), summary="remove a database no workspace uses, and its bucket",
            description="Remove a database and its bucket, after you confirm (--yes for a script).\n"
                        "Refuses penpot, a database any workspace records, one with open connections, and\n"
                        "one pdv did not make (no devenv_meta table).",
            run=drop_run, arguments=drop_arguments, order=3),
    Command(path=("db", "verify"), summary="open every file of the workspace's database with its code",
            description="Open every file of the database the workspace's backend runs on, read-only, with\n"
                        "the branch's code, and check it against the file schema: one line per file,\n"
                        "with what failed. Nothing is written, so a second run tests the same files.\n"
                        "Exits 3 when a file fails. Needs the backend running.",
            run=verify_run, arguments=verify_arguments, order=4),
    Command(path=("db", "psql"), summary="Penpot's scripts/psql on the workspace's database",
            description="Run Penpot's scripts/psql in the workspace's container on the database the\n"
                        "workspace uses; ARGS go to psql, as `pdv db psql -- -c 'select 1'`.",
            run=psql_run, arguments=psql_arguments, order=5),
]
