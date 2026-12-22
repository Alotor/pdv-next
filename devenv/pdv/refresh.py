"""A service start follows the developer's file (D76).

`pdv ws start` resolves `~/.config/pdv/config.toml` into the session's
environment and `config.env`. A later `pdv svc start`, `restart` or `ensure`
from the host resolves it again, with the options and environment that start
recorded (`last_start`): a heap or a flag changed in the file reaches the
service started next. tmux gives a new window the server's environment, so the
changed values go there too. Inside the container the file cannot be seen, and
`config.env` stays as the start wrote it.

The frontend's `config.js` follows the flags at the same moments, and the mcp
service adds `enable-mcp` to it on either side (D58). The page reads the line
when it loads, so open tabs need a reload (spike 0.30).
"""

import argparse
import sys
from pathlib import Path

from . import config, config_env, config_js, last_start, services, tmux


DATABASE_KEYS = (config.DATABASE_KEY,) + config.DATABASE_VARIABLES


def refreshed(key: str) -> bool:
    """The keys a later start may change: the flags, the database and pdv's settings, not the selection."""
    return (key in ("PENPOT_FLAGS",) + config.DATABASE_VARIABLES
            or (key.startswith("PENPOT_DEVENV_") and key != services.VARIABLE))


def _start_args(kept: dict, environ):
    from .commands import ws_start

    parser = argparse.ArgumentParser(add_help=False)
    ws_start.arguments(parser)
    args = parser.parse_args([])
    last_start.fill(args, environ, kept)
    return args


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def reload_note(inst, uri: str | None) -> str:
    where = f" of {uri}" if uri else ""
    return f"[{inst.name}] {config_js.PATH} changed: reload the open Penpot tabs{where} for the new flags."


def before_start(ctx, inst, shell, names: list[str], stream=None) -> list[str]:
    """Bring config.env, the session's environment and config.js up to date before `names` start.

    Returns the lines it printed, for tests.
    """
    printed: list[str] = []

    def say(line: str) -> None:
        print(line, file=stream or sys.stdout)
        printed.append(line)

    if ctx.in_container:
        if "mcp" in names and config_js.add_words(inst.source_path, ["enable-mcp"]):
            say(reload_note(inst, None))
        return printed

    container_id = ctx.docker.container_id(inst.container)
    recorded = last_start.load_environ(ctx.environ, inst.container, container_id)
    if recorded is None:
        # A container started before pdv kept its environment, or by manage.sh.
        if "mcp" in names and config_js.add_words(inst.source_path, ["enable-mcp"]):
            say(reload_note(inst, inst.public_uri))
        return printed
    environ = {k: v for k, v in ctx.environ.items()
               if not (k.startswith("PENPOT_DEVENV_") or k == "PENPOT_FLAGS")}
    environ.update(recorded)
    kept = last_start.load(ctx.environ, inst.container, container_id)
    args = _start_args(kept, environ)

    from .commands import ws_start

    running = list(services.windows_by_service(shell) or {})
    plan = ws_start.plan_session(ctx.config, args, inst.n, environ,
                                 extra_services=running + [n for n in names if n not in running])

    path = config_env.path_for(inst.source_path)
    old_text = _read(path)
    old = dict(config_env.parse(old_text)) if old_text is not None else {}
    new = dict(ws_start.config_env_pairs(plan, inst.name))
    # The start's selection and its other keys stay as it wrote them.
    # The database moves with the backend: a start of another service leaves it as it is.
    follows = refreshed if "backend" in names else (
        lambda k: refreshed(k) and k not in DATABASE_KEYS)
    merged = {k: v for k, v in old.items() if not follows(k)}
    merged.update({k: v for k, v in new.items() if follows(k)})
    changed = sorted(k for k in set(old) | set(merged) if follows(k) and old.get(k) != merged.get(k))
    if changed and old_text is not None:
        config_env.write(inst.source_path, list(merged.items()))
        for key in changed:
            if key in merged:
                tmux.set_environment(shell, key, merged[key])
            else:
                tmux.unset_environment(shell, key)
        for key in changed:
            say(f"[{inst.name}] setting {key}: {old.get(key, '(unset)')} -> {merged.get(key, '(unset)')}")

    if "frontend" in names or "mcp" in names:
        js_path = inst.source_path / config_js.PATH
        before = _read(js_path)
        js = config_js.apply(inst.source_path, plan.penpot_flags or "",
                             configured=plan.flags_configured, agentic=False)
        if js.backed_up:
            say(f"[{inst.name}] took over {config_js.PATH}; previous file kept as {config_js.PATH}.bak"
                + (f"; add to flags: {' '.join(js.dropped)}" if js.dropped else ""))
        if "mcp" in names and not plan.flags_configured:
            config_js.add_words(inst.source_path, ["enable-mcp"])
        if before is not None and _read(js_path) != before:
            say(reload_note(inst, inst.public_uri))
    return printed
