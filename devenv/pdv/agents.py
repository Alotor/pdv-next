"""Coding agents: the MCP configuration each client reads in a workspace."""

import os
import re
from pathlib import Path

from .context import Context
from .instance import Instance
from .runner import Runner

MERGE_SCRIPT = ".devenv/scripts/merge-mcp-config.py"

# (shared file, template, output relative to the workspace, top-level key, extra flags)
MCP_CONFIGS = [
    ("claude-code.json", ".devenv/mcp/claude-code.json", "mcpServers", ()),
    ("opencode.json", ".devenv/mcp/opencode.json", "mcp", ()),
    ("vscode.json", ".vscode/mcp.json", "servers", ("--merge-into-existing",)),
]


# The services behind the MCP servers the clients are given.
SERVICES = ("mcp", "serena")

# Penpot's shared Playwright entry names the developer's own Chrome on 9222. While the
# workspace's browser service runs, pdv points it at the service's published port (D75).
_CDP = re.compile(r"(--cdp-endpoint=http://(?:127\.0\.0\.1|localhost)):9222\b")


def point_playwright(text: str, port: int | None) -> str:
    """The text with the Playwright entry's endpoint on `port`; unchanged when there is none."""
    return text if port is None else _CDP.sub(rf"\g<1>:{port}", text)


def write_mcp_configs(ctx: Context, run: Runner, inst: Instance, workspace: Path | None = None,
                      browser_port: int | None = None) -> None:
    """Writes the workspace's MCP files for Claude Code, opencode and VS Code.

    Each merges the committed .devenv/shared/<file> with the port-filled
    .devenv/templates/<file>, with the checkout's own merge script; VS Code's
    is merged into any file already there, since on ws0 it is the developer's own.
    With `browser_port`, the Playwright entry points at the workspace's browser service.
    """
    workspace = workspace or inst.source_path
    src = workspace / ".devenv"
    if not (src / "shared").is_dir() or not (src / "templates").is_dir():
        print(f"[{inst.name}] .devenv/shared or .devenv/templates missing under {workspace}; "
              "skipping MCP config generation.")
        return
    (src / "mcp").mkdir(parents=True, exist_ok=True)
    (workspace / ".vscode").mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PENPOT_MCP_PORT": str(inst.ports.mcp), "SERENA_MCP_PORT": str(inst.ports.serena)}
    for name, out, key, extra in MCP_CONFIGS:
        run(["python3", MERGE_SCRIPT, "--format", "json", "--key", key, *extra,
             str(src / "shared" / name), str(src / "templates" / name), str(workspace / out)],
            env=env, cwd=workspace)
        if browser_port is not None:
            path = workspace / out
            try:
                text = path.read_text()
            except OSError:
                continue
            if point_playwright(text, browser_port) != text:
                path.write_text(point_playwright(text, browser_port))
