"""Service profiles for `pdv ws start --profile` (phase 4B).

Shipped profiles live here; the developer's `~/.config/pdv/config.toml` can
override a shipped profile's `services` key by key, or define a new name.
"""

import difflib
from dataclasses import dataclass

from . import services
from .command import PdvError
from .config import DeveloperConfig

# Rough idle sizes from section 6 journeys (upper bounds; heaps should lower them).


@dataclass(frozen=True)
class Profile:
    name: str
    services: tuple[str, ...]
    memory_mb: int
    summary: str = ""
    source: str = "shipped"  # shipped | config
    flags: tuple[str, ...] = ()
    frontend_mode: str | None = None  # watch | static; None = watch

    def as_dict(self) -> dict:
        row = {
            "name": self.name,
            "services": list(self.services),
            "memory_mb": self.memory_mb,
            "source": self.source,
            "flags": list(self.flags),
        }
        if self.frontend_mode:
            row["frontend_mode"] = self.frontend_mode
        if self.summary:
            row["summary"] = self.summary
        return row


SHIPPED: dict[str, Profile] = {
    "full": Profile(
        "full",
        ("frontend", "storybook", "exporter", "backend"),
        memory_mb=11_000,
        summary="as today",
    ),
    "frontend": Profile(
        "frontend",
        ("frontend", "backend"),
        memory_mb=6_500,
        summary="editor against a local backend",
    ),
    "backend": Profile(
        "backend",
        ("frontend", "backend"),
        memory_mb=3_500,
        summary="backend work; frontend.mode=static",
        frontend_mode="static",
    ),
    "agent": Profile(
        "agent",
        ("frontend", "backend", "mcp"),
        memory_mb=6_500,
        summary="agentic editor (mcp); add serena with --agentic or --with",
    ),
}


def _known_names(dev: DeveloperConfig | None) -> list[str]:
    names = list(SHIPPED)
    if dev:
        for name in dev.profile_overrides:
            if name not in names:
                names.append(name)
    return names


def get(name: str, dev: DeveloperConfig | None = None) -> Profile:
    """Resolve a profile: shipped base, then developer services/flags/mode overrides."""
    dev = dev or DeveloperConfig()
    shipped = SHIPPED.get(name)
    override = dev.profile_overrides.get(name)
    if shipped is None and override is None:
        known = ", ".join(_known_names(dev))
        close = difflib.get_close_matches(name, _known_names(dev), n=1, cutoff=0.5)
        hint = f"; did you mean '{close[0]}'?" if close else ""
        raise PdvError(f"unknown profile '{name}' (known: {known}){hint}", 2)
    if override is not None:
        services = (override.services if override.services is not None
                    else (shipped.services if shipped else ()))
        flags = (shipped.flags if shipped else ()) + override.flags
        mode = (override.resources.frontend_mode if override.resources.frontend_mode
                else (shipped.frontend_mode if shipped else None))
        bits = []
        if shipped is None:
            bits.append("from config.toml")
        else:
            if shipped.summary:
                bits.append(shipped.summary)
            if override.services is not None:
                bits.append("services from config.toml")
            if override.flags:
                bits.append("flags from config.toml")
            if override.resources.frontend_mode is not None:
                bits.append("frontend.mode from config.toml")
        return Profile(
            name,
            services,
            memory_mb=shipped.memory_mb if shipped else 0,
            summary="; ".join(bits),
            source="config",
            flags=flags,
            frontend_mode=mode,
        )
    assert shipped is not None
    return shipped


def all_profiles(dev: DeveloperConfig | None = None) -> list[Profile]:
    return [get(name, dev) for name in _known_names(dev)]


def parse_service_list(raw: str | None) -> list[str]:
    """Comma-separated service names for --with / --without (aliases allowed)."""
    if not raw or not raw.strip():
        return []
    return services.require_known([p.strip() for p in raw.split(",") if p.strip()])


def apply_with_without(names: list[str], with_raw: str | None,
                       without_raw: str | None) -> list[str]:
    """Add --with and drop --without from a profile's service list."""
    out = list(names)
    for name in parse_service_list(with_raw):
        if name not in out:
            out.append(name)
    drop = set(parse_service_list(without_raw))
    if drop:
        out = [n for n in out if n not in drop]
    return out


def assert_known_services() -> None:
    """Every shipped profile only names known services (loaded by tests)."""
    for profile in SHIPPED.values():
        unknown = [n for n in profile.services if n not in services.KNOWN]
        if unknown:
            raise AssertionError(
                f"profile {profile.name!r} names unknown services: {unknown}")
