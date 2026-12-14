"""`pdv ws start`: bring one workspace up."""

import time
from pathlib import Path

from .. import agents, infra, tmux
from ..command import Command, PdvError, add_ws
from ..docker import IMAGE

CONFIG_JS = "frontend/resources/public/js/config.js"
NGINX_READY_URL = "http://127.0.0.1:8082/stub_status"
START_SCRIPT = "/home/start-tmux.sh"

# Caller variables that reach the start script, for the heap and cache settings.
FORWARDED_PREFIXES = ("PENPOT_DEVENV_",)
FORWARDED_NAMES = ("JAVA_OPTS",)


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--attach", action="store_true", help="attach to the tmux session after starting")
    parser.add_argument("--agentic", action="store_true", help="add the mcp and serena services")
    parser.add_argument("--serena-context", metavar="CTX", default="desktop-app",
                        help="context passed to Serena (default: desktop-app)")
    parser.add_argument("--opencode-config", metavar="DIR",
                        help="mount DIR as the container's opencode configuration")
    parser.add_argument("--git-user-name", metavar="NAME", help="git author name inside the container")
    parser.add_argument("--git-user-email", metavar="EMAIL", help="git author email inside the container")
    parser.add_argument("-e", dest="env", metavar="KEY=VAL", action="append", default=[],
                        help="environment variable for the session; repeatable")


def session_env(args, environ) -> list[tuple[str, str]]:
    """The variables the start script receives, in the order they are passed."""
    env = [("PENPOT_TMUX_ATTACH", "false")]
    if args.agentic:
        env += [
            ("PENPOT_FLAGS", f"{environ.get('PENPOT_FLAGS', '')} enable-mcp"),
            ("SERENA_ENABLED", "true"),
            ("SERENA_CONTEXT", args.serena_context),
        ]
    env += [(k, v) for k, v in environ.items() if k.startswith(FORWARDED_PREFIXES) or k in FORWARDED_NAMES]
    env += parse_env_args(args.env)
    return env


def parse_env_args(values) -> list[tuple[str, str]]:
    pairs = []
    for item in values:
        key, sep, value = item.partition("=")
        if not sep or not key:
            raise PdvError(f"-e expects KEY=VAL, got '{item}'", 2)
        pairs.append((key, value))
    return pairs


def host_git_identity(run, checkout: Path, name: str | None, email: str | None) -> tuple[str, str]:
    def config(key):
        r = run(["git", "-C", str(checkout), "config", key], capture=True)
        return r.stdout.strip() if r.ok else ""

    return name or config("user.name"), email or config("user.email")


def wait_until_ready(docker, container: str, timeout: float = 120) -> bool:
    """The entrypoint starts nginx last, so nginx answering means setup has finished."""
    deadline = time.monotonic() + timeout
    while not docker.exec(container, "curl", "--fail", "--silent", "--max-time", "2", "--output", "/dev/null",
                          NGINX_READY_URL, capture=True).ok:
        if time.monotonic() >= deadline:
            return False
        time.sleep(1)
    return True


def print_info(inst) -> None:
    flag = "" if inst.n == 0 else f" --ws {inst.n}"
    print(f"\n[{inst.name}]")
    for label, url in inst.urls():
        print(f"  {label + ':':<21}{url}")
    print(f"  {'Attach:':<21}pdv ws attach{flag}")
    print(f"  {'Coding agent:':<21}pdv agent claude{flag}  (or: opencode, vscode, codex)")


def run(ctx, args):
    n = ctx.ws(args.ws)
    inst = ctx.instance(n)
    docker = ctx.docker
    session = session_env(args, ctx.environ)

    if n == 0 and ctx.copy:
        raise PdvError(f"this is ws{ctx.copy}'s copy, and ws0 mounts the checkout pdv runs from; start ws0 "
                       "from the main checkout, or name it with --repo or PENPOT_REPO", 2)
    if n > 0 and not inst.source_path.is_dir():
        raise PdvError(f"[{inst.name}] has no copy at {inst.source_path} yet. Creating one is not written "
                       f"in pdv yet; `./manage.sh run-devenv --ws {n}` creates it.")
    if args.agentic and not (inst.source_path / CONFIG_JS).is_file():
        raise PdvError(f"{CONFIG_JS} is missing in {inst.source_path}; agentic mode needs it to turn on MCP. "
                       f"Minimal content: var penpotFlags = \"enable-mcp\";")
    opencode = None
    if args.opencode_config:
        opencode = Path(args.opencode_config).expanduser().resolve()
        if not opencode.is_dir():
            raise PdvError(f"--opencode-config {args.opencode_config} is not a directory", 2)

    if docker.state(inst.container) == "running":
        print(f"[{inst.name}] already running.")
        print_info(inst)
        return tmux.attach(docker, inst.container, parse_env_args(args.env)) if args.attach else 0

    name, email = host_git_identity(ctx.run, ctx.checkout, args.git_user_name, args.git_user_email)
    if not (name and email):
        print(f"[{inst.name}] warning: host git identity is incomplete (name='{name}', email='{email}'); "
              "commits inside the devenv will fail until you pass --git-user-name and --git-user-email "
              "or set git config user.name and user.email on the host.")

    image = f"{IMAGE}:{ctx.host.devenv_tag}"
    if not docker.image_exists(image) and not docker.pull(image).ok:
        raise PdvError(f"could not pull {image}")
    docker.ensure_network()
    infra.ensure_up(ctx, docker)
    if args.agentic:
        agents.write_mcp_configs(ctx, ctx.run, inst)
    if opencode:
        print(f"[{inst.name}] mounting personal opencode config: {opencode} -> ~/.config/opencode")

    print(f"Starting {inst.name}...")
    infra.ensure_test_database(ctx, docker, inst)
    if not docker.compose(ctx.compose_instance(n, "up", "-d", "main", opencode_config=opencode)).ok:
        raise PdvError(f"[{inst.name}] the container did not start; see the compose output above")
    if not wait_until_ready(docker, inst.container):
        raise PdvError(f"[{inst.name}] the container's setup did not finish within 120 s; "
                       f"see docker logs {inst.container}")

    docker.exec(inst.container, "sudo", "chown", "penpot:users", "/home/penpot", capture=True)
    for key, value in (("user.name", name), ("user.email", email)):
        if value:
            docker.exec(inst.container, "sudo", "-u", "penpot", "git", "config", "--global", key, value)
    docker.exec(inst.container, "sudo", "-EH", "-u", "penpot", START_SCRIPT, env=session, detach=True)
    print_info(inst)

    if args.attach:
        print(f"[{inst.name}] waiting for the tmux session...")
        if not tmux.wait_session(docker, inst.container):
            raise PdvError(f"[{inst.name}] the tmux session did not appear within 120 s")
        return tmux.attach(docker, inst.container, parse_env_args(args.env))
    return 0


COMMAND = Command(
    path=("ws", "start"),
    summary="bring one workspace up",
    description="Bring one workspace up: the shared infra, the workspace's container, and its tmux session.\n"
                "Returns once the session is started, and prints the workspace's URLs.",
    run=run,
    arguments=arguments,
    order=1,
)
