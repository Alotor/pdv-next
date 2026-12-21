"""pdv's skill for coding agents (item 4A.4, D68), and how each client is handed it.

The skill is `agents/skills/pdv/SKILL.md` in pdv's code, inside `agents/`, a
Claude Code plugin (`.claude-plugin/plugin.json`). It reaches every checkout
with pdv's copy in `.devenv/pdv/` (D64), which git ignores, so it is in reach
on the host and in the container, and nothing is written among Penpot's
tracked files or the developer's own agent configuration. Each client gets it
by an option of its own:

- claude: `--plugin-dir`, for this session only; the skill loads when a task needs it;
- opencode: an `instructions` entry in the configuration pdv hands it;
- codex: `-c developer_instructions=…`, the skill's text;
- vscode: none; `pdv help agents` prints the text for it and any other agent.
"""

import json
import re
from pathlib import Path

from . import devenv_dir, selfcopy

# Relative to pdv's code (devenv/): the plugin, and the skill inside it.
PLUGIN = Path("pdv") / "agents"
SKILL = PLUGIN / "skills" / "pdv" / "SKILL.md"
# Testing a pull request in the browser with browse (item 4E.1, D73).
PR_TESTS = PLUGIN / "skills" / "pr-tests" / "SKILL.md"
# The configuration opencode is given in place of the MCP file alone.
OPENCODE_CONFIG = Path(".devenv") / "run" / "opencode.json"


def text(code: Path = selfcopy.CODE, skill: Path = SKILL) -> str:
    return (code / skill).read_text()


def body(code: Path = selfcopy.CODE, skill: Path = SKILL) -> str:
    """A skill without its front matter: Markdown any agent can read."""
    return re.sub(r"\A---\n.*?\n---\n+", "", text(code, skill), flags=re.S)


def in_checkout(workspace: Path) -> Path:
    """pdv's code as copied into the workspace's checkout, the skill with it; copied first when stale."""
    selfcopy.install(workspace)
    return devenv_dir.root(workspace) / selfcopy.DIR


def plugin_dir(workspace: Path) -> Path:
    return in_checkout(workspace) / PLUGIN


def skill_file(workspace: Path) -> Path:
    return in_checkout(workspace) / SKILL


def opencode_config(workspace: Path, mcp_config: Path) -> Path:
    """opencode's configuration: the workspace's MCP file, with the skill among its instructions."""
    try:
        config = json.loads(mcp_config.read_text())
    except (OSError, ValueError):
        config = {}
    if not isinstance(config, dict):
        config = {}
    instructions = [i for i in config.get("instructions", []) if isinstance(i, str)]
    skill = str(skill_file(workspace))
    if skill not in instructions:
        instructions.append(skill)
    config["instructions"] = instructions
    target = workspace / OPENCODE_CONFIG
    target.parent.mkdir(parents=True, exist_ok=True)
    devenv_dir.ensure_ignore(workspace)
    target.write_text(json.dumps(config, indent=2) + "\n")
    return target


def codex_option(workspace: Path) -> list[str]:
    """The skill as Codex's developer instructions; a JSON string is a TOML string."""
    return ["-c", f"developer_instructions={json.dumps(body(in_checkout(workspace)))}"]
