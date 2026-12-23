"""flags key, config.js takeover, and .devenv/config.env."""

import unittest

from pdv import config, config_env, config_js
from pdv.command import PdvError

from .fake import Sandbox
from .test_ws_start import env_of, fresh_runner, no_session, session_start
from pdv import services


class FlagsLoadTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.cfg = self.box.root / "xdg" / "pdv"
        self.cfg.mkdir(parents=True)
        self.box.env["XDG_CONFIG_HOME"] = str(self.box.root / "xdg")

    def write(self, text: str):
        (self.cfg / "config.toml").write_text(text)

    def test_joins_defaults_profile_and_ws(self):
        self.write("""
[defaults]
profile = "frontend"
flags = ["enable-login-with-ldap"]

[profile.frontend]
flags = ["enable-subscriptions"]

[ws.1]
flags = ["disable-login-with-ldap"]
""")
        c = config.load(self.box.env)
        setting, configured = config.resolve_flags(
            c, 1, profile_name="frontend", service_names=["frontend", "backend"])
        self.assertTrue(configured)
        self.assertEqual(
            setting.value,
            "enable-login-with-ldap enable-subscriptions disable-login-with-ldap")
        self.assertIn("[defaults]", setting.source)
        self.assertIn("[ws.1]", setting.source)

    def test_bad_flag_word(self):
        self.write('[defaults]\nflags = ["not-a-flag"]\n')
        with self.assertRaises(PdvError) as cm:
            config.load(self.box.env)
        self.assertIn("enable-", str(cm.exception))

    def test_shipped_profile_flags_only(self):
        self.write('[profile.full]\nflags = ["enable-subscriptions"]\n')
        c = config.load(self.box.env)
        p = __import__("pdv.profiles", fromlist=["get"]).get("full", c)
        self.assertEqual(p.flags, ("enable-subscriptions",))
        self.assertEqual(p.services, ("frontend", "storybook", "exporter", "backend"))


class FlagsStartTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)
        self.cfg = self.box.root / "xdg" / "pdv"
        self.cfg.mkdir(parents=True)
        self.box.env["XDG_CONFIG_HOME"] = str(self.box.root / "xdg")

    def test_flags_reach_session_and_config_js(self):
        (self.cfg / "config.toml").write_text("""
[defaults]
flags = ["enable-login-with-ldap"]

[ws.1]
flags = ["disable-login-with-ldap"]
""")
        r = no_session(fresh_runner())
        status, out, err = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertEqual(
            env_of(session_start(r))["PENPOT_FLAGS"],
            "enable-login-with-ldap disable-login-with-ldap")
        js = self.box.workspaces / "ws1" / config_js.PATH
        self.assertEqual(
            js.read_text(),
            'var penpotFlags = "enable-login-with-ldap disable-login-with-ldap"; // pdv:managed\n')
        env_file = config_env.path_for(self.box.workspaces / "ws1")
        text = env_file.read_text()
        self.assertIn("# pdv-config-env-version: 1", text)
        self.assertIn(
            "PENPOT_FLAGS=enable-login-with-ldap disable-login-with-ldap", text)
        self.assertIn("PENPOT_DEVENV_FRONTEND_HEAP=", text)
        # pdv's backend start puts them again after _env's own words (D76).
        self.assertEqual(env_of(session_start(r))["PENPOT_DEVENV_FLAGS"],
                         "enable-login-with-ldap disable-login-with-ldap")
        self.assertIn("PENPOT_DEVENV_FLAGS=enable-login-with-ldap disable-login-with-ldap", text)

    def test_mcp_service_adds_enable_mcp(self):
        (self.cfg / "config.toml").write_text(
            '[defaults]\nflags = ["enable-subscriptions"]\n')
        r = no_session(fresh_runner())
        status, _, err = self.box.run(
            r, "ws", "start", "--ws", "1", "--services", "frontend,mcp")
        self.assertEqual(status, 0, err)
        self.assertEqual(
            env_of(session_start(r))["PENPOT_FLAGS"],
            "enable-subscriptions enable-mcp")

    def test_config_command_shows_flags(self):
        (self.cfg / "config.toml").write_text(
            '[defaults]\nflags = ["enable-subscriptions"]\n')
        status, out, err = self.box.run(fresh_runner(), "config", "--ws", "0")
        self.assertEqual(status, 0, err)
        self.assertIn("enable-subscriptions", out)
        self.assertIn("flags", out)


class ConfigEnvWriteTest(unittest.TestCase):
    def test_atomic_write(self):
        box = Sandbox(self)
        path = config_env.write(box.checkout, [
            ("PENPOT_FLAGS", "enable-x"),
            ("PENPOT_DEVENV_CLEAN_CACHE", "auto"),
        ])
        self.assertEqual(path, box.checkout / ".devenv" / "config.env")
        text = path.read_text()
        self.assertTrue(text.startswith("# pdv-config-env-version: 1\n"))
        self.assertIn("PENPOT_FLAGS=enable-x\n", text)
        self.assertEqual(path.stat().st_mode & 0o777, 0o664)


class PlainStartFlagsTest(unittest.TestCase):
    def test_a_configured_mcp_flag_opens_the_mcp_window_of_a_plain_start(self):
        box = Sandbox(self)
        box.copy(1)
        cfg = box.root / "xdg" / "pdv"
        cfg.mkdir(parents=True)
        box.env["XDG_CONFIG_HOME"] = str(box.root / "xdg")
        (cfg / "config.toml").write_text('[defaults]\nflags = ["enable-mcp"]\n')
        r = fresh_runner()
        status, _, err = box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0, err)
        opened = [a[-1] if "rename-window" in a else a[a.index("-n") + 1]
                  for a in r.argvs() if "rename-window" in a or "new-window" in a]
        self.assertEqual(opened, ["frontend watch", "frontend storybook", "exporter", "backend", "mcp"])


class McpFlagSelectionTest(unittest.TestCase):
    """The flag brings the mcp service to any start with services, from the shell or the file; never to none."""

    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def opened(self, *args, env=None, config_text=None):
        from .test_ws_start import opened
        if config_text:
            cfg = self.box.root / "xdg" / "pdv"
            cfg.mkdir(parents=True, exist_ok=True)
            (cfg / "config.toml").write_text(config_text)
            self.box.env["XDG_CONFIG_HOME"] = str(self.box.root / "xdg")
        r = fresh_runner()
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1", *args,
                                      env={**self.box.env, **(env or {})})
        self.assertEqual(status, 0, err)
        return opened(r)

    def test_no_services_stays_empty_with_the_flag_in_the_shell(self):
        self.assertEqual(self.opened("--no-services", env={"PENPOT_FLAGS": "enable-mcp"}), [])

    def test_the_configured_flag_adds_mcp_to_a_selection(self):
        self.assertEqual(self.opened("--services", "backend", config_text='[defaults]\nflags = ["enable-mcp"]\n'),
                         ["backend", "mcp"])

    def test_the_shell_flag_adds_mcp_to_a_selection(self):
        self.assertEqual(self.opened("--services", "backend", env={"PENPOT_FLAGS": "enable-mcp"}),
                         ["backend", "mcp"])


if __name__ == "__main__":
    unittest.main()
