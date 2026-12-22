"""`pdv jobs`: the newest rows of the job table for the workspace's tenant (item 4A.5)."""

import json
from datetime import datetime

from .. import config, config_env
from ..command import Command, PdvError, add_ws

DEFAULT_COUNT = 15
# Run in the container, which has psql and the backend's database variables; the tenant goes into the
# query there, from the container's own PENPOT_TENANT.
_PSQL = ('sql="${1//__TENANT__/$PENPOT_TENANT}"; '
         'PGPASSWORD="$PENPOT_DATABASE_PASSWORD" exec psql -h postgres -U "$PENPOT_DATABASE_USERNAME" '
         '-d "${2:-${PENPOT_DATABASE_URI##*/}}" -XAtq -v ON_ERROR_STOP=1 -c "$sql"')


def query(count: int) -> str:
    return f"""
SELECT json_build_object(
  'database', current_database(), 'tenant', '__TENANT__',
  'jobs', coalesce((SELECT json_agg(j ORDER BY j.created_at DESC) FROM (
      SELECT created_at, name, queue, status, retry_num AS retries, label, error
      FROM job WHERE tenant = '__TENANT__' ORDER BY created_at DESC LIMIT {count}) j), '[]'::json))"""


def arguments(parser):
    add_ws(parser)
    parser.add_argument("count", nargs="?", type=int, default=DEFAULT_COUNT,
                        help=f"how many rows, newest first (default {DEFAULT_COUNT})")
    parser.add_argument("--json", action="store_true", help="print the rows as JSON")


def at(stamp: str) -> str:
    try:
        return datetime.fromisoformat(stamp).astimezone().strftime("%H:%M:%S")
    except (TypeError, ValueError):
        return str(stamp)


def error_text(error, width: int = 60) -> str:
    if error in (None, "", {}):
        return ""
    text = error if isinstance(error, str) else json.dumps(error, separators=(",", ":"))
    return text if len(text) <= width else text[:width - 1] + "…"


def table(rows: list[dict]) -> str:
    head = ("AT", "NAME", "STATUS", "RETRIES", "ERROR")
    lines = [(at(r.get("created_at")), str(r.get("name", "")), str(r.get("status", "")),
              str(r.get("retries", "")), error_text(r.get("error"))) for r in rows]
    widths = [max(len(c[i]) for c in [head, *lines]) for i in range(len(head))]
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(cells, widths)).rstrip() for cells in [head, *lines])


def run(ctx, args):
    if args.count < 1:
        raise PdvError("the count is a number of rows, 1 or more", 2)
    inst, shell = ctx.require_svc(args.ws)
    try:
        settings = dict(config_env.parse(config_env.path_for(inst.source_path).read_text()))
    except OSError:
        settings = {}
    remote = settings.get(config_env.BACKEND_URI_KEY)
    if remote:
        raise PdvError(f"[{inst.name}] runs against the deployed backend {remote}; its jobs are in that "
                       "backend's database, which pdv does not reach")
    # A database of the workspace's own is in config.env, not in the container's environment (D78).
    own = settings.get(config.DATABASE_KEY)
    r = shell.exec("bash", "-c", _PSQL, "pdv-jobs", query(args.count), *([own] if own else []), capture=True)
    if not r.ok:
        detail = (r.stderr or r.stdout).strip()
        if 'relation "job" does not exist' in detail:
            raise PdvError(f"[{inst.name}] its database has no job table: the branch predates it, or the "
                           "backend has not migrated yet")
        if "could not translate host name" in detail or "Connection refused" in detail:
            raise PdvError(f"[{inst.name}] the shared infra's Postgres does not answer; "
                           f"`pdv svc ensure backend` starts it")
        raise PdvError(f"[{inst.name}] the query failed" + (f": {detail}" if detail else ""))
    try:
        found = json.loads(r.stdout)
    except ValueError:
        raise PdvError(f"[{inst.name}] psql gave no rows to read: {r.stdout.strip()[:200]}")
    if args.json:
        print(json.dumps({"workspace": inst.name, **found}, indent=2))
        return 0
    rows = found.get("jobs") or []
    print(f"[{inst.name}] jobs for {found.get('tenant')} in {found.get('database')}, newest first "
          f"(last {args.count})")
    print(table(rows) if rows else "no jobs yet")
    return 0


COMMAND = Command(
    path=("jobs",),
    summary="the workspace's newest background jobs",
    description="Print the newest rows of the job table for the workspace's tenant: when each was\n"
                "created, its name, status, retries and error. A save leaves a\n"
                "process-webhook-event row that reaches completed seconds later; a failed job\n"
                "carries its error. Runs from the host and inside the container.\n\n"
                "  pdv jobs\n"
                "  pdv jobs 40 --ws 2 --json",
    run=run,
    arguments=arguments,
    order=6,
)
