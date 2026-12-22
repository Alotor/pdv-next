"""The developer's `~/.config/pdv/config.toml` (phase 4B).

Reads profiles, flags, heaps / clean_cache, [container] workdir / opencode_config /
memory / bind, and [ws.N] overrides. Modes come later.
"""

from __future__ import annotations

import os
import re
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

_DEFAULTS_KEYS = frozenset({"profile", "services", "flags", "backend_uri", "database"})
_PROFILE_KEYS = frozenset({"services", "flags", "backend_uri", "database"})
_CONTAINER_KEYS = frozenset({"workdir", "opencode_config", "memory", "bind", "mounts"})
# What [profile.NAME].container and [ws.N].container may set.
_NESTED_CONTAINER_KEYS = frozenset({"mounts"})
_WS_BARE_KEYS = frozenset({"profile", "services", "flags", "backend_uri", "database"})
_FRONTEND_KEYS = frozenset({"shadow_heap", "clean_cache"})
_BACKEND_KEYS = frozenset({"heap"})
_EXPORTER_KEYS = frozenset({"shadow_heap"})
_TESTS_KEYS = frozenset({"heap", "max_parallel"})
_WS_NESTED = {
    "frontend": _FRONTEND_KEYS,
    "backend": _BACKEND_KEYS,
    "exporter": _EXPORTER_KEYS,
    "tests": _TESTS_KEYS,
}
_AGENTS_KEYS = frozenset({"default_profile"})
# The tables of the file; [pdv] is the launcher's (its `repo`), read there.
_TABLES = frozenset({"pdv", "defaults", "profile", "ws", "container", "frontend", "backend",
                     "exporter", "tests", "agents"})
# A database a workspace may use, and its bucket (`_` written `-`): S3 wants 3 characters or more.
_DATABASE_RE = re.compile(r"^[a-z][a-z0-9_]{1,38}[a-z0-9]$")
_RESERVED_DATABASES = frozenset({"penpot", "postgres", "template0", "template1", "penpot_nexus", "penpot_test"})
_HEAP_RE = re.compile(r"^\d+[kKmMgGtT]?$")
_CLEAN_VALUES = frozenset({"always", "auto", "never"})
_BIND_RE = re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}$")
_DEFAULT_BIND = "0.0.0.0"

# config.toml key → PENPOT_DEVENV_* variable
ENV_KEYS = {
    "frontend.shadow_heap": "PENPOT_DEVENV_FRONTEND_HEAP",
    "exporter.shadow_heap": "PENPOT_DEVENV_EXPORTER_HEAP",
    "backend.heap": "PENPOT_DEVENV_BACKEND_HEAP",
    "tests.heap": "PENPOT_DEVENV_TEST_HEAP",
    "tests.max_parallel": "PENPOT_DEVENV_TEST_MAX_PARALLEL",
    "frontend.clean_cache": "PENPOT_DEVENV_CLEAN_CACHE",
}
# Defaults shown by `pdv config` that pdv does not send: run-tests applies its own.
_SCRIPT_DEFAULTS = {"PENPOT_DEVENV_TEST_MAX_PARALLEL": "2"}


def _error(message: str, status: int = 2):
    from .command import PdvError
    raise PdvError(message, status)


@dataclass(frozen=True)
class Resources:
    """Heap and cache settings from one layer (section, profile or [ws.N])."""

    frontend_heap: str | None = None
    exporter_heap: str | None = None
    backend_heap: str | None = None
    test_heap: str | None = None
    test_max_parallel: str | None = None
    clean_cache: str | None = None

    def merge(self, over: Resources) -> Resources:
        """`over` wins where it sets a value."""
        return Resources(
            frontend_heap=over.frontend_heap if over.frontend_heap is not None else self.frontend_heap,
            exporter_heap=over.exporter_heap if over.exporter_heap is not None else self.exporter_heap,
            backend_heap=over.backend_heap if over.backend_heap is not None else self.backend_heap,
            test_heap=over.test_heap if over.test_heap is not None else self.test_heap,
            test_max_parallel=(over.test_max_parallel if over.test_max_parallel is not None
                               else self.test_max_parallel),
            clean_cache=over.clean_cache if over.clean_cache is not None else self.clean_cache,
        )

    def any_set(self) -> bool:
        return any(v is not None for v in (
            self.frontend_heap, self.exporter_heap, self.backend_heap,
            self.test_heap, self.test_max_parallel, self.clean_cache))


@dataclass(frozen=True)
class ProfileOverride:
    services: tuple[str, ...] | None = None  # None = keep shipped services
    flags: tuple[str, ...] = ()
    resources: Resources = field(default_factory=Resources)
    backend_uri: str | None = None
    mounts: tuple = ()  # of mounts.Mount
    database: str | None = None


@dataclass(frozen=True)
class WorkspaceOverride:
    profile: str | None = None
    services: tuple[str, ...] | None = None
    flags: tuple[str, ...] = ()
    resources: Resources = field(default_factory=Resources)
    backend_uri: str | None = None
    mounts: tuple = ()  # of mounts.Mount
    database: str | None = None


@dataclass(frozen=True)
class DeveloperConfig:
    """Settings from the developer's file that this cut understands."""

    path: Path | None = None
    default_profile: str | None = None
    default_services: tuple[str, ...] | None = None  # [defaults] services, instead of a profile
    default_flags: tuple[str, ...] = ()
    profile_overrides: dict[str, ProfileOverride] = field(default_factory=dict)
    resources: Resources = field(default_factory=Resources)
    workdir: str | None = None
    opencode_config: str | None = None
    memory: str | None = None
    bind: str | None = None
    workspaces: dict[int, WorkspaceOverride] = field(default_factory=dict)
    backend_uri: str | None = None  # [defaults] backend_uri
    agent_profile: str | None = None  # [agents] default_profile
    mounts: tuple = ()  # [container] mounts, of mounts.Mount
    database: str | None = None  # [defaults] database

    @property
    def profile_services(self) -> dict[str, tuple[str, ...]]:
        """Services overrides only (for profiles that set them). Kept for older tests."""
        return {n: o.services for n, o in self.profile_overrides.items()
                if o.services is not None}


@dataclass(frozen=True)
class Setting:
    """One resolved value and where it came from."""

    value: str | None
    source: str  # default | config | flag | env | none | …


@dataclass(frozen=True)
class Resolved:
    """What `pdv config` and `ws start` agree on for one workspace."""

    profile: Setting
    services: Setting  # comma list, "" for none, or None for plain image start
    flags: Setting  # space-separated, or None / ""
    frontend_heap: Setting
    exporter_heap: Setting
    backend_heap: Setting
    test_heap: Setting
    test_max_parallel: Setting
    clean_cache: Setting
    memory: Setting
    bind: Setting
    workdir: Setting
    opencode_config: Setting
    backend_uri: Setting = Setting(None, "none")
    agent_profile: Setting = Setting("agent", "default")
    mounts: tuple = ()  # of mounts.Mount, each with its source
    database: Setting = Setting("shared", "default")

    def as_dict(self) -> dict:
        def row(s: Setting) -> dict:
            return {"value": s.value, "source": s.source}

        return {
            "profile": row(self.profile),
            "services": row(self.services),
            "flags": row(self.flags),
            "frontend.shadow_heap": row(self.frontend_heap),
            "exporter.shadow_heap": row(self.exporter_heap),
            "backend.heap": row(self.backend_heap),
            "tests.heap": row(self.test_heap),
            "tests.max_parallel": row(self.test_max_parallel),
            "frontend.clean_cache": row(self.clean_cache),
            "container.memory": row(self.memory),
            "container.bind": row(self.bind),
            "workdir": row(self.workdir),
            "opencode_config": row(self.opencode_config),
            "backend_uri": row(self.backend_uri),
            "agents.default_profile": row(self.agent_profile),
            "database": row(self.database),
            "container.mounts": [{"value": m.text, "source": m.source} for m in self.mounts],
        }


def config_path(environ: Mapping[str, str]) -> Path:
    base = environ.get("XDG_CONFIG_HOME") or os.path.join(
        environ.get("HOME", "~"), ".config")
    return Path(base).expanduser() / "pdv" / "config.toml"


def _require_string(path: Path, where: str, value) -> str:
    if not isinstance(value, str) or not value.strip():
        _error(f"{path}: {where} must be a non-empty string")
    return value.strip()


def _require_heap(path: Path, where: str, value) -> str:
    text = _require_string(path, where, value)
    if not _HEAP_RE.match(text):
        _error(f"{path}: {where} must look like a JVM size (e.g. 1152m, 2g), got '{text}'")
    return text


def _require_clean(path: Path, where: str, value) -> str:
    text = _require_string(path, where, value)
    if text not in _CLEAN_VALUES:
        _error(f"{path}: {where} must be one of {', '.join(sorted(_CLEAN_VALUES))}, got '{text}'")
    return text


def _require_bind(path: Path, where: str, value) -> str:
    text = _require_string(path, where, value)
    if not _BIND_RE.match(text):
        _error(f"{path}: {where} must be an IPv4 address (e.g. 127.0.0.1), got '{text}'")
    return text


def _require_uri(path: Path, where: str, value) -> str:
    from .command import PdvError
    from .remote_backend import normalize_uri

    text = _require_string(path, where, value)
    try:
        return normalize_uri(text)
    except PdvError:
        _error(f"{path}: {where} must be an origin like https://hourly.penpot.dev, got '{text}'")


def database_problem(value: str) -> str | None:
    """Why `value` cannot name a workspace's database (section 5.14, D78); None when it can."""
    if value in ("shared", "own"):
        return None
    if value in _RESERVED_DATABASES or value.startswith("penpot_test_"):
        return f"'{value}' is not a workspace's database: Penpot or Postgres uses that name"
    if not _DATABASE_RE.fullmatch(value):
        return (f"'{value}' is not a database name pdv makes: 3 to 40 of a-z, 0-9 and _, "
                "starting with a letter and not ending in _ (or shared, or own)")
    return None


def _require_database(path: Path, where: str, value) -> str:
    text = _require_string(path, where, value)
    problem = database_problem(text)
    if problem:
        _error(f"{path}: {where}: {problem}")
    return text


def _require_services(path: Path, where: str, value) -> tuple[str, ...]:
    if not isinstance(value, list) or any(not isinstance(s, str) for s in value):
        _error(f"{path}: {where} must be a list of strings")
    from . import services
    from .command import PdvError
    try:
        names, given, remote = services.start_tokens(value)
        return tuple(services.tokens(names, given) + (["backend:remote"] if remote else []))
    except PdvError as e:
        _error(f"{path}: {where}: {e}", e.status)


def _require_flags(path: Path, where: str, value) -> tuple[str, ...]:
    if not isinstance(value, list) or any(not isinstance(s, str) for s in value):
        _error(f"{path}: {where} must be a list of strings")
    out: list[str] = []
    for raw in value:
        word = raw.strip()
        if not word:
            _error(f"{path}: {where} must not contain an empty string")
        if not (word.startswith("enable-") or word.startswith("disable-")):
            _error(f"{path}: {where}: '{word}' must start with enable- or disable-")
        out.append(word)
    return tuple(out)


def _require_mounts(path: Path, where: str, value, source: str, home: str) -> tuple:
    from .mounts import MountError, parse
    if not isinstance(value, list) or any(not isinstance(s, str) for s in value):
        _error(f"{path}: {where} must be a list of strings HOST[:CONTAINER][:ro]")
    out = []
    for spec in value:
        try:
            out.append(parse(spec, source, home))
        except MountError as e:
            _error(f"{path}: {where}: {e}")
    return tuple(out)


def _nested_container(path: Path, where: str, body, source: str, home: str) -> tuple:
    """`container.mounts` of a profile or [ws.N]: the one container key they may set."""
    if not isinstance(body, dict):
        _error(f"{path}: {where} must be a table")
    unknown = sorted(set(body) - _NESTED_CONTAINER_KEYS)
    if unknown:
        _error(f"{path}: unknown key{'s' if len(unknown) > 1 else ''} in {where}: {', '.join(unknown)} "
               f"(known: {', '.join(sorted(_NESTED_CONTAINER_KEYS))}; the others are [container]'s alone)")
    return _require_mounts(path, f"{where} mounts", body.get("mounts", []), source, home)


def _parse_resources(path: Path, prefix: str, section: str, body: dict,
                     known: frozenset[str]) -> Resources:
    unknown = sorted(set(body) - known)
    if unknown:
        _error(
            f"{path}: unknown key{'s' if len(unknown) > 1 else ''} in {prefix}: "
            f"{', '.join(unknown)} (known: {', '.join(sorted(known))})")
    kwargs: dict[str, str] = {}
    if section == "frontend":
        if "shadow_heap" in body:
            kwargs["frontend_heap"] = _require_heap(
                path, f"{prefix} shadow_heap", body["shadow_heap"])
        if "clean_cache" in body:
            kwargs["clean_cache"] = _require_clean(
                path, f"{prefix} clean_cache", body["clean_cache"])
    elif section == "exporter":
        if "shadow_heap" in body:
            kwargs["exporter_heap"] = _require_heap(
                path, f"{prefix} shadow_heap", body["shadow_heap"])
    elif section == "backend":
        if "heap" in body:
            kwargs["backend_heap"] = _require_heap(path, f"{prefix} heap", body["heap"])
    elif section == "tests":
        if "heap" in body:
            kwargs["test_heap"] = _require_heap(path, f"{prefix} heap", body["heap"])
        if "max_parallel" in body:
            value = body["max_parallel"]
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                _error(f"{path}: {prefix} max_parallel must be a whole number of 1 or more, not {value!r}")
            kwargs["test_max_parallel"] = str(value)
    return Resources(**kwargs)


def _merge_section(path: Path, data: dict, name: str, known: frozenset[str],
                   into: Resources) -> Resources:
    body = data.get(name)
    if body is None:
        return into
    if not isinstance(body, dict):
        _error(f"{path}: [{name}] must be a table")
    return into.merge(_parse_resources(path, f"[{name}]", name, body, known))


def load(environ: Mapping[str, str]) -> DeveloperConfig:
    """Read known keys from the developer's file; missing file → empty config."""
    path = config_path(environ)
    if not path.is_file():
        return DeveloperConfig()
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, OSError) as e:
        _error(f"cannot read {path}: {e}")
    if not isinstance(data, dict):
        _error(f"{path}: expected a TOML table at the root")

    from .profiles import SHIPPED

    home = environ.get("HOME") or str(Path.home())
    unknown = sorted(set(data) - _TABLES)
    if unknown:
        _error(
            f"{path}: unknown table{'s' if len(unknown) > 1 else ''} or key"
            f"{'s' if len(unknown) > 1 else ''} at the top: {', '.join(unknown)} "
            f"(known: {', '.join(f'[{t}]' for t in sorted(_TABLES))})")

    default_profile = None
    default_services: tuple[str, ...] | None = None
    default_flags: tuple[str, ...] = ()
    default_uri = default_database = None
    defaults = data.get("defaults")
    if defaults is not None:
        if not isinstance(defaults, dict):
            _error(f"{path}: [defaults] must be a table")
        unknown = sorted(set(defaults) - _DEFAULTS_KEYS)
        if unknown:
            _error(
                f"{path}: unknown key{'s' if len(unknown) > 1 else ''} in [defaults]: "
                f"{', '.join(unknown)} (known: {', '.join(sorted(_DEFAULTS_KEYS))})")
        if "profile" in defaults:
            default_profile = _require_string(path, "[defaults] profile", defaults["profile"])
        if "services" in defaults:
            default_services = _require_services(path, "[defaults] services", defaults["services"])
        if default_profile is not None and default_services is not None:
            _error(f"{path}: [defaults] cannot set both profile and services")
        if "flags" in defaults:
            default_flags = _require_flags(path, "[defaults] flags", defaults["flags"])
        if "backend_uri" in defaults:
            default_uri = _require_uri(path, "[defaults] backend_uri", defaults["backend_uri"])
        if "database" in defaults:
            default_database = _require_database(path, "[defaults] database", defaults["database"])

    profile_overrides: dict[str, ProfileOverride] = {}
    raw_profiles = data.get("profile")
    if raw_profiles is not None:
        if not isinstance(raw_profiles, dict):
            _error(f"{path}: [profile.*] must be tables")
        for name, body in raw_profiles.items():
            if not isinstance(name, str) or not name.strip():
                _error(f"{path}: profile name must be a non-empty string")
            name = name.strip()
            if not isinstance(body, dict):
                _error(f"{path}: [profile.{name}] must be a table")
            # Nested resource tables under a profile, plus bare services/flags.
            bare = {k: v for k, v in body.items() if k in _PROFILE_KEYS}
            nested = {k: v for k, v in body.items() if k in _WS_NESTED}
            unknown = sorted(set(body) - _PROFILE_KEYS - frozenset(_WS_NESTED) - {"container"})
            if unknown:
                _error(
                    f"{path}: unknown key{'s' if len(unknown) > 1 else ''} in "
                    f"[profile.{name}]: {', '.join(unknown)}")
            svc = flags = uri = pdb = None
            if "database" in bare:
                pdb = _require_database(path, f"[profile.{name}] database", bare["database"])
            if "backend_uri" in bare:
                uri = _require_uri(path, f"[profile.{name}] backend_uri", bare["backend_uri"])
            if "services" in bare:
                svc = _require_services(path, f"[profile.{name}] services", bare["services"])
            if "flags" in bare:
                flags = _require_flags(path, f"[profile.{name}] flags", bare["flags"])
            res = Resources()
            for section, known in _WS_NESTED.items():
                if section not in nested:
                    continue
                sub = nested[section]
                if not isinstance(sub, dict):
                    _error(f"{path}: [profile.{name}.{section}] must be a table")
                res = res.merge(_parse_resources(
                    path, f"[profile.{name}.{section}]", section, sub, known))
            pmounts = ()
            if "container" in body:
                pmounts = _nested_container(path, f"[profile.{name}.container]", body["container"],
                                            f"config [profile.{name}]", home)
            if (svc is None and flags is None and not res.any_set() and uri is None and not pmounts
                    and pdb is None):
                _error(f"{path}: [profile.{name}] needs services, flags, backend_uri, database, mounts "
                       "or a resource key")
            if svc is None and name not in SHIPPED:
                _error(
                    f"{path}: [profile.{name}] needs a services list "
                    "(a new profile cannot omit services)")
            profile_overrides[name] = ProfileOverride(
                services=svc, flags=flags or (), resources=res, backend_uri=uri, mounts=pmounts,
                database=pdb)

    resources = Resources()
    resources = _merge_section(path, data, "frontend", _FRONTEND_KEYS, resources)
    resources = _merge_section(path, data, "backend", _BACKEND_KEYS, resources)
    resources = _merge_section(path, data, "exporter", _EXPORTER_KEYS, resources)
    resources = _merge_section(path, data, "tests", _TESTS_KEYS, resources)

    workdir = opencode_config = memory = bind = None
    container_mounts: tuple = ()
    container = data.get("container")
    if container is not None:
        if not isinstance(container, dict):
            _error(f"{path}: [container] must be a table")
        unknown = sorted(set(container) - _CONTAINER_KEYS)
        if unknown:
            _error(
                f"{path}: unknown key{'s' if len(unknown) > 1 else ''} in [container]: "
                f"{', '.join(unknown)} (known: {', '.join(sorted(_CONTAINER_KEYS))})")
        if "workdir" in container:
            workdir = _require_string(path, "[container] workdir", container["workdir"])
        if "opencode_config" in container:
            opencode_config = _require_string(
                path, "[container] opencode_config", container["opencode_config"])
        if "memory" in container:
            memory = _require_heap(path, "[container] memory", container["memory"])
        if "bind" in container:
            bind = _require_bind(path, "[container] bind", container["bind"])
        if "mounts" in container:
            container_mounts = _require_mounts(path, "[container] mounts", container["mounts"],
                                               "config [container]", home)

    launcher = data.get("pdv")
    if launcher is not None:
        if not isinstance(launcher, dict):
            _error(f"{path}: [pdv] must be a table")
        unknown = sorted(set(launcher) - {"repo"})
        if unknown:
            _error(f"{path}: unknown key{'s' if len(unknown) > 1 else ''} in [pdv]: "
                   f"{', '.join(unknown)} (known: repo)")

    agent_profile = None
    agents = data.get("agents")
    if agents is not None:
        if not isinstance(agents, dict):
            _error(f"{path}: [agents] must be a table")
        unknown = sorted(set(agents) - _AGENTS_KEYS)
        if unknown:
            _error(
                f"{path}: unknown key{'s' if len(unknown) > 1 else ''} in [agents]: "
                f"{', '.join(unknown)} (known: {', '.join(sorted(_AGENTS_KEYS))})")
        if "default_profile" in agents:
            agent_profile = _require_string(
                path, "[agents] default_profile", agents["default_profile"])
            if agent_profile not in SHIPPED and agent_profile not in profile_overrides:
                _error(f"{path}: [agents] default_profile: no profile named '{agent_profile}'")

    workspaces: dict[int, WorkspaceOverride] = {}
    raw_ws = data.get("ws")
    if raw_ws is not None:
        if not isinstance(raw_ws, dict):
            _error(f"{path}: [ws.N] must be tables")
        for key, body in raw_ws.items():
            text = str(key)
            if not text.isdigit():
                _error(f"{path}: unknown workspace table [ws.{key}] (expected [ws.N])")
            n = int(text)
            if not isinstance(body, dict):
                _error(f"{path}: [ws.{n}] must be a table")
            unknown = sorted(set(body) - _WS_BARE_KEYS - frozenset(_WS_NESTED) - {"container"})
            if unknown:
                _error(
                    f"{path}: unknown key{'s' if len(unknown) > 1 else ''} in [ws.{n}]: "
                    f"{', '.join(unknown)}")
            prof = svc = uri = wdb = None
            flags: tuple[str, ...] = ()
            if "database" in body:
                wdb = _require_database(path, f"[ws.{n}] database", body["database"])
            if "backend_uri" in body:
                uri = _require_uri(path, f"[ws.{n}] backend_uri", body["backend_uri"])
            if "profile" in body:
                prof = _require_string(path, f"[ws.{n}] profile", body["profile"])
            if "services" in body:
                svc = _require_services(path, f"[ws.{n}] services", body["services"])
            if "flags" in body:
                flags = _require_flags(path, f"[ws.{n}] flags", body["flags"])
            res = Resources()
            for section, known in _WS_NESTED.items():
                if section not in body:
                    continue
                sub = body[section]
                if not isinstance(sub, dict):
                    _error(f"{path}: [ws.{n}.{section}] must be a table")
                res = res.merge(_parse_resources(
                    path, f"[ws.{n}.{section}]", section, sub, known))
            if prof is not None and svc is not None:
                _error(f"{path}: [ws.{n}] cannot set both profile and services")
            wmounts = ()
            if "container" in body:
                wmounts = _nested_container(path, f"[ws.{n}.container]", body["container"],
                                            f"config [ws.{n}]", home)
            if (prof is None and svc is None and not flags and not res.any_set() and uri is None
                    and not wmounts and wdb is None):
                _error(f"{path}: [ws.{n}] needs profile, services, flags, backend_uri, database, mounts "
                       "or a resource key")
            workspaces[n] = WorkspaceOverride(
                profile=prof, services=svc, flags=flags, resources=res, backend_uri=uri, mounts=wmounts,
                database=wdb)

    return DeveloperConfig(
        path=path,
        default_profile=default_profile,
        default_services=default_services,
        default_flags=default_flags,
        profile_overrides=profile_overrides,
        resources=resources,
        workdir=workdir,
        opencode_config=opencode_config,
        memory=memory,
        bind=bind,
        workspaces=workspaces,
        backend_uri=default_uri,
        agent_profile=agent_profile,
        mounts=container_mounts,
        database=default_database,
    )


def services_for_workspace(dev: DeveloperConfig, n: int) -> tuple[list[str] | None, str | None, str]:
    """Service list from config for wsN, if any.

    Returns (names or None for plain start, profile name or None, source label).
    """
    from . import profiles

    over = dev.workspaces.get(n)
    if over is not None and (over.profile is not None or over.services is not None):
        src = f"config [ws.{n}]"
        if over.services is not None:
            return list(over.services), None, src
        assert over.profile is not None
        return list(profiles.get(over.profile, dev).services), over.profile, src
    if dev.default_services is not None:
        return list(dev.default_services), None, "config [defaults]"
    if dev.default_profile:
        return (list(profiles.get(dev.default_profile, dev).services),
                dev.default_profile, "config [defaults]")
    return None, None, "default"


def resolve_paths(dev: DeveloperConfig, n: int = 0, *, workdir_flag: str | None = None,
                  opencode_flag: str | None = None) -> tuple[Setting, Setting]:
    """workdir (ws0 only) and opencode_config: flag wins over [container]."""
    if workdir_flag is not None:
        workdir = Setting(workdir_flag, "flag")
    elif n == 0 and dev.workdir is not None:
        workdir = Setting(dev.workdir, "config [container]")
    else:
        workdir = Setting(None, "none")

    if opencode_flag is not None:
        opencode = Setting(opencode_flag, "flag")
    elif dev.opencode_config is not None:
        opencode = Setting(dev.opencode_config, "config [container]")
    else:
        opencode = Setting(None, "none")
    return workdir, opencode


def resolve_backend_uri(dev: DeveloperConfig, n: int = 0, flag: str | None = None,
                        profile_name: str | None = None) -> Setting:
    """The deployed backend for `backend:remote`: the flag, [ws.N], the profile, [defaults]."""
    from .remote_backend import normalize_uri

    if flag:
        return Setting(normalize_uri(flag), "flag")
    over = dev.workspaces.get(n)
    if over is not None and over.backend_uri is not None:
        return Setting(over.backend_uri, f"config [ws.{n}]")
    prof = dev.profile_overrides.get(profile_name) if profile_name else None
    if prof is not None and prof.backend_uri is not None:
        return Setting(prof.backend_uri, f"config [profile.{profile_name}]")
    if dev.backend_uri is not None:
        return Setting(dev.backend_uri, "config [defaults]")
    return Setting(None, "none")


def resolve_database(dev: DeveloperConfig, n: int = 0, *, profile_name: str | None = None,
                     flag: str | None = None) -> Setting:
    """The workspace's database: `--db`, [ws.N], the profile in use, [defaults], else shared (D78)."""
    from .command import PdvError

    if flag is not None:
        problem = database_problem(flag)
        if problem:
            raise PdvError(f"--db {flag}: {problem}", 2)
        return Setting(flag, "flag")
    over = dev.workspaces.get(n)
    if over is not None and over.database is not None:
        return Setting(over.database, f"config [ws.{n}]")
    prof = dev.profile_overrides.get(profile_name) if profile_name else None
    if prof is not None and prof.database is not None:
        return Setting(prof.database, f"config [profile.{profile_name}]")
    if dev.database is not None:
        return Setting(dev.database, "config [defaults]")
    return Setting("shared", "default")


def database_name(value: str | None, n: int) -> str | None:
    """The Postgres database `value` stands for in wsN; None for the shared one."""
    if value in (None, "", "shared"):
        return None
    return f"penpot_ws{n}" if value == "own" else value


def bucket_name(database: str) -> str:
    return database.replace("_", "-")


# The session's variables for a database of the workspace's own; none for the shared one.
DATABASE_KEY = "PENPOT_DEVENV_DATABASE"
DATABASE_VARIABLES = ("PENPOT_DATABASE_URI", "PENPOT_OBJECTS_STORAGE_S3_BUCKET", "PENPOT_DB_NAME")


def database_pairs(database: str | None) -> list[tuple[str, str]]:
    if database is None:
        return []
    return [(DATABASE_KEY, database),
            ("PENPOT_DATABASE_URI", f"postgresql://postgres/{database}"),
            ("PENPOT_OBJECTS_STORAGE_S3_BUCKET", bucket_name(database)),
            ("PENPOT_DB_NAME", database)]


def resolve_container(dev: DeveloperConfig) -> tuple[Setting, Setting]:
    """[container] memory and bind (default bind is all interfaces)."""
    if dev.memory is not None:
        memory = Setting(dev.memory, "config [container]")
    else:
        memory = Setting(None, "none")
    if dev.bind is not None:
        bind = Setting(dev.bind, "config [container]")
    else:
        bind = Setting(_DEFAULT_BIND, "default")
    return memory, bind


def resolve_mounts(dev: DeveloperConfig, n: int = 0, *, profile_name: str | None = None,
                   flag_specs: Sequence[str] = (), home: str | None = None) -> list:
    """The extra mounts for wsN: [container], the profile in use, [ws.N], then the flags (D63).

    Raises PdvError (status 2) for a flag pdv refuses or two mounts on one target.
    """
    from .command import PdvError
    from .mounts import MountError, check_targets, parse

    out = list(dev.mounts)
    prof = dev.profile_overrides.get(profile_name) if profile_name else None
    if prof is not None:
        out += list(prof.mounts)
    ws = dev.workspaces.get(n)
    if ws is not None:
        out += list(ws.mounts)
    for spec in flag_specs:
        try:
            out.append(parse(spec, "flag", home or str(Path.home())))
        except MountError as e:
            raise PdvError(f"--mount {spec}: {e}", 2) from None
    try:
        check_targets(out)
    except MountError as e:
        raise PdvError(str(e), 2) from None
    return out


def resolve_flags(dev: DeveloperConfig, n: int, *,
                  profile_name: str | None = None,
                  service_names: Sequence[str] | None = None,
                  agentic: bool = False,
                  environ: Mapping[str, str] | None = None) -> tuple[Setting, bool]:
    """Joined Penpot flags for one workspace.

    Returns (setting, configured). `configured` is true when a flags key of
    config.toml contributes, so config.js may be taken over. The mcp service
    (or --agentic) adds enable-mcp to the words, and leaves a hand-written
    config.js to `config_js.add_words`.
    """
    from . import profiles

    environ = environ or {}
    words: list[str] = []
    parts: list[str] = []
    configured = False

    if dev.default_flags:
        words.extend(dev.default_flags)
        parts.append("[defaults]")
        configured = True

    if profile_name:
        p = profiles.get(profile_name, dev)
        if p.flags:
            words.extend(p.flags)
            parts.append(f"[profile.{profile_name}]")
            configured = True

    over = dev.workspaces.get(n)
    if over and over.flags:
        words.extend(over.flags)
        parts.append(f"[ws.{n}]")
        configured = True

    names = list(service_names or [])
    if agentic or "mcp" in names:
        if "enable-mcp" not in words:
            words.append("enable-mcp")
        parts.append("mcp")

    env_words = environ.get("PENPOT_FLAGS", "").split()
    if env_words:
        words.extend(env_words)
        parts.append("env")

    if not words:
        return Setting(None, "none"), False
    if parts == ["mcp"]:
        source = "service mcp"
    elif parts == ["env"]:
        source = "env"
    else:
        config_parts = [p for p in parts if p not in ("mcp", "env")]
        bits = []
        if config_parts:
            bits.append("config " + "+".join(config_parts))
        if "mcp" in parts:
            bits.append("mcp")
        if "env" in parts:
            bits.append("env")
        source = "+".join(bits)
    return Setting(" ".join(words), source), configured


def _resource_layers(dev: DeveloperConfig, n: int,
                     profile_name: str | None) -> list[tuple[str, Resources]]:
    """Layers that contribute resources, later wins."""
    from . import profiles

    layers: list[tuple[str, Resources]] = []
    if dev.resources.any_set():
        layers.append(("config", dev.resources))
    if profile_name:
        over = dev.profile_overrides.get(profile_name)
        if over and over.resources.any_set():
            layers.append((f"config [profile.{profile_name}]", over.resources))
        elif profile_name in profiles.SHIPPED:
            pass
    ws = dev.workspaces.get(n)
    if ws and ws.resources.any_set():
        layers.append((f"config [ws.{n}]", ws.resources))
    return layers


def resolve_resources(dev: DeveloperConfig, n: int = 0, *,
                      profile_name: str | None = None,
                      clean_flag: str | None = None,
                      environ: Mapping[str, str] | None = None) -> dict[str, Setting]:
    """Resolved heap / clean_cache settings keyed by config.toml names."""
    from . import settings as settings_mod

    environ = environ or {}
    merged = Resources()
    sources: dict[str, str] = {}
    attr_to_key = {
        "frontend_heap": "frontend.shadow_heap",
        "exporter_heap": "exporter.shadow_heap",
        "backend_heap": "backend.heap",
        "test_heap": "tests.heap",
        "test_max_parallel": "tests.max_parallel",
        "clean_cache": "frontend.clean_cache",
    }
    for label, layer in _resource_layers(dev, n, profile_name):
        for attr, key in attr_to_key.items():
            val = getattr(layer, attr)
            if val is not None:
                sources[key] = label if label != "config" else f"config [{key.split('.', 1)[0]}]"
        merged = merged.merge(layer)

    field_by_key = {v: k for k, v in attr_to_key.items()}

    # Flag / env win over the file.
    if clean_flag is not None:
        merged = replace(merged, clean_cache=clean_flag)
        sources["frontend.clean_cache"] = "flag"
    for key, env_name in ENV_KEYS.items():
        if env_name in environ:
            merged = replace(merged, **{field_by_key[key]: environ[env_name]})
            sources[key] = "env"

    # Fill pdv defaults for keys still unset (except backend heap: none by design).
    default_by_env = {**settings_mod.DEFAULTS, **_SCRIPT_DEFAULTS}
    out: dict[str, Setting] = {}
    for key, env_name in ENV_KEYS.items():
        val = getattr(merged, field_by_key[key])
        if val is not None:
            out[key] = Setting(val, sources.get(key, "config"))
        elif env_name in default_by_env:
            out[key] = Setting(default_by_env[env_name], "default")
        else:
            out[key] = Setting(None, "none")
    return out


def devenv_pairs(dev: DeveloperConfig, n: int = 0, *,
                 profile_name: str | None = None,
                 clean_flag: str | None = None,
                 environ: Mapping[str, str] | None = None) -> list[tuple[str, str]]:
    """PENPOT_DEVENV_* pairs from config that should enter the session / config.env.

    Skips keys already in `environ` (caller wins) and keys still at their
    unset/none state. Includes pdv defaults only when not from environ —
    session_env still calls settings.defaults for the rest.
    """
    environ = environ or {}
    resolved = resolve_resources(
        dev, n, profile_name=profile_name, clean_flag=clean_flag, environ=environ)
    pairs: list[tuple[str, str]] = []
    for key, env_name in ENV_KEYS.items():
        setting = resolved[key]
        if setting.value is None:
            continue
        if env_name in environ:
            continue
        # Only emit values that came from config or flag; defaults stay in settings.defaults.
        if setting.source in ("default", "none"):
            continue
        pairs.append((env_name, setting.value))
    return pairs


def resolve(dev: DeveloperConfig, n: int = 0, *,
            profile_flag: str | None = None,
            services_flag: str | None = None,
            no_services: bool = False,
            workdir_flag: str | None = None,
            opencode_flag: str | None = None,
            clean_flag: str | None = None,
            agentic: bool = False,
            db_flag: str | None = None,
            environ: Mapping[str, str] | None = None) -> Resolved:
    """Resolved settings for one workspace (what `pdv config` and start agree on)."""
    from . import profiles, services

    environ = environ or {}
    if no_services:
        profile = Setting(None, "flag")
        svc = Setting("", "flag")
        names: list[str] | None = []
        prof_name = None
    elif profile_flag is not None:
        names = list(profiles.get(profile_flag, dev).services)
        profile = Setting(profile_flag, "flag")
        svc = Setting(",".join(names), "flag")
        prof_name = profile_flag
    elif services_flag is not None:
        names, _ = services.parse(services_flag)
        profile = Setting(None, "flag")
        svc = Setting(services.encode(names, services.modes(services_flag)), "flag")
        prof_name = None
    elif services.VARIABLE in environ:
        names, _ = services.parse(environ[services.VARIABLE])
        profile = Setting(None, "env")
        svc = Setting(services.encode(names, services.modes(environ[services.VARIABLE])), "env")
        prof_name = None
    else:
        names, prof_name, src = services_for_workspace(dev, n)
        if names is None:
            profile = Setting(None, "default")
            svc = Setting(None, "default")
        else:
            profile = Setting(prof_name, src)
            svc = Setting(",".join(names), src)

    flags, _ = resolve_flags(
        dev, n, profile_name=prof_name, service_names=names,
        agentic=agentic, environ=environ)
    workdir, opencode = resolve_paths(
        dev, n, workdir_flag=workdir_flag, opencode_flag=opencode_flag)
    memory, bind = resolve_container(dev)
    res = resolve_resources(
        dev, n, profile_name=prof_name, clean_flag=clean_flag, environ=environ)
    return Resolved(
        profile=profile, services=svc, flags=flags,
        frontend_heap=res["frontend.shadow_heap"],
        exporter_heap=res["exporter.shadow_heap"],
        backend_heap=res["backend.heap"],
        test_heap=res["tests.heap"],
        test_max_parallel=res["tests.max_parallel"],
        clean_cache=res["frontend.clean_cache"],
        memory=memory, bind=bind,
        workdir=workdir, opencode_config=opencode,
        backend_uri=resolve_backend_uri(dev, n, profile_name=prof_name),
        agent_profile=(Setting(dev.agent_profile, "config [agents]") if dev.agent_profile
                       else Setting("agent", "default")),
        mounts=tuple(resolve_mounts(dev, n, profile_name=prof_name)),
        database=resolve_database(dev, n, profile_name=prof_name, flag=db_flag))
