"""`pdv agent`: a coding agent on the host, wired to a workspace's MCP servers."""

import argparse
import shutil
from pathlib import Path

from .. import agents, config_js, confirm, refresh, services, skill, slots
from ..agents import MERGE_SCRIPT
from ..cli import hint
from ..command import Command, PdvError
from ..shell import DockerShell
from . import ws_start
from .ws_exec import CHECKOUT_MOUNT, strip_separator

# The profile a workspace started for an agent gets, unless --profile names another (section 5.8).
AGENT_PROFILE = "agent"
# The options pdv agent takes right after the client too: those with a value, then the switches.
_VALUED = ("--ws", "--bin", "--profile")
_SWITCHES = ("--yes",)

# client: (executable, the file it reads, relative to the workspace)
CLIENTS = {
    "claude": ("claude", ".devenv/mcp/claude-code.json"),
    "opencode": ("opencode", ".devenv/mcp/opencode.json"),
    "vscode": ("code", ".vscode/mcp.json"),
    "codex": ("codex", ".devenv/templates/codex.toml"),
}


def arguments(parser):
    parser.add_argument("--ws", metavar="N",
                        help="the workspace; `new` takes a slot never used. A workspace that is down is "
                             "started first, after you confirm. Default: the copy pdv runs from, or 0")
    parser.add_argument("--profile", metavar="NAME",
                        help="the profile a workspace started for the agent gets (default: "
                             f"[agents] default_profile in config.toml, else {AGENT_PROFILE})")
    parser.add_argument("--db", metavar="shared|own|NAME",
                        help="the database a workspace this command starts uses (see `pdv ws start --db`)")
    parser.add_argument("--branch", metavar="REF",
                        help="the branch a new copy this command makes starts on (see `pdv ws start --branch`)")
    parser.add_argument("--yes", action="store_true",
                        help="answer yes to the confirmation before a start, as a script must")
    parser.add_argument("--bin", metavar="EXE", help="run EXE in place of the client's own executable")
    # One remainder for the client and its arguments, so a `--` among them reaches the client
    # on every Python version.
    parser.add_argument("words", nargs=argparse.REMAINDER, metavar="CLIENT [ARGS...]",
                        help=f"the client, one of {', '.join(CLIENTS)}; what follows goes to it")


def client_and_args(args) -> tuple[str, list[str]]:
    """The client, and its arguments once pdv's own options given right after it are taken."""
    words = strip_separator(list(args.words))
    if not words:
        raise PdvError(f"agent needs a client: one of {', '.join(CLIENTS)}", 2)
    client, rest = words[0], words[1:]
    if client not in CLIENTS:
        raise PdvError(f"unknown client '{client}' (one of {', '.join(CLIENTS)}){hint(client, list(CLIENTS))}", 2)
    while rest:
        word = rest[0]
        if word in _SWITCHES:
            setattr(args, word[2:], True)
            rest = rest[1:]
            continue
        key, eq, value = word.partition("=")
        if key not in _VALUED:
            break
        if not eq:
            if len(rest) < 2:
                raise PdvError(f"{key} needs a value", 2)
            value, rest = rest[1], rest[2:]
        else:
            rest = rest[1:]
        setattr(args, key[2:], value)
    return client, strip_separator(rest)


def codex_overrides(ctx, workspace: Path, env) -> list[str]:
    """Codex's MCP servers as `-c` options, built from the committed templates; nothing is written."""
    r = ctx.run(["python3", MERGE_SCRIPT, "--format", "codex-args",
                 ".devenv/shared/codex.toml", ".devenv/templates/codex.toml"],
                env=env, cwd=workspace, capture=True)
    assignments = [line for line in r.stdout.splitlines() if line.strip()] if r.ok else []
    if not assignments:
        raise PdvError("could not build Codex's MCP options from .devenv/{shared,templates}/codex.toml")
    return [opt for a in assignments for opt in ("-c", a)]


def ensure_servers(ctx, inst, workspace: Path) -> None:
    """Start the services behind the MCP servers when they are not ready, and wait for them."""
    shell = DockerShell(ctx.docker, inst.container)
    rows = {row.name: row.state for row in services.status_rows(shell, source=workspace) or []}
    missing = [name for name in agents.SERVICES if rows.get(name) != "ready"]
    if not missing:
        return
    print(f"[{inst.name}] starting {', '.join(missing)} for the agent's MCP servers...", flush=True)
    refresh.before_start(ctx, inst, shell, missing)
    for result in services.ensure(shell, missing, ctx.environ, source=workspace):
        if result.state != "ready":
            raise PdvError(f"[{inst.name}] {result.name} is {result.state}; see `pdv svc logs"
                           f"{'' if inst.n == 0 else f' --ws {inst.n}'} {result.name}`")


def browser_for_agent(ctx, inst, workspace: Path) -> int | None:
    """The workspace's browser port when its service is ready and published, after one line saying
    which browser the agent's Playwright gets (D75); None leaves it on the developer's Chrome."""
    shell = DockerShell(ctx.docker, inst.container)
    rows = {row.name: row.state for row in services.status_rows(shell, source=workspace) or []}
    flag = "" if inst.n == 0 else f" --ws {inst.n}"
    if rows.get("browser") == "ready" and ctx.docker.publishes(inst.container, inst.browser_port):
        print(f"[{inst.name}] Playwright: the workspace's headless browser, 127.0.0.1:{inst.browser_port} "
              f"(chrome://inspect shows it).")
        return inst.browser_port
    print(f"[{inst.name}] Playwright: your own Chrome on 127.0.0.1:9222; "
          f"`pdv svc ensure browser{flag}` gives the agent the workspace's headless one.")
    return None


def mcp_flag_note(inst, workspace: Path) -> None:
    """One line when the frontend's flags leave its MCP menu, which connects a file, hidden."""
    try:
        words = (workspace / config_js.PATH).read_text()
    except OSError:
        words = ""
    if "enable-mcp" not in words:
        print(f"[{inst.name}] note: {config_js.PATH} has no enable-mcp, so the Penpot MCP menu that "
              "connects a file to the agent is hidden; add the word to it and reload the page.")


def start_args(args, n: int | None = None, default_profile: str | None = None):
    """The `pdv ws start` options of a start made for the agent: its profile, with mcp and serena."""
    parser = argparse.ArgumentParser(add_help=False)
    ws_start.arguments(parser)
    words = ["--profile", args.profile or default_profile or AGENT_PROFILE, "--agentic"]
    if n is not None:
        words += ["--ws", str(n)]
    if args.yes:
        words.append("--yes")
    if getattr(args, "db", None):
        words += ["--db", args.db]
    if getattr(args, "branch", None):
        words += ["--branch", args.branch]
    return parser.parse_args(words)


def start_for(ctx, args, client: str) -> int:
    """Start the workspace the agent asked for when it is down, or a new one, after the developer's yes."""
    default_profile = ctx.config.agent_profile
    if slots.is_new(args.ws):
        start = start_args(args, default_profile=default_profile)
        n = ws_start.claim_new_slot(ctx, start, f" for {client}")
    else:
        n = ctx.ws(args.ws)
        inst = ctx.instance(n)
        if ctx.docker.state(inst.container) == "running":
            if getattr(args, "db", None):
                flag = "" if n == 0 else f" --ws {n}"
                print(f"[{inst.name}] is running: --db applies to a workspace pdv agent starts; "
                      f"`pdv ws start{flag} --db {args.db}` moves this one.")
            return n
        start = start_args(args, n, default_profile)
        confirm.ask(f"[{inst.name}] is not running.\n" + ws_start.start_summary(ctx, start, n, f" for {client}"),
                    args.yes)
    start.ws = str(n)
    status = ws_start.run(ctx, start)
    if status:
        raise PdvError(f"[ws{n}] did not start", status)
    return n


def run(ctx, args):
    client, passthrough = client_and_args(args)
    exe = args.bin or CLIENTS[client][0]
    if not shutil.which(exe, path=ctx.environ.get("PATH")):
        raise PdvError(f"'{exe}' is not on the PATH; install it, or name another with --bin")
    n = start_for(ctx, args, client)
    inst = ctx.instance(n)
    workspace = Path(ctx.docker.mount_source(inst.container, CHECKOUT_MOUNT) or inst.source_path)

    config = CLIENTS[client][1]
    # Written at each run, from the workspace's own ports, whatever its start was.
    browser_port = browser_for_agent(ctx, inst, workspace)
    agents.write_mcp_configs(ctx, ctx.run, inst, workspace, browser_port)
    if not (workspace / config).is_file():
        raise PdvError(f"{workspace / config} not found, and this checkout has no "
                       ".devenv/templates to write it from")
    ensure_servers(ctx, inst, workspace)
    mcp_flag_note(inst, workspace)

    # From a worktree of the workspace's checkout, the agent works in that worktree,
    # with the checkout's MCP files: the servers are the workspace's.
    cwd = ctx.worktree if ctx.worktree is not None and workspace == ctx.checkout.resolve() else workspace
    configured = str(workspace / config) if cwd != workspace else config
    env = dict(ctx.environ)
    for key in ("PDV_CHECKOUT", "PDV_FOUND_BY", "PDV_DEVENV_DIR"):
        env.pop(key, None)
    # pdv's skill (4A.4, D68), from pdv's copy in the checkout, by each client's own option.
    if client == "claude":
        # One value with =: Claude's --mcp-config takes several, and would take a prompt after it.
        argv = [exe, f"--mcp-config={configured}", f"--plugin-dir={skill.plugin_dir(workspace)}", *passthrough]
    elif client == "opencode":
        argv = [exe, *passthrough]
        given = skill.opencode_config(workspace, workspace / config)
        env["OPENCODE_CONFIG"] = (str(given.relative_to(workspace)) if cwd == workspace else str(given))
    elif client == "vscode":
        argv = [exe, str(cwd), *passthrough]
        print(f"[{inst.name}] note: VS Code takes no skill by an option; `pdv help agents` prints pdv's "
              "guidance for its agent.")
    else:
        env["PENPOT_MCP_PORT"] = str(inst.ports.mcp)
        env["SERENA_MCP_PORT"] = str(inst.ports.serena)
        overrides = [agents.point_playwright(o, browser_port) for o in codex_overrides(ctx, workspace, env)]
        argv = [exe, *overrides, *skill.codex_option(workspace), *passthrough]
    ctx.run.exec(argv, env=env, cwd=cwd)
    return 0


COMMAND = Command(
    path=("agent",),
    summary="run a coding agent against a workspace's MCP servers",
    description="Run a coding agent on the host, in the workspace's checkout, with the workspace's\n"
                "Penpot and Serena MCP servers: claude, opencode, vscode or codex. What follows the\n"
                "client goes to it. pdv writes the clients' MCP files and starts the mcp and serena\n"
                "services when they are not ready.\n\n"
                "A workspace that is down is started first, with the agent profile (--profile names\n"
                "another), and --ws new takes a slot never used; both say what the start costs and\n"
                "ask first. With no terminal they start nothing; --yes answers for a script.\n\n"
                "  pdv agent claude --ws 1\n"
                "  pdv agent claude --ws new\n"
                "  pdv agent --bin claude-alt claude -- --continue",
    run=run,
    arguments=arguments,
    order=1,
)
