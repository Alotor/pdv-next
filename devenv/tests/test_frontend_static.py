"""frontend.mode=static: parse, config, profile, status and ensure."""

import json
import unittest

from pdv import config, config_env, devenv_dir, profiles, services
from pdv.command import PdvError
from pdv.runner import Result

from .fake import FakeRunner, Sandbox
from .test_svc_ensure import HAS, KILL, LIST, NEW, SEND, STATE, windows_text, with_panes
from .test_ws_start import env_of, fresh_runner, no_session, session_start


class ConfigModeTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
        self.cfg = self.box.root / "xdg" / "pdv"
        self.cfg.mkdir(parents=True)
        self.box.env["XDG_CONFIG_HOME"] = str(self.box.root / "xdg")

    def write(self, text: str):
        (self.cfg / "config.toml").write_text(text)

    def test_reads_frontend_mode(self):
        self.write("""
[frontend]
mode = "static"
""")
        c = config.load(self.box.env)
        self.assertEqual(c.resources.frontend_mode, "static")
        res = config.resolve_resources(c, 0)
        self.assertEqual(res["frontend.mode"].value, "static")
        pairs = dict(config.devenv_pairs(c, 0))
        self.assertEqual(pairs[services.MODE_VARIABLE], "static")

    def test_watch_mode_not_emitted(self):
        self.write("""
[frontend]
mode = "watch"
""")
        pairs = dict(config.devenv_pairs(config.load(self.box.env), 0))
        self.assertNotIn(services.MODE_VARIABLE, pairs)

    def test_bad_mode(self):
        self.write('[frontend]\nmode = "lean"\n')
        with self.assertRaises(PdvError) as cm:
            config.load(self.box.env)
        self.assertIn("static", str(cm.exception))

    def test_ws_override(self):
        self.write("""
[frontend]
mode = "watch"

[ws.1]
frontend.mode = "static"
""")
        res = config.resolve_resources(config.load(self.box.env), 1)
        self.assertEqual(res["frontend.mode"].value, "static")
        self.assertIn("[ws.1]", res["frontend.mode"].source)


class ProfileStaticTest(unittest.TestCase):
    def test_backend_profile_is_static(self):
        p = profiles.get("backend")
        self.assertEqual(p.frontend_mode, "static")
        self.assertEqual(p.as_dict()["frontend_mode"], "static")

    def test_profile_override_mode(self):
        box = Sandbox()
        cfg = box.root / "xdg" / "pdv"
        cfg.mkdir(parents=True)
        box.env["XDG_CONFIG_HOME"] = str(box.root / "xdg")
        (cfg / "config.toml").write_text("""
[profile.backend.frontend]
mode = "watch"
""")
        p = profiles.get("backend", config.load(box.env))
        self.assertEqual(p.frontend_mode, "watch")


class WsStartStaticTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
        self.box.copy(1)

    def test_services_static_sets_mode_env(self):
        r = no_session(fresh_runner())
        status, _, err = self.box.run(
            r, "ws", "start", "--ws", "1",
            "--services", "frontend:static,backend")
        self.assertEqual(status, 0, err)
        env = env_of(session_start(r))
        self.assertEqual(env[services.VARIABLE], "frontend,backend")
        self.assertEqual(env[services.MODE_VARIABLE], "static")
        lines = [a for a in r.argvs() if "send-keys" in a]
        typed = " ".join(" ".join(a) for a in lines)
        self.assertIn("frontend-build", typed)

    def test_backend_profile_sets_static(self):
        r = no_session(fresh_runner())
        status, _, err = self.box.run(
            r, "ws", "start", "--ws", "1", "--profile", "backend")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))[services.MODE_VARIABLE], "static")
        path = config_env.path_for(self.box.workspaces / "ws1")
        text = path.read_text()
        self.assertIn(f"{services.MODE_VARIABLE}=static", text)

    def test_static_with_storybook_refused(self):
        status, _, err = self.box.run(
            fresh_runner(), "ws", "start", "--ws", "1",
            "--services", "frontend:static,storybook,backend")
        self.assertEqual(status, 2)
        self.assertIn("storybook", err)

    def test_backend_profile_with_storybook_refused(self):
        status, _, err = self.box.run(
            fresh_runner(), "ws", "start", "--ws", "1",
            "--profile", "backend", "--with", "storybook")
        self.assertEqual(status, 2)
        self.assertIn("storybook", err)


def _config_env_static(a):
    return a[:2] == ["docker", "exec"] and "cat" in a and "config.env" in " ".join(a)


class StatusStaticTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
        self.source = self.box.copy(1)
        devenv_dir.ensure_layout(self.source)
        config_env.write(self.source, [(services.MODE_VARIABLE, "static")])

    def test_idle_pane_with_built_log_is_ready(self):
        log = devenv_dir.log_file(self.source, "frontend")
        log.write_text("[frontend-build] built /home/penpot/penpot\n")
        wins = windows_text((0, "frontend watch", 1))
        r = with_panes(FakeRunner()
                       .on(STATE, Result(0, "running\n"))
                       .on(HAS, returncode=0)
                       .on(LIST, stdout=wins)
                       .on(_config_env_static, Result(0, f"{services.MODE_VARIABLE}=static\n")),
                       busy=False)
        status, out, err = self.box.run(r, "svc", "status", "--ws", "1", "--json")
        self.assertEqual(status, 0, err)
        rows = {row["name"]: row for row in json.loads(out)}
        self.assertEqual(rows["frontend"]["state"], "ready")
        self.assertEqual(rows["frontend"]["build"], {"status": "ok"})

    def test_no_window_with_built_log_is_ready(self):
        log = devenv_dir.log_file(self.source, "frontend")
        log.write_text("[frontend-build] built /home/penpot/penpot\n")
        wins = windows_text((0, "backend", 1))
        r = with_panes(FakeRunner()
                       .on(STATE, Result(0, "running\n"))
                       .on(HAS, returncode=0)
                       .on(LIST, stdout=wins)
                       .on(_config_env_static, Result(0, f"{services.MODE_VARIABLE}=static\n"))
                       .on(lambda a: a[:2] == ["docker", "exec"] and "readyz" in " ".join(a),
                           Result(0)))
        status, out, err = self.box.run(r, "svc", "status", "--ws", "1", "--json")
        self.assertEqual(status, 0, err)
        rows = {row["name"]: row for row in json.loads(out)}
        self.assertEqual(rows["frontend"]["state"], "ready")


class EnsureStaticTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
        self.source = self.box.copy(1)
        devenv_dir.ensure_layout(self.source)
        config_env.write(self.source, [(services.MODE_VARIABLE, "static")])
        log = devenv_dir.log_file(self.source, "frontend")
        log.write_text("[frontend-build] built /home/penpot/penpot\n")

    def test_ensure_frontend_switches_to_watch(self):
        wins_static = windows_text((0, "shell", 1), (1, "frontend watch", 1))
        wins_after_kill = windows_text((0, "shell", 1))
        wins_watch = windows_text((0, "shell", 1), (1, "frontend watch", 1))
        lists = iter([
            Result(0, wins_static),      # ensure: see static window
            Result(0, wins_static),      # stop: by_service
            Result(0, wins_static),      # stop: list before kill
            Result(0, wins_after_kill),  # start: no frontend yet
            Result(0, wins_watch),       # wait / classify after start
        ])

        def list_fn(argv):
            try:
                return next(lists)
            except StopIteration:
                return Result(0, wins_watch)

        capture = (
            "[:main] Build completed. (1 files, 0 warnings, 0.1s)\n"
            "[:worker] Build completed. (1 files, 0 warnings, 0.1s)\n"
        )
        r = with_panes(FakeRunner()
                       .on(STATE, Result(0, "running\n"))
                       .on(HAS, returncode=0)
                       .on(LIST, list_fn)
                       .on(KILL, Result(0))
                       .on(NEW, Result(0))
                       .on(SEND, Result(0))
                       .on(_config_env_static,
                           Result(0, f"{services.MODE_VARIABLE}=static\n"))
                       .on(lambda a: a[:2] == ["docker", "exec"] and "3448" in " ".join(a),
                           Result(0))
                       .on(lambda a: a[:2] == ["docker", "exec"] and "capture-pane" in a,
                           Result(0, capture)),
                       busy=True)

        status, out, err = self.box.run(r, "svc", "ensure", "--ws", "1", "frontend")
        self.assertEqual(status, 0, err)
        self.assertTrue(any(KILL(a) for a in r.argvs()), "should stop the static window")
        typed = " ".join(" ".join(a) for a in r.argvs() if SEND(a))
        self.assertTrue("frontend-watch" in typed or "watch app" in typed, typed)
        self.assertNotIn("frontend-build", typed)
