"""`pdv agent`: a coding agent on the host, wired to a workspace's MCP servers."""

import argparse
import shutil
from pathlib import Path

from .. import agents, config_js, services
from ..agents import MERGE_SCRIPT
from ..cli import hint
from ..command import Command, PdvError, add_ws
from ..shell import DockerShell
from .ws_exec import CHECKOUT_MOUNT, strip_separator

# client: (executable, the file it reads, relative to the workspace)
CLIENTS = {
    "claude": ("claude", ".devenv/mcp/claude-code.json"),
    "opencode": ("opencode", ".devenv/mcp/opencode.json"),
    "vscode": ("code", ".vscode/mcp.json"),
    "codex": ("codex", ".devenv/templates/codex.toml"),
}


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--bin", metavar="EXE", help="run EXE in place of the client's own executable")
    # One remainder for the client and its arguments, so a `--` among them reaches the client
    # on every Python version.
    parser.add_argument("words", nargs=argparse.REMAINDER, metavar="CLIENT [ARGS...]",
                        help=f"the client, one of {', '.join(CLIENTS)}; what follows goes to it")


def client_and_args(args) -> tuple[str, list[str]]:
    """The client, and its arguments once --ws and --bin given right after it are taken."""
    words = strip_separator(list(args.words))
    if not words:
        raise PdvError(f"agent needs a client: one of {', '.join(CLIENTS)}", 2)
    client, rest = words[0], words[1:]
    if client not in CLIENTS:
        raise PdvError(f"unknown client '{client}' (one of {', '.join(CLIENTS)}){hint(client, list(CLIENTS))}", 2)
    while rest:
        word = rest[0]
        key, eq, value = word.partition("=")
        if key not in ("--ws", "--bin"):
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
    for result in services.ensure(shell, missing, ctx.environ, source=workspace):
        if result.state != "ready":
            raise PdvError(f"[{inst.name}] {result.name} is {result.state}; see `pdv svc logs"
                           f"{'' if inst.n == 0 else f' --ws {inst.n}'} {result.name}`")


def mcp_flag_note(inst, workspace: Path) -> None:
    """One line when the frontend's flags leave its MCP menu, which connects a file, hidden."""
    try:
        words = (workspace / config_js.PATH).read_text()
    except OSError:
        words = ""
    if "enable-mcp" not in words:
        print(f"[{inst.name}] note: {config_js.PATH} has no enable-mcp, so the Penpot MCP menu that "
              "connects a file to the agent is hidden; add the word to it and reload the page.")


def run(ctx, args):
    client, passthrough = client_and_args(args)
    n = ctx.ws(args.ws)
    inst = ctx.instance(n)
    flag = "" if n == 0 else f" --ws {n}"
    if ctx.docker.state(inst.container) != "running":
        raise PdvError(f"[{inst.name}] is not running; its MCP servers exist only while it runs. "
                       f"Start it with `pdv ws start{flag} --agentic`")
    workspace = Path(ctx.docker.mount_source(inst.container, CHECKOUT_MOUNT) or inst.source_path)

    exe, config = CLIENTS[client]
    exe = args.bin or exe
    if not shutil.which(exe, path=ctx.environ.get("PATH")):
        raise PdvError(f"'{exe}' is not on the PATH; install it, or name another with --bin")
    # Written at each run, from the workspace's own ports, whatever its start was.
    agents.write_mcp_configs(ctx, ctx.run, inst, workspace)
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
    if client == "claude":
        # One value with =: Claude's --mcp-config takes several, and would take a prompt after it.
        argv = [exe, f"--mcp-config={configured}", *passthrough]
    elif client == "opencode":
        argv = [exe, *passthrough]
        env["OPENCODE_CONFIG"] = configured
    elif client == "vscode":
        argv = [exe, str(cwd), *passthrough]
    else:
        env["PENPOT_MCP_PORT"] = str(inst.ports.mcp)
        env["SERENA_MCP_PORT"] = str(inst.ports.serena)
        argv = [exe, *codex_overrides(ctx, workspace, env), *passthrough]
    ctx.run.exec(argv, env=env, cwd=cwd)
    return 0


COMMAND = Command(
    path=("agent",),
    summary="run a coding agent against a workspace's MCP servers",
    description="Run a coding agent on the host, in the workspace's checkout, with the workspace's\n"
                "Penpot and Serena MCP servers: claude, opencode, vscode or codex. What follows the\n"
                "client goes to it. The workspace must be running; pdv writes the clients' MCP\n"
                "files and starts its mcp and serena services when they are not ready.\n\n"
                "  pdv agent claude --ws 1\n"
                "  pdv agent --bin claude-alt claude -- --continue",
    run=run,
    arguments=arguments,
    order=1,
)
