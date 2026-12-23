"""`pdv ws start`: bring one workspace up."""

import os
import time
from dataclasses import dataclass
from pathlib import Path

from .. import (agents, config_env, config_js, confirm, devenv_dir, image, infra, last_start, mounts, profiles, recipes, remote_backend, remotes, rootless, selfcopy, serve, services, settings, slots, tmux, workspace, worktrees)
from ..command import Command, PdvError
from ..config import DeveloperConfig
from ..shell import DockerShell

NGINX_READY_URL = "http://127.0.0.1:8082/stub_status"
NVIDIA_ICD = Path("/usr/share/vulkan/icd.d/nvidia_icd.json")
# Caller variables that reach the session, for the heap and cache settings.
FORWARDED_PREFIXES = ("PENPOT_DEVENV_",)


def arguments(parser):
    parser.add_argument("--ws", metavar="N",
                        help="the workspace to start; `new` takes a slot never used, after you confirm; "
                             "default: the copy pdv runs from, or 0 from the main checkout")
    parser.add_argument("--yes", action="store_true",
                        help="answer yes to the confirmation --ws new asks for, as a script must")
    parser.add_argument("--sync", action="store_true",
                        help="copy the live repository into wsN before starting; not on ws0")
    parser.add_argument("--branch", metavar="REF",
                        help="a new copy (a new slot, --ws new or --sync) starts on wsN/NAME from REF, a commit "
                             "the main checkout has, without its uncommitted files")
    parser.add_argument("--attach", action="store_true", help="attach to the tmux session after starting")
    parser.add_argument("--agentic", action="store_true", help="add the mcp and serena services")
    parser.add_argument("--services", metavar="LIST",
                        help="start exactly these services (comma-separated); "
                             "an empty LIST starts none. Known: "
                             + ", ".join(services.KNOWN) + ", backend:remote; "
                             + ", ".join(f"{a} for {n}" for a, n in services.ALIASES.items()))
    parser.add_argument("--no-services", action="store_true",
                        help="start no service: the container and a shell, as --services ''")
    parser.add_argument("--profile", metavar="NAME",
                        help="start the services of a shipped profile "
                             "(see `pdv profiles list`); not with --services")
    parser.add_argument("--with", dest="with_services", metavar="LIST",
                        help="add these services to --profile (comma-separated)")
    parser.add_argument("--without", dest="without_services", metavar="LIST",
                        help="drop these services from --profile (comma-separated)")
    parser.add_argument("--backend-uri", metavar="URL",
                        help="use a deployed backend at URL instead of a local one "
                             "(implies no backend window; use with --services or --profile)")
    parser.add_argument("--db", metavar="shared|own|NAME",
                        help="the backend's database and bucket: shared (Penpot's penpot, the default), "
                             "own (penpot_wsN, made empty and seeded on the first start), or NAME; "
                             "[ws.N], a profile or [defaults] database sets it in config.toml")
    parser.add_argument("--serena-context", metavar="CTX",
                        help="context passed to Serena (default: desktop-app)")
    parser.add_argument("--opencode-config", metavar="DIR",
                        help="mount DIR as the container's opencode configuration")
    parser.add_argument("--workdir", metavar="DIR",
                        help="ws0 only: mount DIR at ~/workdir and use DIR/penpot as the checkout")
    parser.add_argument("--mount", action="append", default=[], metavar="HOST[:CONTAINER][:ro]",
                        help="also mount a host directory, at ~/mnt/<name> unless CONTAINER says where; "
                             "repeatable, joined after [container] mounts in config.toml; applied when "
                             "the container is created")
    parser.add_argument("--gpu", action="store_true",
                        help="give the container the host's NVIDIA GPU; applied when it is created")
    parser.add_argument("--git-user-name", metavar="NAME", help="git author name inside the container")
    parser.add_argument("--git-user-email", metavar="EMAIL", help="git author email inside the container")
    parser.add_argument("-e", dest="env", metavar="KEY=VAL", action="append", default=[],
                        help="environment variable for the session; repeatable")
    parser.add_argument("--recreate", action="store_true",
                        help="remove the container first, running or not; volumes are kept")
    parser.add_argument("--fresh", action="store_true",
                        help="take only this start's options, not those the container was started with")
    clean = parser.add_mutually_exclusive_group()
    clean.add_argument("--clean", dest="clean", action="store_const", const="always",
                       help="clear the compile caches (the frontend's, the exporter's, the renderer's "
                            "build) for the windows this start opens; later starts keep them again")
    clean.add_argument("--no-clean", dest="clean", action="store_const", const="never",
                       help="keep the compile caches for the windows this start opens, even after a "
                            "dependency change")


def resolve_start(args, environ, dev_config=None,
                  n: int = 0) -> tuple[list[str] | None, str | None, str | None, dict[str, str]]:
    """Window list (or None), remote backend URI, the profile name used if any, and the modes.

    The list comes from --profile (+ --with/--without), --services / --no-services,
    PENPOT_DEVENV_SERVICES, then [ws.N] / [defaults] profile or services in the developer's config.
    """
    from .. import config as cfg

    uri = remote_backend.normalize_uri(args.backend_uri) if args.backend_uri else None
    profile = getattr(args, "profile", None)
    with_services = getattr(args, "with_services", None)
    without_services = getattr(args, "without_services", None)
    dev = dev_config if dev_config is not None else DeveloperConfig()
    profile_name = None

    if profile and args.services is not None:
        raise PdvError("--profile and --services cannot be used together", 2)
    if profile and args.no_services:
        raise PdvError("--profile and --no-services cannot be used together", 2)
    if (with_services is not None or without_services is not None) and not profile:
        raise PdvError("--with and --without need --profile", 2)

    if args.no_services:
        if args.services is not None:
            raise PdvError("--no-services and --services cannot be used together", 2)
        names, remote_flag, given = [], False, {}
    elif profile:
        profile_name = profile
        names = list(profiles.get(profile, dev).services)
        names = profiles.apply_with_without(names, with_services, without_services)
        names, given, remote_flag = services.start_tokens(names)
    else:
        raw = args.services if args.services is not None else environ.get(services.VARIABLE)
        if raw is not None:
            names, remote_flag = services.parse(raw)
            given = services.modes(raw)
        else:
            names, profile_name, _ = cfg.services_for_workspace(dev, n)
            if names is None:
                if uri:
                    raise PdvError("--backend-uri needs --services or --profile "
                                   "(e.g. frontend,backend:remote); "
                                   "a plain start always uses the local backend", 2)
                return None, None, None, {}
            names, given, remote_flag = services.start_tokens(names)
    # Storybook and frontend-tests bring the frontend, whose watch compiles their builds.
    names = services.with_needs(services.with_agentic(names, args.agentic))
    if uri and "backend" in names:
        raise PdvError("--backend-uri cannot be combined with a local backend; "
                       "omit backend (--without backend / leave it out of --services) "
                       "or use backend:remote", 2)
    if remote_flag and not uri:
        uri = cfg.resolve_backend_uri(dev, n, profile_name=profile_name).value
    if remote_flag and not uri:
        raise PdvError("backend:remote needs --backend-uri URL "
                       "(e.g. --backend-uri https://hourly.penpot.dev) "
                       "or backend_uri in config.toml", 2)
    return names, uri, profile_name, given


@dataclass
class SessionPlan:
    """What a start resolves from its options, the developer's file and the environment."""

    selected: list[str] | None
    backend_uri: str | None
    profile_name: str | None
    given: dict[str, str]
    penpot_flags: str | None  # None when nothing contributes
    flags_configured: bool  # a flags key of config.toml contributes, so config.js may be taken over
    session: list[tuple[str, str]]
    database: str | None = None  # the Postgres database of the workspace's own; None for the shared one


def plan_session(dev, args, n: int, environ, extra_services: list[str] = ()) -> SessionPlan:
    """The session a start makes; `extra_services` also bring their flags (a later `svc start`)."""
    from .. import config as cfg
    selected, backend_uri, profile_name, given = resolve_start(args, environ, dev, n)
    flag_names = list(selected or []) + [s for s in extra_services if s not in (selected or [])]
    flag_setting, flags_configured = cfg.resolve_flags(
        dev, n,
        profile_name=profile_name,
        service_names=flag_names,
        agentic=args.agentic,
        environ=environ,
    )
    penpot_flags = flag_setting.value
    # The flag brings the mcp service, from the shell or config.toml alike, to a start
    # that has services; an empty selection (--no-services) stays empty.
    if selected and "enable-mcp" in (penpot_flags or "").split() and "mcp" not in selected:
        selected = selected + ["mcp"]
    # --clean / --no-clean stay in session_env; only file/env layers here.
    from_config = cfg.devenv_pairs(dev, n, profile_name=profile_name, environ=environ)
    database = cfg.database_name(
        cfg.resolve_database(dev, n, profile_name=profile_name, flag=getattr(args, "db", None)).value, n)
    session = session_env(
        args, environ, selected,
        penpot_flags=penpot_flags, from_config=from_config, given=given,
        database=cfg.database_pairs(database))
    return SessionPlan(selected, backend_uri, profile_name, given, penpot_flags, flags_configured, session,
                       database)


def config_env_pairs(plan: SessionPlan, workspace: str) -> list[tuple[str, str]]:
    """What config.env holds for the session `plan` makes."""
    return (config_env.pairs_from_session(plan.session) + [(config_env.WORKSPACE_KEY, workspace)]
            + ([(config_env.BACKEND_URI_KEY, plan.backend_uri)] if plan.backend_uri else []))


def session_env(args, environ, selected: list[str] | None = None,
                *, penpot_flags: str | None = None,
                from_config: list[tuple[str, str]] | None = None,
                given: dict[str, str] | None = None,
                database: list[tuple[str, str]] = ()) -> list[tuple[str, str]]:
    """The variables the session's windows receive, in the order they are passed.

    `penpot_flags` is the resolved list (config + mcp + env). When None, keeps
    the older behaviour: only set PENPOT_FLAGS when mcp/agentic needs enable-mcp.
    `from_config` are PENPOT_DEVENV_* pairs from config.toml (heaps, clean_cache).
    `database` are the variables of a database of the workspace's own (D78); none for the shared one.
    """
    env = []
    want_mcp = args.agentic or (selected is not None and "mcp" in selected)
    want_serena = args.agentic or (selected is not None and "serena" in selected)
    if penpot_flags is not None:
        env.append(("PENPOT_FLAGS", penpot_flags))
        # Again after _env's own words, by pdv's backend and exporter starts (D76).
        env.append(("PENPOT_DEVENV_FLAGS", penpot_flags))
    elif want_mcp:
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
        env.append((services.VARIABLE, services.encode(selected, given)))
    env += [(k, v) for k, v in environ.items()
            if k.startswith(FORWARDED_PREFIXES) and k not in (services.VARIABLE, "PENPOT_FLAGS")]
    # --clean and --no-clean are for this start's windows only (once_env); the session
    # keeps [frontend] clean_cache, or pdv's auto, for every later start.
    config_pairs = list(from_config or ())
    env += config_pairs
    given = parse_env_args(args.env)
    set_here = {k for k, _ in given} | {k for k, _ in config_pairs}
    env += settings.defaults(environ, set_here)
    env += [(k, v) for k, v in database if k not in {g for g, _ in given}]
    env += given
    return env


def start_environ(environ) -> dict[str, str]:
    """The variables of the caller's environment a start reads: kept for a later refresh."""
    return {k: v for k, v in environ.items()
            if k.startswith(FORWARDED_PREFIXES) or k in ("PENPOT_FLAGS", services.VARIABLE)}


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
    print(f"  {'Browser relay:':<21}127.0.0.1:{inst.browse_port}  (pdv browser{flag})")
    print(f"  {'Headless browser:':<21}127.0.0.1:{inst.browser_port}  (pdv svc ensure browser{flag})")
    print(f"  {'Attach:':<21}pdv ws attach{flag}")
    print(f"  {'Coding agent:':<21}pdv agent claude{flag}  (or: opencode, vscode, codex)")


def switch_database(ctx, inst, shell, value: str, database: str | None) -> None:
    """`--db` on a running workspace: record it, update the session, and restart the backend (D78)."""
    from .. import config as cfg, refresh

    try:
        text = config_env.path_for(inst.source_path).read_text(encoding="utf-8")
    except OSError:
        text = None
    current = dict(config_env.parse(text or "")).get(cfg.DATABASE_KEY)
    if current == database:
        return
    flag = "" if inst.n == 0 else f" --ws {inst.n}"
    if text is None or not last_start.update(ctx.environ, inst.container, ctx.docker.container_id(inst.container),
                                             db=value):
        print(f"[{inst.name}] note: its start kept no record pdv can change; `pdv ws stop{flag}`, then "
              f"`pdv ws start{flag} --db {value}`.")
        return
    windows = services.windows_by_service(shell) or {}
    running = "backend" in windows
    print(f"[{inst.name}] database: {current or 'shared'} -> {database or 'shared'}"
          + ("; restarting the backend" if running else "; the backend uses it when it starts"))
    if database:
        from .svc_status import session_note
        print(session_note(inst.name, database))
    refresh.before_start(ctx, inst, shell, ["backend"])
    if running:
        infra.ensure_for(ctx, inst, ["backend"])
        services.stop(shell, ["backend"])
        services.start(shell, ["backend"], ctx.environ, source=inst.source_path,
                       given={"backend": m} if (m := services.mode_of(windows.get("backend"))) else {})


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


def with_modes(selected: list[str] | None, given: dict[str, str]) -> list[str] | None:
    """The selection as `--services` writes it, each mode with its service."""
    return None if selected is None else [w for w in services.encode(selected, given).split(",") if w]


def start_summary(ctx, args, n: int, what: str = "") -> str:
    """What a start of wsN with `args` opens and what it costs, for the developer to confirm."""
    selected, _, profile_name, given = resolve_start(args, ctx.environ, ctx.config, n)
    words = with_modes(selected, given)
    return confirm.summary(f"ws{n}", what, words, profile_name, confirm.estimate_mb(words, profile_name, ctx.config))


def claim_new_slot(ctx, args, what: str = "") -> int:
    """`--ws new`: say what the start costs, ask, then take the lowest slot never used.

    `what` names who the start is for, as " for claude". Nothing is claimed before the yes.
    """
    if args.sync or args.workdir is not None:
        raise PdvError("--ws new copies the live repository into a new slot; it takes no --sync or --workdir", 2)
    if getattr(args, "branch", None):
        workspace.resolve_ref(ctx.run, ctx.checkout, args.branch)
    candidate = slots.free(ctx)
    if candidate is None:
        slots.take(ctx)  # says which slots are used
    confirm.ask(start_summary(ctx, args, candidate, what), args.yes)
    n = slots.take(ctx)
    if n != candidate:
        print(f"ws{candidate} was taken meanwhile; starting ws{n}.")
    return n


def run(ctx, args):
    ref = workspace.resolve_ref(ctx.run, ctx.checkout, args.branch) if getattr(args, "branch", None) else None
    if slots.is_new(args.ws):
        args.ws = str(claim_new_slot(ctx, args))
    if args.workdir is not None and (args.ws is not None or args.sync):
        raise PdvError("--workdir is for ws0 alone; it cannot go with --ws or --sync", 2)
    n = ctx.ws(args.ws)
    inst = ctx.instance(n)
    docker = ctx.docker
    flag = "" if n == 0 else f" --ws {n}"
    state = docker.state(inst.container)
    reused = []
    if state is not None and (args.recreate or state != "running") and not args.fresh:
        # The container is still there: it keeps the options it was started with, unless given again.
        kept = last_start.load(ctx.environ, inst.container, docker.container_id(inst.container))
        reused = last_start.fill(args, ctx.environ, kept)
        if reused:
            # Said before anything is checked, so an error about a kept option makes sense.
            print(f"[{inst.name}] keeping the options it was started with: {' '.join(reused)} "
                  "(--fresh leaves them)")
    from .. import config as cfg
    plan = plan_session(ctx.config, args, n, ctx.environ)
    selected, backend_uri, profile_name, given = plan.selected, plan.backend_uri, plan.profile_name, plan.given
    penpot_flags, flags_configured, session = plan.penpot_flags, plan.flags_configured, plan.session
    extra_mounts = cfg.resolve_mounts(ctx.config, n, profile_name=profile_name, flag_specs=args.mount,
                                      home=ctx.host.home)
    # The shared infra follows the local backends (section 5.4): a start with a deployed backend,
    # or with no backend at all, starts none; `pdv svc start backend` brings it up later.
    needs_infra = infra.needed_by(selected)

    if n == 0 and ctx.copy:
        raise PdvError(f"this is ws{ctx.copy}'s copy, and ws0 mounts the checkout pdv runs from; start ws0 "
                       "from the main checkout, or name it with --repo or PENPOT_REPO", 2)
    if n == 0 and args.sync:
        raise PdvError("--sync copies the live repository into wsN; ws0 is the live repository", 2)

    path_settings = cfg.resolve_paths(
        ctx.config, n,
        workdir_flag=args.workdir,
        opencode_flag=args.opencode_config,
    )
    workdir_raw, opencode_raw = path_settings[0].value, path_settings[1].value
    memory_setting, bind_setting = cfg.resolve_container(ctx.config)
    memory_limit = memory_setting.value
    bind = bind_setting.value if bind_setting.value != "0.0.0.0" else None
    workdir = workspace.check_workdir(ctx.run, ctx.checkout, workdir_raw) if workdir_raw else None
    # A slot `--ws new` took holds a marker until its copy is complete.
    copy_needed = n > 0 and (args.sync or not inst.source_path.is_dir() or slots.unfinished(inst.source_path))
    if ref and n == 0:
        raise PdvError("--branch chooses the branch of a new copy; ws0 is the main checkout: use git there", 2)
    if ref and not copy_needed:
        raise PdvError(f"--branch chooses the branch of a new copy, and {inst.name} has one; "
                       f"add --sync to copy again on {args.branch}", 2)
    if copy_needed:
        workspace.check_sync(ctx.checkout, inst)
    opencode = None
    if opencode_raw:
        opencode = Path(opencode_raw).expanduser().resolve()
        label = "--opencode-config" if args.opencode_config else "[container] opencode_config"
        if not opencode.is_dir():
            raise PdvError(f"{label} {opencode_raw} is not a directory", 2)

    shell = DockerShell(docker, inst.container)
    if args.sync and worktrees.has_worktrees(inst.source_path):
        raise PdvError(f"[{inst.name}] its copy has worktrees (pdv wt list); --sync replaces the .git that "
                       "records them, so remove them first (pdv wt rm)")
    if state == "running" and args.sync:
        raise PdvError(f"[{inst.name}] is running; `pdv ws stop{flag}` first, so --sync does not change files "
                       "under its running services")
    if state == "running" and not args.recreate:
        print(f"[{inst.name}] already running.")
        remotes.follow(ctx, inst)
        if args.db is not None:
            switch_database(ctx, inst, shell, args.db, plan.database)
        if selected is not None:
            print(f"[{inst.name}] note: the service selection applies when the session starts; "
                  f"`pdv ws stop{flag}` first, or pass --recreate.")
        elif args.agentic:
            print(f"[{inst.name}] note: --agentic applies when the session starts; "
                  f"`pdv agent{flag} CLIENT` starts mcp and serena in this one.")
        image_notices(ctx, inst, state)
        if docker.label(inst.container, mounts.LABEL) != mounts.label(extra_mounts):
            print(f"[{inst.name}] note: its container's extra mounts differ from the ones asked for "
                  f"({mounts.label(extra_mounts) or 'none'}); `pdv ws start{flag} --recreate` applies them.")
        missing = [what for what, port in (("browse's relay port", inst.browse_port),
                                           ("the browser service's debugging port", inst.browser_port))
                   if not docker.publishes(inst.container, port)]
        if missing:
            print(f"[{inst.name}] note: its container does not publish {' or '.join(missing)} yet; "
                  f"`pdv ws start{flag} --recreate` adds {'it' if len(missing) == 1 else 'them'} "
                  "(`pdv browser` and the browser service need them).")
        print_info(inst, backend_uri, ctx.has_nrepl_file)
        return tmux.attach(shell, parse_env_args(args.env)) if args.attach else 0

    note = confirm.memory_note(inst.name, confirm.estimate_mb(with_modes(selected, given), profile_name,
                                                              ctx.config))
    if note:
        print(note)
    name, email = host_git_identity(ctx.run, ctx.checkout, args.git_user_name, args.git_user_email)
    if not (name and email):
        print(f"[{inst.name}] warning: host git identity is incomplete (name='{name}', email='{email}'); "
              "commits inside the devenv will fail until you pass --git-user-name and --git-user-email "
              "or set git config user.name and user.email on the host.")

    # Before the container is touched: a refused mode leaves the workspace as it was. The tree is
    # the one the workspace will run, the checkout this start copies when it copies one.
    if given.get("exporter") == "run" and selected and "exporter" in selected:
        try:
            services.refuse_run_mode(ctx.checkout if copy_needed else inst.source_path)
        except PdvError as e:
            raise PdvError(f"[{inst.name}] {e}", 2) from e
    if args.gpu:
        check_gpu(docker)
    image_name = image.name(ctx.host.devenv_tag)
    if not docker.image_exists(image_name) and not docker.pull(image_name).ok:
        raise PdvError(f"could not pull {image_name}")
    network_before = docker.network_id()
    docker.ensure_network()
    reason = recreate_reason(args, docker, inst.container, state, network_before)
    if reason:
        print(f"[{inst.name}] recreating its container ({reason}); its volumes are kept.")
        docker.compose(ctx.compose_instance(n, "down", "-t", "2"))
    else:
        image_notices(ctx, inst, state)
    if copy_needed:
        if not inst.source_path.is_dir() or slots.unfinished(inst.source_path):
            print(f"[{inst.name}] has no copy at {inst.source_path} yet; creating it.")
        workspace.sync(ctx.run, ctx.checkout, inst, ref)
        slots.finish(inst.source_path)
    remotes.follow(ctx, inst)
    want_mcp = args.agentic or (selected is not None and "mcp" in selected)
    flags_text = penpot_flags or ""
    js = config_js.apply(
        inst.source_path, flags_text, configured=flags_configured, agentic=False)
    if js.path and not js.backed_up:
        print(f"[{inst.name}] wrote {config_js.PATH} from PENPOT_FLAGS.")
    if js.backed_up:
        print(f"[{inst.name}] took over {config_js.PATH}; previous file kept as "
              f"{config_js.PATH}.bak"
              + (f"; add to flags: {' '.join(js.dropped)}" if js.dropped else ""))
    if want_mcp and not flags_configured and not js.path:
        # A hand-written config.js keeps its words and gains the one the mcp service needs.
        if config_js.add_words(inst.source_path, ["enable-mcp"]):
            print(f"[{inst.name}] added enable-mcp to {config_js.PATH}'s flags, for the mcp service.")
    config_env.write(inst.source_path, config_env_pairs(plan, inst.name))
    if needs_infra:
        infra.ensure_up(ctx, docker)
    if want_mcp:
        agents.write_mcp_configs(ctx, ctx.run, inst)
    if opencode:
        print(f"[{inst.name}] mounting personal opencode config: {opencode} -> ~/.config/opencode")
    if workdir:
        print(f"[{inst.name}] mounting workdir: {workdir} -> /home/penpot/workdir")
    if bind:
        print(f"[{inst.name}] publishing ports on {bind}")
    if memory_limit:
        print(f"[{inst.name}] memory limit {memory_limit}")
    for m in extra_mounts:
        print(f"[{inst.name}] mounting {m.host} -> {m.target}" + (" (read-only)" if m.readonly else ""))
    mounts_file = mounts.compose_file(devenv_dir.root(inst.source_path) / "run", extra_mounts)

    rootless.ensure_access(docker, workdir or inst.source_path, image_name, inst.name)

    print(f"Starting {inst.name}" + (f" ({services.encode(selected, given).replace(',', ', ') or 'no service'})"
                                     if selected is not None else "")
          + "...")
    if needs_infra:
        infra.ensure_test_database(ctx, docker, inst)
    up = ctx.compose_instance(
        n, "up", "-d", "main",
        opencode_config=opencode, workdir=workdir, gpu=args.gpu, bind=bind, mounts_file=mounts_file)
    if not docker.compose(up).ok:
        raise PdvError(f"[{inst.name}] the container did not start; see the compose output above")
    if memory_limit:
        # Warn, do not fail: rootless Docker may lack cgroup delegation (plan 5.16).
        if not docker.update_memory(inst.container, memory_limit).ok:
            print(f"[{inst.name}] warning: could not set memory limit {memory_limit}; "
                  "rootless Docker may lack cgroup delegation")
    last_start.save(ctx.environ, inst.container, args, docker.container_id(inst.container),
                    start_environ=start_environ(ctx.environ))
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
    # nginx's served checkout lives in the container, the watch's record in the checkout: agree them first.
    devenv_dir.ensure_layout(inst.source_path)
    recipes.install(inst.source_path)
    if not selfcopy.link_in_container(docker, inst.container):
        print(f"[{inst.name}] note: could not put pdv on the container's PATH; "
              f"{selfcopy.CONTAINER_WRAPPER} runs it.")
    served_note = serve.reconcile(DockerShell(docker, inst.container))
    if served_note:
        print(f"[{inst.name}] {served_note}")
    # The session's PENPOT_FLAGS are the resolved ones, config.toml's included, as the image's start read them.
    names = selected if selected is not None else services.plain({**ctx.environ, **dict(session)}, args.agentic)
    once = [("PENPOT_DEVENV_CLEAN_CACHE", args.clean)] if args.clean else []
    services.start_session(docker, inst.container, session, names, inst.source_path,
                           first_in_shell=selected is None, once=once, given=given,
                           status_window=bool(selected))
    print_info(inst, backend_uri, ctx.has_nrepl_file)
    if plan.database:
        from .svc_status import session_note
        print(f"\n{session_note(inst.name, plan.database)}; the seed's logins and the agent's token "
              "go to .devenv/agent.json once the backend answers.")

    if args.attach:
        print(f"[{inst.name}] waiting for the tmux session...")
        # Container may have been recreated; use a fresh shell handle.
        shell = DockerShell(docker, inst.container)
        if not tmux.wait_session(shell):
            raise PdvError(f"[{inst.name}] the tmux session did not appear within 120 s")
        return tmux.attach(shell, parse_env_args(args.env))
    return 0


COMMAND = Command(
    path=("ws", "start"),
    summary="bring one workspace up",
    description="Bring one workspace up: the shared infra, the workspace's container, and its tmux session.\n"
                "With --services LIST, only those services start (item 1.8); an empty LIST starts none.\n"
                "With --profile NAME, the shipped profile's services start (`pdv profiles list`);\n"
                "--with / --without adjust that list. Not combined with --services.\n"
                "With no --services/--profile, [ws.N], or [defaults] profile or services, in config.toml applies.\n"
                "[container] workdir and opencode_config apply like --workdir / --opencode-config.\n"
                "With --backend-uri URL and a selection without a local backend, nginx proxies\n"
                "API traffic to that deployed backend and no local backend window starts.\n"
                "pdv opens the windows itself, those of the image's start when no list is given, and\n"
                "runs its own watch scripts while the branch's watch recipe is develop's.\n"
                "Returns once the session is started, and prints the workspace's URLs.\n\n"
                "--ws new takes the lowest slot never used (no folder, container or home volume),\n"
                "after it says what the start costs and you confirm; with no terminal it starts\n"
                "nothing, and --yes answers for a script. Every start says, in one line, when its\n"
                "estimated memory is more than the host has available, and starts anyway.",
    run=run,
    arguments=arguments,
    order=1,
)
