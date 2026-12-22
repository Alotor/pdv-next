"""A service started from the host follows the developer's file (D76, C2 and C4)."""

import json
import unittest

from pdv import config_env, config_js, last_start, settings
from pdv.runner import Result

from .fake import FakeRunner, Sandbox
from .test_svc_start_stop import (BUSY, HAS, KILL, LIST, LOG_PREP, NEW, PANES_DEAD, PANES_PID, PIPE,
                                  SEND, STATE, windows_text)

CONTAINER = "penpot-devenv-ws1-main"
SETENV = lambda a: a[:2] == ["docker", "exec"] and "set-environment" in a  # noqa: E731


def runner(windows=("backend",)):
    have = set(windows)

    def on_list(argv):
        return Result(0, windows_text(*[(i, w, 1) for i, w in enumerate(sorted(have) or ["shell"])]))

    def on_kill(argv):
        have.discard(argv[-1].split(":")[-1].lstrip("="))
        return Result(0)

    def on_new(argv):
        have.add(argv[argv.index("-n") + 1])
        return Result(0)

    return (FakeRunner()
            .on(STATE, Result(0, "running\n"))
            .on(HAS, returncode=0)
            .on(LIST, on_list)
            .on(KILL, on_kill)
            .on(NEW, on_new)
            .on(SEND, Result(0))
            .on(SETENV, Result(0))
            .on(LOG_PREP, Result(0))
            .on(PIPE, Result(0))
            .on(PANES_DEAD, stdout="0\n")
            .on(PANES_PID, stdout="4242\n")
            .on(BUSY, Result(0)))


class Base(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
        self.ws1 = self.box.copy(1)
        self.xdg = self.box.root / "xdg"
        (self.xdg / "pdv").mkdir(parents=True)
        self.env = {"XDG_CONFIG_HOME": str(self.xdg)}

    def config(self, text):
        (self.xdg / "pdv" / "config.toml").write_text(text)

    def started(self, services="backend", environ=None, pairs=None):
        """The record and config.env a start of ws1 left."""
        record = {"services": services, "profile": None, "with_services": None, "without_services": None,
                  "agentic": False, "backend_uri": None, "serena_context": None, "opencode_config": None,
                  "workdir": None, "gpu": False, "env": [], last_start.ENVIRON: environ or {}}
        target = last_start.path({**self.box.env, **self.env}, CONTAINER)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(record))
        if pairs is None:
            # As a start with nothing configured writes it.
            pairs = [("PENPOT_DEVENV_SERVICES", services), *settings.DEFAULTS.items(),
                     (config_env.WORKSPACE_KEY, "ws1")]
        config_env.write(self.ws1, pairs)

    def config_env(self):
        return dict(config_env.parse(config_env.path_for(self.ws1).read_text()))

    def setenvs(self, r):
        return [a[a.index("set-environment"):] for a in r.argvs() if SETENV(a)]


class RefreshTest(Base):
    def test_a_heap_changed_in_the_file_reaches_the_restart(self):
        self.started()
        self.config('[ws.1]\nbackend.heap = "1g"\n')
        r = runner()
        status, out, err = self.box.run(r, "svc", "restart", "--ws", "1", "backend", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertEqual(self.config_env()["PENPOT_DEVENV_BACKEND_HEAP"], "1g")
        self.assertIn(["set-environment", "-g", "PENPOT_DEVENV_BACKEND_HEAP", "1g"], self.setenvs(r))
        self.assertIn("config.toml: PENPOT_DEVENV_BACKEND_HEAP 2g -> 1g", out)
        # Set before the window opened.
        argvs = r.argvs()
        first_new = next(i for i, a in enumerate(argvs) if NEW(a))
        first_set = next(i for i, a in enumerate(argvs) if SETENV(a))
        self.assertLess(first_set, first_new)

    def test_nothing_changed_says_nothing(self):
        self.started()
        self.config('[ws.1]\nbackend.heap = "2g"\n')
        r = runner()
        status, out, err = self.box.run(r, "svc", "restart", "--ws", "1", "backend", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertNotIn("config.toml:", out)
        self.assertEqual(self.setenvs(r), [])

    def test_the_starts_environment_still_wins_over_the_file(self):
        self.started(environ={"PENPOT_DEVENV_BACKEND_HEAP": "3g"},
                     pairs=[("PENPOT_DEVENV_SERVICES", "backend"),
                            *{**settings.DEFAULTS, "PENPOT_DEVENV_BACKEND_HEAP": "3g"}.items()])
        self.config('[ws.1]\nbackend.heap = "1g"\n')
        status, out, err = self.box.run(runner(), "svc", "restart", "--ws", "1", "backend", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertEqual(self.config_env()["PENPOT_DEVENV_BACKEND_HEAP"], "3g")

    def test_the_callers_shell_does_not_count(self):
        self.started()
        self.config('[ws.1]\nbackend.heap = "1g"\n')
        env = {**self.env, "PENPOT_DEVENV_BACKEND_HEAP": "4g"}
        status, out, err = self.box.run(runner(), "svc", "restart", "--ws", "1", "backend", env=env)
        self.assertEqual(status, 0, err)
        self.assertEqual(self.config_env()["PENPOT_DEVENV_BACKEND_HEAP"], "1g")

    def test_flags_changed_in_the_file_reach_config_env_and_config_js(self):
        self.started(services="frontend:static,backend")
        js = self.ws1 / config_js.PATH
        js.parent.mkdir(parents=True)
        js.write_text('var penpotFlags = "enable-a"; // pdv:managed\n')
        self.config('[ws.1]\nflags = ["disable-onboarding"]\n')
        status, out, err = self.box.run(runner(windows=("backend",)), "svc", "start", "--ws", "1",
                                        "frontend:static", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertEqual(self.config_env()["PENPOT_FLAGS"], "disable-onboarding")
        self.assertIn('"disable-onboarding"', js.read_text())
        self.assertIn("reload the open Penpot tabs of https://localhost:13449", out)

    def test_the_selection_is_the_starts(self):
        self.started(services="backend")
        self.config('[defaults]\nservices = ["frontend", "backend"]\n[ws.1]\nbackend.heap = "1g"\n')
        status, out, err = self.box.run(runner(), "svc", "restart", "--ws", "1", "backend", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertEqual(self.config_env()["PENPOT_DEVENV_SERVICES"], "backend")

    def test_ensure_json_keeps_its_notes_off_stdout(self):
        self.started()
        self.config('[ws.1]\nbackend.heap = "1g"\n')
        r = runner().on(lambda a: a[:2] == ["docker", "exec"] and "curl" in a, Result(0, "200"))
        status, out, err = self.box.run(r, "svc", "ensure", "--ws", "1", "backend", "--json",
                                        "--timeout", "1", env=self.env)
        self.assertNotIn("config.toml:", out)
        self.assertIn("config.toml: PENPOT_DEVENV_BACKEND_HEAP", err)

    def test_a_start_without_a_record_changes_nothing(self):
        config_env.write(self.ws1, [("PENPOT_DEVENV_BACKEND_HEAP", "2g")])
        self.config('[ws.1]\nbackend.heap = "1g"\n')
        r = runner()
        status, out, err = self.box.run(r, "svc", "restart", "--ws", "1", "backend", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertEqual(self.config_env()["PENPOT_DEVENV_BACKEND_HEAP"], "2g")
        self.assertEqual(self.setenvs(r), [])


class McpWordTest(Base):
    """C4: the mcp service brings enable-mcp to config.js in a running workspace."""

    def hand_written(self, line='var penpotFlags = "enable-a";\n'):
        js = self.ws1 / config_js.PATH
        js.parent.mkdir(parents=True)
        js.write_text(line)
        return js

    def test_svc_start_mcp_adds_the_word_to_a_hand_written_line(self):
        self.started()
        js = self.hand_written()
        status, out, err = self.box.run(runner(), "svc", "start", "--ws", "1", "mcp", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertEqual(js.read_text(), 'var penpotFlags = "enable-a enable-mcp";\n')
        self.assertIn("reload the open Penpot tabs", out)

    def test_a_managed_line_gains_it_from_the_resolved_list(self):
        self.started()
        js = self.hand_written('var penpotFlags = "enable-a"; // pdv:managed\n')
        self.config('[ws.1]\nflags = ["enable-a"]\n')
        status, out, err = self.box.run(runner(), "svc", "start", "--ws", "1", "mcp", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertIn('"enable-a enable-mcp"', js.read_text())
        self.assertEqual(self.config_env()["PENPOT_FLAGS"], "enable-a enable-mcp")

    def test_without_a_record_too(self):
        js = self.hand_written()
        status, out, err = self.box.run(runner(), "svc", "start", "--ws", "1", "mcp", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertIn("enable-mcp", js.read_text())

    def test_the_word_already_there_says_nothing(self):
        self.started()
        self.hand_written('var penpotFlags = "enable-mcp";\n')
        status, out, err = self.box.run(runner(), "svc", "start", "--ws", "1", "mcp", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertNotIn("reload", out)



class StartRecordsItsEnvironmentTest(Base):
    def test_ws_start_keeps_the_variables_it_read(self):
        from .test_ws_start import fresh_runner, no_session

        env = {**self.env, "PENPOT_DEVENV_BACKEND_HEAP": "3g", "PENPOT_FLAGS": "enable-a", "OTHER": "x"}
        status, _, err = self.box.run(no_session(fresh_runner()), "ws", "start", "--ws", "1",
                                      "--services", "backend", env=env)
        self.assertEqual(status, 0, err)
        found = last_start.load_environ({**self.box.env, **env}, CONTAINER)
        self.assertEqual(found, {"PENPOT_DEVENV_BACKEND_HEAP": "3g", "PENPOT_FLAGS": "enable-a"})


if __name__ == "__main__":
    unittest.main()
