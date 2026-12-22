"""`pdv report`: the checklist for a devenv bug report, with the workspace's names filled in (item 4A.6)."""

import urllib.parse

from ..command import Command, add_ws
from ..devenv_dir import CONTAINER_PENPOT

# The shared infra's Postgres container (compose project penpotdev-infra).
POSTGRES_CONTAINER = "penpotdev-infra-postgres-1"


def arguments(parser):
    add_ws(parser)


def git_line(shell, *args: str) -> str | None:
    r = shell.exec("sudo", "-u", "penpot", "git", "-C", CONTAINER_PENPOT, *args, capture=True)
    return r.stdout.strip() if r.ok and r.stdout.strip() else None


def checklist(name: str, flag: str, container: str, tenant: str, database: str,
              branch: str, commit: str) -> str:
    return f"""\
  1. CODE AND WORKSPACE. The workspace is {name} ({container}), on
     branch {branch} at {commit}. In the checkout the bug ran on:
       git status -sb && git rev-parse HEAD
     and the whole output of:
       pdv status
       pdv svc status{flag}
  2. EXACT STEPS: the file (name and id), new or existing, branched or
     not, which shape type was edited, one editor or several, and what
     "save" meant: autosave, Ctrl+S, page switch, tab close.
  3. THE VISIBLE ERROR: a screenshot of the toast, with its text.
  4. DEVTOOLS CONSOLE at the moment of failure. Saves go over the
     websocket, so the Network tab may show nothing: right-click the
     `ws` connection, open Messages, capture the frames around the
     failure.
  5. BACKEND LOG around the failure:
       pdv svc logs{flag} backend --since 15m
     or, without pdv, the checkout's .devenv/logs/backend.log. Exceptions
     print as E lines with a SUMMARY/DETAIL stacktrace.
  6. WHEN A SAVE SEEMS TO VANISH, or the log looks quiet, the job table:
       pdv jobs{flag}
     or, without pdv:
       docker exec {POSTGRES_CONTAINER} psql -U penpot -d {database} -At -c \\
         "SELECT name, status, to_char(created_at,'HH24:MI:SS') FROM job \\
          WHERE tenant='{tenant}' ORDER BY created_at DESC LIMIT 10"
     A save leaves a process-webhook-event row that reaches completed
     seconds later; a failed row carries its error.
  7. TIMESTAMP with timezone, to match the captures above.
  8. SCOPE: does it also fail on a brand-new file, on other files,
     after `pdv svc restart{flag} backend`?

  Never paste cookies or tokens; screenshots and log excerpts are fine.
"""


def run(ctx, args):
    if ctx.in_container:
        inst, shell = ctx.require_svc(args.ws)
        running = True
    else:
        inst = ctx.instance(ctx.ws(args.ws))
        running = ctx.docker.state(inst.container) == "running"
        shell = ctx.shell_for(inst.container)
    number = inst.name.removeprefix("ws")
    flag = "" if number == "0" else f" --ws {number}"
    from .. import databases
    database = (databases.recorded(inst.source_path) if databases.recorded(inst.source_path) != databases.SHARED
                else urllib.parse.urlparse(ctx.defaults.get("PENPOT_DATABASE_URI", "")).path.lstrip("/")
                or "penpot")
    branch = commit = None
    if running:
        branch = git_line(shell, "rev-parse", "--abbrev-ref", "HEAD")
        commit = git_line(shell, "rev-parse", "--short", "HEAD")
        print(f"[{inst.name}] checklist for a devenv bug report: paste it to the reporter; "
              "items 4, 5 and 6 usually settle it")
    else:
        print(f"[{inst.name}] is not running, so the checklist carries placeholders; "
              f"`pdv ws start{flag}` before the reporter follows it")
    print()
    print(checklist(inst.name, flag, f"penpot-devenv-{inst.name}-main", f"devenv-{inst.name}", database,
                    branch or "<branch>", commit or "<commit>"), end="")
    return 0


COMMAND = Command(
    path=("report",),
    summary="the checklist for a devenv bug report",
    description="Print the checklist for a devenv bug report, with the workspace's container,\n"
                "tenant, database, branch and commit filled in, for the reporter to follow. With the\n"
                "workspace down it still prints, with placeholders. Runs from the host and inside\n"
                "the container.",
    run=run,
    arguments=arguments,
    order=7,
)
