import io
import json
import stat
import unittest
from unittest import mock

from pdv import confirm, slots

from pdv.commands.ws_exec import container_dir
from pdv.runner import Result

from .fake import FakeRunner, Sandbox, compose_project, has, starts

STATE = starts("docker", "inspect", "-f", "{{.State.Status}}")
MOUNTS = lambda argv: argv[:3] == ["docker", "inspect", "-f"] and ".Destination" in argv[3]  # noqa: E731


def running(state="running", mount=None):
    r = FakeRunner().on(STATE, Result(0, f"{state}\n") if state else Result(1))
    if mount:
        r.on(MOUNTS, stdout=f"/home/penpot/penpot\t{mount}\n")
    return r


class WsExecTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)

    def test_runs_as_penpot_in_the_checkout_with_the_bashrc(self):
        r = running().on(has("bash", "-c"), returncode=3)
        status, _, _ = self.box.run(r, "ws", "exec", "--ws", "1", "--", "emcc", "--version")
        self.assertEqual(status, 3, "the command's own status")
        [call] = r.find(has("bash", "-c"))
        argv = call.argv
        self.assertEqual(argv[argv.index("-u") + 1], "penpot")
        self.assertEqual(argv[argv.index("-w") + 1], "/home/penpot/penpot")
        self.assertIn("penpot-devenv-ws1-main", argv)
        self.assertEqual(argv[-3:], ["pdv", "emcc", "--version"])
        self.assertIn(".bashrc", argv[argv.index("-c") + 1])

    def test_a_stopped_workspace_is_refused(self):
        r = running(state=None)
        status, _, err = self.box.run(r, "ws", "exec", "--ws", "1", "--", "true")
        self.assertEqual(status, 1)
        self.assertIn("pdv ws start --ws 1", err)

    def test_no_command_is_a_usage_error(self):
        status, _, _ = self.box.run(running(), "ws", "exec", "--")
        self.assertEqual(status, 2)

    def test_flags_after_the_separator_go_to_the_command(self):
        r = running()
        self.box.run(r, "ws", "exec", "--", "ls", "--ws", "-la")
        self.assertEqual(r.find(has("bash", "-c"))[0].argv[-4:], ["pdv", "ls", "--ws", "-la"])

    def test_the_directory_follows_the_caller_inside_the_checkout(self):
        src = self.box.checkout
        (src / "frontend" / "src").mkdir(parents=True)
        self.assertEqual(container_dir(src / "frontend" / "src", src), "/home/penpot/penpot/frontend/src")
        self.assertEqual(container_dir(src, src), "/home/penpot/penpot")
        self.assertEqual(container_dir(self.box.root, src), "/home/penpot/penpot")


class WsLogsTest(unittest.TestCase):
    def test_follows_the_last_lines(self):
        box, r = Sandbox(self), FakeRunner()
        box.run(r, "ws", "logs", "--ws", "2")
        [logs] = [a for a in r.argvs() if compose_project(a) == "penpotdev-ws2"]
        self.assertEqual(logs[-3:], ["logs", "-f", "--tail=50"])

    def test_no_follow(self):
        box, r = Sandbox(self), FakeRunner()
        box.run(r, "ws", "logs", "--no-follow", "--tail", "5")
        [logs] = [a for a in r.argvs() if compose_project(a) == "penpotdev-ws0"]
        self.assertEqual(logs[-2:], ["logs", "--tail=5"])


class WsDropTest(unittest.TestCase):
    def runner(self, all_=()):
        return (FakeRunner()
                .on(starts("docker", "ps", "-a"), stdout="".join(f"penpotdev-{p}\n" for p in all_))
                .on(starts("docker", "images"), stdout="latest\nlocal\n")
                .on(starts("docker", "rmi"), Result(0)))

    def rmi(self, r):
        return [a for a in r.argvs() if a[:2] == ["docker", "rmi"]]

    def test_ws0_removes_the_images_too(self):
        box, r = Sandbox(self), self.runner(["ws0"])
        status, _, _ = box.run(r, "ws", "drop")
        self.assertEqual(status, 0)
        self.assertEqual(self.rmi(r), [["docker", "rmi", "penpotapp/devenv:latest"]])

    def test_a_local_build_is_kept_and_named(self):
        box, r = Sandbox(self), self.runner(["ws0"])
        status, out, _ = box.run(r, "ws", "drop")
        self.assertEqual(status, 0)
        self.assertIn("Kept penpotapp/devenv:local", out)

    def test_a_failed_removal_is_reported(self):
        box = Sandbox(self)
        r = self.runner(["ws0"])
        r.rules.insert(0, (starts("docker", "rmi"), Result(1, "", "image is being used")))
        status, _, err = box.run(r, "ws", "drop")
        self.assertEqual(status, 1)
        self.assertIn("could not remove", err)

    def test_a_single_wsn_keeps_the_images(self):
        box, r = Sandbox(self), self.runner(["ws0", "ws2"])
        box.run(r, "ws", "drop", "--ws", "2")
        self.assertEqual(self.rmi(r), [])
        self.assertTrue([a for a in r.argvs() if compose_project(a) == "penpotdev-ws2" and "down" in a])

    def test_all_removes_everything(self):
        box, r = Sandbox(self), self.runner(["ws0", "ws1"])
        box.run(r, "ws", "drop", "--all")
        downs = [compose_project(a) for a in r.argvs() if compose_project(a) and "down" in a]
        self.assertEqual(downs, ["penpotdev-ws1", "penpotdev-ws0", "penpotdev-infra"])
        self.assertEqual(len(self.rmi(r)), 1)


class ImageBuildTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        (self.box.checkout / "docker/devenv/Dockerfile").write_text("FROM scratch\n")

    def test_a_local_build_from_docker_devenv(self):
        r = FakeRunner()
        status, _, _ = self.box.run(r, "image", "build", "--tag", "mine")
        self.assertEqual(status, 0)
        [build] = r.find(starts("docker", "build"))
        self.assertEqual(build.argv, ["docker", "build", "-t", "penpotapp/devenv:mine", "."])
        self.assertEqual(build.cwd, self.box.checkout / "docker/devenv")

    def test_the_tag_defaults_to_devenv_tag(self):
        r = FakeRunner()
        self.box.run(r, "image", "build", env={"DEVENV_TAG": "next"})
        self.assertIn("penpotapp/devenv:next", r.find(starts("docker", "build"))[0].argv)

    def test_push_builds_every_platform_then_pulls(self):
        r = FakeRunner()
        self.box.run(r, "image", "build", "--push")
        [build] = r.find(starts("docker", "buildx", "build"))
        self.assertIn("linux/amd64,linux/arm64", build.argv)
        self.assertIn("type=registry", build.argv)
        self.assertIn(["docker", "pull", "penpotapp/devenv:latest"], r.argvs())

    def test_a_failed_build_fails(self):
        r = FakeRunner().on(starts("docker", "build"), returncode=1)
        status, _, err = self.box.run(r, "image", "build")
        self.assertEqual(status, 1)
        self.assertIn("could not build", err)


WINDOWS = lambda argv: "list-windows" in argv  # noqa: E731


class tty:
    """A terminal to confirm on, whose stdin answers `answer`."""

    def __init__(self, answer):
        self.patches = [mock.patch("sys.stdin", io.StringIO(answer)),
                        mock.patch("pdv.confirm.terminal", return_value=True)]

    def __enter__(self):
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in reversed(self.patches):
            p.stop()


def fresh_slots(r):
    """Docker answering that no home volume exists, so a slot with no folder and no container is free."""
    return r.on(starts("docker", "volume", "inspect"), returncode=1)


def agent_ready(r, windows="0\tmcp\t1\n1\tserena\t1\n"):
    """The runner, answering that the workspace's tmux session has these windows, each ready."""
    return r.on(WINDOWS, stdout=windows)


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.bin = self.box.root / "bin"
        self.bin.mkdir()
        for exe in ("claude", "opencode", "codex", "claude-alt"):
            path = self.bin / exe
            path.write_text("#!/bin/sh\n")
            path.chmod(path.stat().st_mode | stat.S_IXUSR)
        self.env = {"PATH": str(self.bin)}
        self.ws1 = self.box.copy(1)
        for rel in (".devenv/mcp/claude-code.json", ".devenv/mcp/opencode.json", ".devenv/templates/codex.toml"):
            (self.ws1 / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.ws1 / rel).write_text("{}")
        (self.ws1 / "frontend/resources/public/js").mkdir(parents=True)
        (self.ws1 / "frontend/resources/public/js/config.js").write_text('var penpotFlags = "enable-mcp";\n')

    def plugin(self):
        return f"--plugin-dir={self.ws1 / '.devenv/pdv/pdv/agents'}"

    def test_claude_runs_in_the_workspace_with_its_mcp_config(self):
        r = agent_ready(running(mount=str(self.ws1)))
        status, _, err = self.box.run(r, "agent", "claude", "--ws", "1", "--continue", env=self.env)
        self.assertEqual(status, 0, err)
        [call] = r.execs
        self.assertEqual(call.argv, ["claude", "--mcp-config=.devenv/mcp/claude-code.json", self.plugin(),
                                     "--continue"])
        # The plugin is pdv's copy in the checkout, the skill inside it.
        self.assertTrue((self.ws1 / ".devenv/pdv/pdv/agents/skills/pdv/SKILL.md").is_file())
        self.assertTrue((self.ws1 / ".devenv/pdv/pdv/agents/.claude-plugin/plugin.json").is_file())
        self.assertEqual(call.cwd, self.ws1)
        self.assertNotIn("PDV_CHECKOUT", call.env)

    def test_bin_and_ws_before_the_client(self):
        r = agent_ready(running(mount=str(self.ws1)))
        self.box.run(r, "agent", "--ws", "1", "--bin", "claude-alt", "claude", "--", "--ws", env=self.env)
        self.assertEqual(r.execs[0].argv, ["claude-alt", "--mcp-config=.devenv/mcp/claude-code.json",
                                           self.plugin(), "--ws"])

    def test_opencode_reads_its_config_from_the_environment(self):
        r = agent_ready(running(mount=str(self.ws1)))
        self.box.run(r, "agent", "opencode", "--ws=1", env=self.env)
        self.assertEqual(r.execs[0].argv, ["opencode"])
        self.assertEqual(r.execs[0].env["OPENCODE_CONFIG"], ".devenv/run/opencode.json")

    def test_opencode_gets_the_skill_among_its_instructions(self):
        (self.ws1 / ".devenv/mcp/opencode.json").write_text('{"mcp": {"penpot": {}}, "instructions": ["a.md"]}')
        r = agent_ready(running(mount=str(self.ws1)))
        self.box.run(r, "agent", "opencode", "--ws", "1", env=self.env)
        given = json.loads((self.ws1 / ".devenv/run/opencode.json").read_text())
        self.assertEqual(given["mcp"], {"penpot": {}})
        self.assertEqual(given["instructions"],
                         ["a.md", str(self.ws1 / ".devenv/pdv/pdv/agents/skills/pdv/SKILL.md")])

    def test_codex_gets_its_servers_as_options(self):
        r = agent_ready(running(mount=str(self.ws1))).on(has("--format", "codex-args"), stdout="a.b=1\nc.d=2\n")
        self.box.run(r, "agent", "codex", "--ws", "1", env=self.env)
        argv = r.execs[0].argv
        self.assertEqual(argv[:6], ["codex", "-c", "a.b=1", "-c", "c.d=2", "-c"])
        key, _, value = argv[6].partition("=")
        self.assertEqual(key, "developer_instructions")
        self.assertTrue(json.loads(value).startswith("# Working in a Penpot workspace"))
        self.assertEqual(len(argv), 7)
        [merge] = r.find(has("--format", "codex-args"))
        self.assertEqual((merge.env["PENPOT_MCP_PORT"], merge.env["SERENA_MCP_PORT"]), ("14401", "24181"))

    PLAYWRIGHT = ('{"mcpServers": {"playwright": {"command": "npx", '
                  '"args": ["@playwright/mcp@latest", "--cdp-endpoint=http://127.0.0.1:9222"]}}}')

    def with_browser(self, r):
        return agent_ready(r, "0\tmcp\t1\n1\tserena\t1\n2\tbrowser\t1\n").on(
            lambda a: a == ["docker", "port", "penpot-devenv-ws1-main", "19223/tcp"], stdout="127.0.0.1:19223\n")

    def test_with_the_browser_service_playwright_gets_the_workspaces_port(self):
        (self.ws1 / ".devenv/mcp/claude-code.json").write_text(self.PLAYWRIGHT)
        (self.ws1 / ".devenv/shared").mkdir()
        r = self.with_browser(running(mount=str(self.ws1)))
        status, out, err = self.box.run(r, "agent", "claude", "--ws", "1", env=self.env)
        self.assertEqual(status, 0, err)
        text = (self.ws1 / ".devenv/mcp/claude-code.json").read_text()
        self.assertIn("--cdp-endpoint=http://127.0.0.1:19223", text)
        self.assertIn("the workspace's headless browser, 127.0.0.1:19223", out)

    def test_without_it_playwright_stays_on_the_developers_chrome(self):
        (self.ws1 / ".devenv/mcp/claude-code.json").write_text(self.PLAYWRIGHT)
        r = agent_ready(running(mount=str(self.ws1)))
        _, out, _ = self.box.run(r, "agent", "claude", "--ws", "1", env=self.env)
        self.assertIn("--cdp-endpoint=http://127.0.0.1:9222", (self.ws1 / ".devenv/mcp/claude-code.json").read_text())
        self.assertIn("your own Chrome on 127.0.0.1:9222; `pdv svc ensure browser --ws 1`", out)

    def test_codex_gets_the_workspaces_browser_too(self):
        r = self.with_browser(running(mount=str(self.ws1))).on(
            has("--format", "codex-args"),
            stdout='mcp_servers.playwright.args=["@playwright/mcp@latest", "--cdp-endpoint=http://127.0.0.1:9222"]\n')
        self.box.run(r, "agent", "codex", "--ws", "1", env=self.env)
        self.assertIn("--cdp-endpoint=http://127.0.0.1:19223", r.execs[0].argv[2])

    def test_a_mistyped_client_gets_the_closest_name(self):
        r = agent_ready(running(mount=str(self.ws1)))
        status, _, err = self.box.run(r, "agent", "claud", env=self.env)
        self.assertEqual(status, 2)
        self.assertIn("did you mean 'claude'", err)
        self.assertEqual(r.execs, [])

    def test_a_stopped_workspace_with_no_terminal_starts_nothing(self):
        r = running(state=None)
        status, out, err = self.box.run(r, "agent", "claude", "--ws", "1", env=self.env)
        self.assertEqual(status, 1)
        self.assertIn("Start ws1 for claude: profile agent (frontend, backend, mcp, serena)", out)
        self.assertIn("no terminal to confirm on, so nothing was started", err)
        self.assertEqual(r.execs, [])
        self.assertFalse(r.find(lambda a: compose_project(a) == "penpotdev-ws1"))

    def test_a_no_answer_starts_nothing(self):
        r = running(state=None)
        with tty("n\n"):
            status, _, err = self.box.run(r, "agent", "claude", "--ws", "1", env=self.env)
        self.assertEqual(status, 1)
        self.assertIn("nothing was started", err)
        self.assertFalse(r.find(lambda a: compose_project(a) == "penpotdev-ws1"))

    def test_yes_starts_the_workspace_with_the_agent_profile_then_the_client(self):
        with mock.patch("pdv.commands.ws_start.run", return_value=0) as start:
            r = agent_ready(running(state=None, mount=str(self.ws1)))
            status, _, err = self.box.run(r, "agent", "claude", "--ws", "1", "--yes", env=self.env)
        self.assertEqual(status, 0, err)
        args = start.call_args.args[1]
        self.assertEqual((args.ws, args.profile, args.agentic), ("1", "agent", True))
        self.assertEqual(len(r.execs), 1)

    def test_agents_default_profile_from_config(self):
        xdg = self.box.root / "xdg"
        (xdg / "pdv").mkdir(parents=True)
        (xdg / "pdv" / "config.toml").write_text('[agents]\ndefault_profile = "backend"\n')
        env = {**self.env, "XDG_CONFIG_HOME": str(xdg)}
        with mock.patch("pdv.commands.ws_start.run", return_value=0) as start:
            r = agent_ready(running(state=None, mount=str(self.ws1)))
            status, _, err = self.box.run(r, "agent", "claude", "--ws", "1", "--yes", env=env)
        self.assertEqual(status, 0, err)
        self.assertEqual(start.call_args.args[1].profile, "backend")
        with mock.patch("pdv.commands.ws_start.run", return_value=0) as start:
            r = agent_ready(running(state=None, mount=str(self.ws1)))
            self.box.run(r, "agent", "claude", "--ws", "1", "--profile", "full", "--yes", env=env)
        self.assertEqual(start.call_args.args[1].profile, "full")

    def test_a_profile_after_the_client_is_pdvs(self):
        with mock.patch("pdv.commands.ws_start.run", return_value=0) as start:
            r = agent_ready(running(state=None, mount=str(self.ws1)))
            self.box.run(r, "agent", "claude", "--ws", "1", "--profile", "backend", "--yes", "go", env=self.env)
        self.assertEqual(start.call_args.args[1].profile, "backend")
        self.assertEqual(r.execs[0].argv[-1], "go")

    def test_ws_new_takes_a_fresh_slot_and_starts_it(self):
        with mock.patch("pdv.commands.ws_start.run", return_value=0) as start:
            r = agent_ready(fresh_slots(running(state=None, mount=str(self.ws1))))
            status, out, err = self.box.run(r, "agent", "claude", "--ws", "new", "--yes", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertIn("Start ws2 for claude", out)
        self.assertEqual(start.call_args.args[1].ws, "2")
        self.assertTrue(slots.unfinished(self.box.workspaces / "ws2"))

    def test_a_missing_client_is_named(self):
        r = agent_ready(running(mount=str(self.ws1)))
        status, _, err = self.box.run(r, "agent", "vscode", "--ws", "1", env=self.env)
        self.assertEqual(status, 1)
        self.assertIn("'code' is not on the PATH", err)

    def test_a_prompt_after_the_client_is_not_taken_for_a_config(self):
        r = agent_ready(running(mount=str(self.ws1)))
        self.box.run(r, "agent", "claude", "--ws", "1", "fix the bug", env=self.env)
        self.assertEqual(r.execs[0].argv, ["claude", "--mcp-config=.devenv/mcp/claude-code.json", self.plugin(),
                                           "fix the bug"])

    def test_the_mcp_files_are_written_at_each_run(self):
        for name in ("shared", "templates", "scripts"):
            (self.ws1 / ".devenv" / name).mkdir(parents=True, exist_ok=True)
        r = agent_ready(running(mount=str(self.ws1)))
        status, _, err = self.box.run(r, "agent", "claude", "--ws", "1", env=self.env)
        self.assertEqual(status, 0, err)
        merges = r.find(has("--format", "json"))
        self.assertEqual(len(merges), 3)
        self.assertEqual({c.cwd for c in merges}, {self.ws1})
        self.assertEqual((merges[0].env["PENPOT_MCP_PORT"], merges[0].env["SERENA_MCP_PORT"]), ("14401", "24181"))

    def test_a_checkout_without_the_templates_is_refused(self):
        (self.ws1 / ".devenv/mcp/claude-code.json").unlink()
        r = agent_ready(running(mount=str(self.ws1)))
        status, _, err = self.box.run(r, "agent", "claude", "--ws", "1", env=self.env)
        self.assertEqual(status, 1)
        self.assertIn(".devenv/templates", err)
        self.assertEqual(r.execs, [])

    def test_ready_servers_are_left_alone(self):
        r = agent_ready(running(mount=str(self.ws1)))
        status, out, err = self.box.run(r, "agent", "claude", "--ws", "1", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertNotIn("starting", out)
        self.assertFalse(r.find(has("new-window")))

    def test_stopped_servers_are_started_before_the_client(self):
        opened = []

        def windows(argv):
            return Result(0, "".join(f"{i}\t{w}\t1\n" for i, w in enumerate(opened)))

        def new_window(argv):
            opened.append(argv[argv.index("-n") + 1])
            return Result(0)

        r = (running(mount=str(self.ws1)).on(WINDOWS, windows).on(has("new-window"), new_window)
             # A window pdv opens shows a live pane at once.
             .on(lambda a: "list-panes" in a and "#{pane_dead}" in a, stdout="0\n")
             .on(lambda a: "list-panes" in a, stdout="4242\n"))
        status, out, err = self.box.run(r, "agent", "claude", "--ws", "1", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertIn("[ws1] starting mcp, serena for the agent's MCP servers", out)
        self.assertEqual(opened, ["mcp", "serena"])
        self.assertEqual(len(r.execs), 1)

    def test_a_server_that_does_not_start_stops_the_agent(self):
        r = agent_ready(running(mount=str(self.ws1)), windows="0\tserena\t1\n").on(
            lambda a: "pane_dead" in " ".join(a), stdout="1\n")
        status, _, err = self.box.run(r, "agent", "claude", "--ws", "1", env=self.env)
        self.assertEqual(status, 1)
        self.assertIn("svc logs --ws 1", err)
        self.assertEqual(r.execs, [])

    def test_a_frontend_without_the_mcp_flag_is_noted(self):
        (self.ws1 / "frontend/resources/public/js/config.js").write_text('var penpotFlags = "";\n')
        r = agent_ready(running(mount=str(self.ws1)))
        status, out, _ = self.box.run(r, "agent", "claude", "--ws", "1", env=self.env)
        self.assertEqual(status, 0)
        self.assertIn("has no enable-mcp", out)


if __name__ == "__main__":
    unittest.main()
