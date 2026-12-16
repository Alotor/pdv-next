"""`pdv ws start`: bring one workspace up."""

import os
import time
from pathlib import Path

from .. import agents, config_js, image, infra, last_start, remote_backend, rootless, services, settings, tmux, workspace, worktrees
from ..command import Command, PdvError, add_ws

NGINX_READY_URL = "http://127.0.0.1:8082/stub_status"
NVIDIA_ICD = Path("/usr/share/vulkan/icd.d/nvidia_icd.json")
# The script that lets the watches keep their caches, on a branch that has it.
CACHE_SCRIPT = "scripts/watch-cache"

# Caller variables that reach the start script, for the heap and cache settings.
FORWARDED_PREFIXES = ("PENPOT_DEVENV_",)
FORWARDED_NAMES = ("JAVA_OPTS",)


def arguments(parser):
    add_ws(parser)
    parser.add_argument("--sync", action="store_true",
                        help="copy the live repository into wsN before starting; not on ws0")
    parser.add_argument("--attach", action="store_true", help="attach to the tmux session after starting")
    parser.add_argument("--agentic", action="store_true", help="add the mcp and serena services")
    parser.add_argument("--services", metavar="LIST",
                        help="start exactly these services (comma-separated); "
                             "an empty LIST starts none. Known: "
                             + ", ".join(services.KNOWN) + ", backend:remote; "
                             + ", ".join(f"{a} for {n}" for a, n in services.ALIASES.items()))
    parser.add_argument("--no-services", action="store_true",
                        help="start no service: the container and a shell, as --services ''")
    parser.add_argument("--backend-uri", metavar="URL",
                        help="use a deployed backend at URL instead of a local one "
                             "(implies no backend window; use with --services)")
    parser.add_argument("--serena-context", metavar="CTX",
                        help="context passed to Serena (default: desktop-app)")
    parser.add_argument("--opencode-config", metavar="DIR",
                        help="mount DIR as the container's opencode configuration")
    parser.add_argument("--workdir", metavar="DIR",
                        help="ws0 only: mount DIR at ~/workdir and use DIR/penpot as the checkout")
    parser.add_argument("--gpu", action="store_true",
                        help="give the container the host's NVIDIA GPU; applied when it is created")
    parser.add_argument("--git-user-name", metavar="NAME", help="git author name inside the container")
    parser.add_argument("--git-user-email", metavar="EMAIL", help="git author email inside the container")
    parser.add_argument("-e", dest="env", metavar="KEY=VAL", action="append", default=[],
                        help="environment variable for the session; repeatable")
    parser.add_argument("--recreate", action="store_true",
                        help="remove the container first, running or not; volumes are kept")
    clean = parser.add_mutually_exclusive_group()
    clean.add_argument("--clean", dest="clean", action="store_const", const="always",
                       help="clear the frontend's caches and rebuild wasm at this start")
    clean.add_argument("--no-clean", dest="clean", action="store_const", const="never",
                       help="keep the frontend's caches at this start")


def resolve_start(args, environ) -> tuple[list[str] | None, str | None]:
    """The window list (or None for today's start) and a remote backend URI if any.

    The list comes from --services, or else from the caller's PENPOT_DEVENV_SERVICES.
    """
    uri = remote_backend.normalize_uri(args.backend_uri) if args.backend_uri else None
    if args.no_services:
        if args.services is not None:
            raise PdvError("--no-services and --services cannot be used together", 2)
        raw = ""
    else:
        raw = args.services if args.services is not None else environ.get(services.VARIABLE)
    if raw is None:
        if uri:
            raise PdvError("--backend-uri needs --services (e.g. frontend,backend:remote); "
                           "a plain start always uses the local backend", 2)
        return None, None
    names, remote_flag = services.parse(raw)
    # Storybook and frontend-tests bring the frontend, whose watch compiles their builds.
    names = services.with_needs(services.with_agentic(names, args.agentic))
    # The MCP flag brings the mcp service, as it does for a start with no selection.
    if "enable-mcp" in environ.get("PENPOT_FLAGS", "").split() and "mcp" not in names:
        names.append("mcp")
    if uri and "backend" in names:
        raise PdvError("--backend-uri cannot be combined with a local backend in --services; "
                       "omit backend or use backend:remote", 2)
    if remote_flag and not uri:
        raise PdvError("backend:remote needs --backend-uri URL "
                       "(e.g. --backend-uri https://hourly.penpot.dev)", 2)
    return names, uri


def session_env(args, environ, selected: list[str] | None = None) -> list[tuple[str, str]]:
    """The variables the start script receives, in the order they are passed."""
    env = [("PENPOT_TMUX_ATTACH", "false")]
    want_mcp = args.agentic or (selected is not None and "mcp" in selected)
    want_serena = args.agentic or (selected is not None and "serena" in selected)
    if want_mcp:
        flags = environ.get("PENPOT_FLAGS", "")
        if "enable-mcp" not in flags.split():
            flags = f"{flags} enable-mcp".strip()
        env.append(("PENPOT_FLAGS", flags))
    if want_serena:
        env += [
            ("SERENA_ENABLED", "true"),
            ("SERENA_CONTEXT", args.serena_context or "desktop-app"),
        ]
    if selected is not None:
        env.append((services.VARIABLE, services.encode(selected)))
    env += [(k, v) for k, v in environ.items()
            if (k.startswith(FORWARDED_PREFIXES) or k in FORWARDED_NAMES) and k != services.VARIABLE]
    if args.clean:
        env.append(("PENPOT_DEVENV_CLEAN_CACHE", args.clean))
    given = parse_env_args(args.env)
    set_here = {k for k, _ in given} | ({"PENPOT_DEVENV_CLEAN_CACHE"} if args.clean else set())
    env += settings.defaults(environ, set_here)
    env += given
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


def print_info(inst, backend_uri: str | None = None, nrepl: bool = False) -> None:
    flag = "" if inst.n == 0 else f" --ws {inst.n}"
    print(f"\n[{inst.name}]")
    for label, url in inst.urls():
        print(f"  {label + ':':<21}{url}")
    if backend_uri:
        print(f"  {'Backend:':<21}{backend_uri} (remote)")
    if nrepl:
        print(f"  {'Backend nREPL:':<21}127.0.0.1:{inst.nrepl_port}")
    print(f"  {'Attach:':<21}pdv ws attach{flag}")
    print(f"  {'Coding agent:':<21}pdv agent claude{flag}  (or: opencode, vscode, codex)")


def recreate_reason(args, docker, container: str, state: str | None, network_before: str | None) -> str | None:
    """Why the existing container must be replaced before the start, if it must."""
    if state is None:
        return None
    if args.recreate:
        return "--recreate"
    attached = docker.container_network_id(container)
    if network_before is None or (attached and attached != docker.network_id()):
        return "the network it was attached to is gone"
    return None


def image_notices(ctx, inst, state: str | None) -> None:
    """One line each when the container or the local image is behind; the start goes on."""
    docker, tag = ctx.docker, ctx.host.devenv_tag
    flag = "" if inst.n == 0 else f" --ws {inst.n}"
    if state and image.container_behind(docker, inst.container, tag):
        print(f"[{inst.name}] note: its container runs an older image than the local {image.name(tag)}; "
              f"`pdv ws start{flag} --recreate` moves it to the new one.")
    if image.behind_registry(docker, ctx.environ, tag):
        print(f"note: the registry has a newer {image.name(tag)}; `pdv image pull` fetches it.")


def check_gpu(docker) -> None:
    runtimes = docker.runtimes()
    if runtimes is None:
        raise PdvError("--gpu: cannot ask Docker for its runtimes; is the daemon running?")
    if "nvidia" not in runtimes:
        raise PdvError("--gpu needs Docker's nvidia runtime; install and configure the NVIDIA Container Toolkit")
    if not os.access(NVIDIA_ICD, os.R_OK):
        raise PdvError(f"--gpu needs a readable {NVIDIA_ICD}; install the host's NVIDIA Vulkan driver")


def run(ctx, args):
    if args.workdir is not None and (args.ws is not None or args.sync):
        raise PdvError("--workdir is for ws0 alone; it cannot go with --ws or --sync", 2)
    n = ctx.ws(args.ws)
    inst = ctx.instance(n)
    docker = ctx.docker
    flag = "" if n == 0 else f" --ws {n}"
    state = docker.state(inst.container)
    reused = []
    if state is not None and (args.recreate or state != "running"):
        # The container is still there: it keeps the options it was started with, unless given again.
        reused = last_start.fill(args, ctx.environ, last_start.load(ctx.environ, inst.container))
    selected, backend_uri = resolve_start(args, ctx.environ)
    session = session_env(args, ctx.environ, selected)
    # Remote API: no local backend JVM and no shared infra for this start.
    needs_infra = backend_uri is None

    if n == 0 and ctx.copy:
        raise PdvError(f"this is ws{ctx.copy}'s copy, and ws0 mounts the checkout pdv runs from; start ws0 "
                       "from the main checkout, or name it with --repo or PENPOT_REPO", 2)
    if n == 0 and args.sync:
        raise PdvError("--sync copies the live repository into wsN; ws0 is the live repository", 2)
    workdir = workspace.check_workdir(ctx.run, ctx.checkout, args.workdir) if args.workdir else None
    copy_needed = n > 0 and (args.sync or not inst.source_path.is_dir())
    if copy_needed:
        workspace.check_sync(ctx.checkout, inst)
    opencode = None
    if args.opencode_config:
        opencode = Path(args.opencode_config).expanduser().resolve()
        if not opencode.is_dir():
            raise PdvError(f"--opencode-config {args.opencode_config} is not a directory", 2)

    if args.sync and worktrees.has_worktrees(inst.source_path):
        raise PdvError(f"[{inst.name}] its copy has worktrees (pdv wt list); --sync replaces the .git that "
                       "records them, so remove them first (pdv wt rm)")
    if state == "running" and args.sync:
        raise PdvError(f"[{inst.name}] is running; `pdv ws stop{flag}` first, so --sync does not change files "
                       "under its running services")
    if state == "running" and not args.recreate:
        print(f"[{inst.name}] already running.")
        if selected is not None:
            print(f"[{inst.name}] note: the service selection applies when the session starts; "
                  f"`pdv ws stop{flag}` first, or pass --recreate.")
        image_notices(ctx, inst, state)
        print_info(inst, backend_uri, ctx.has_nrepl_file)
        return tmux.attach(docker, inst.container, parse_env_args(args.env)) if args.attach else 0

    name, email = host_git_identity(ctx.run, ctx.checkout, args.git_user_name, args.git_user_email)
    if not (name and email):
        print(f"[{inst.name}] warning: host git identity is incomplete (name='{name}', email='{email}'); "
              "commits inside the devenv will fail until you pass --git-user-name and --git-user-email "
              "or set git config user.name and user.email on the host.")

    if args.gpu:
        check_gpu(docker)
    image_name = image.name(ctx.host.devenv_tag)
    if not docker.image_exists(image_name) and not docker.pull(image_name).ok:
        raise PdvError(f"could not pull {image_name}")
    # The tree the container will mount: the checkout when a copy is about to be made from it.
    tree = ctx.checkout if copy_needed or workdir else inst.source_path
    use_branch = selected is not None and services.branch_start(docker, image_name, tree, selected)
    if args.clean == "never" and not (tree / CACHE_SCRIPT).is_file():
        print(f"[{inst.name}] note: this branch has no {CACHE_SCRIPT}, so its watches clear their "
              "compile caches at every start and --no-clean has no effect; the branch needs "
              "Penpot's devenv scripts (penpot/penpot#13835).")
    if reused:
        print(f"[{inst.name}] keeping the options it was started with: {' '.join(reused)}")
    network_before = docker.network_id()
    docker.ensure_network()
    reason = recreate_reason(args, docker, inst.container, state, network_before)
    if reason:
        print(f"[{inst.name}] recreating its container ({reason}); its volumes are kept.")
        docker.compose(ctx.compose_instance(n, "down", "-t", "2"))
    else:
        image_notices(ctx, inst, state)
    if copy_needed:
        if not inst.source_path.is_dir():
            print(f"[{inst.name}] has no copy at {inst.source_path} yet; creating it.")
        workspace.sync(ctx.run, ctx.checkout, inst)
    want_mcp = args.agentic or (selected is not None and "mcp" in selected)
    written = config_js.ensure(inst.source_path, ctx.environ.get("PENPOT_FLAGS", ""), want_mcp)
    if written:
        print(f"[{inst.name}] wrote {config_js.PATH} from PENPOT_FLAGS.")
    if needs_infra:
        infra.ensure_up(ctx, docker)
    if want_mcp:
        agents.write_mcp_configs(ctx, ctx.run, inst)
    if opencode:
        print(f"[{inst.name}] mounting personal opencode config: {opencode} -> ~/.config/opencode")
    if workdir:
        print(f"[{inst.name}] mounting workdir: {workdir} -> /home/penpot/workdir")

    rootless.ensure_access(docker, workdir or inst.source_path, image_name, inst.name)

    print(f"Starting {inst.name}" + (f" ({', '.join(selected) or 'no service'})" if selected is not None else "")
          + "...")
    if needs_infra:
        infra.ensure_test_database(ctx, docker, inst)
    up = ctx.compose_instance(n, "up", "-d", "main", opencode_config=opencode, workdir=workdir, gpu=args.gpu)
    if not docker.compose(up).ok:
        raise PdvError(f"[{inst.name}] the container did not start; see the compose output above")
    last_start.save(ctx.environ, inst.container, args)
    if not wait_until_ready(docker, inst.container):
        raise PdvError(f"[{inst.name}] the container's setup did not finish within 120 s; "
                       f"see docker logs {inst.container}")

    if backend_uri:
        print(f"[{inst.name}] pointing nginx at {backend_uri}...")
        remote_backend.apply(docker, inst.container, backend_uri)

    docker.exec(inst.container, "sudo", "chown", "penpot:users", "/home/penpot", capture=True)
    for key, value in (("user.name", name), ("user.email", email)):
        if value:
            docker.exec(inst.container, "sudo", "-u", "penpot", "git", "config", "--global", key, value)
    services.start_session(docker, inst.container, session, selected, use_branch, inst.source_path)
    print_info(inst, backend_uri, ctx.has_nrepl_file)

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
                "With --services LIST, only those services start (item 1.8); an empty LIST starts none.\n"
                "With --backend-uri URL and --services (e.g. frontend,backend:remote), nginx proxies\n"
                "API traffic to that deployed backend and no local backend window starts.\n"
                "A plain start uses the image's start script. --services uses the branch's start-workspace.sh\n"
                "through the image when both support it, and pdv's own selective script otherwise.\n"
                "Returns once the session is started, and prints the workspace's URLs.",
    run=run,
    arguments=arguments,
    order=1,
)
