"""Developer config.toml: [defaults] profile and [profile.NAME] services."""

import unittest

from pdv import config, profiles
from pdv.command import PdvError

from .fake import Sandbox
from .test_ws_start import env_of, fresh_runner, no_session, session_start
from pdv import services


class ConfigLoadTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.cfg = self.box.root / "xdg" / "pdv"
        self.cfg.mkdir(parents=True)
        self.box.env["XDG_CONFIG_HOME"] = str(self.box.root / "xdg")

    def write(self, text: str):
        (self.cfg / "config.toml").write_text(text)

    def test_missing_file_is_empty(self):
        c = config.load(self.box.env)
        self.assertIsNone(c.default_profile)
        self.assertEqual(c.profile_services, {})

    def test_reads_default_profile_and_custom(self):
        self.write("""
[defaults]
profile = "light"

[profile.light]
services = ["frontend", "backend"]
""")
        c = config.load(self.box.env)
        self.assertEqual(c.default_profile, "light")
        self.assertEqual(c.profile_services["light"], ("frontend", "backend"))
        p = profiles.get("light", c)
        self.assertEqual(p.services, ("frontend", "backend"))
        self.assertEqual(p.source, "config")

    def test_overrides_shipped_services(self):
        self.write("""
[profile.full]
services = ["frontend", "backend"]
""")
        c = config.load(self.box.env)
        p = profiles.get("full", c)
        self.assertEqual(p.services, ("frontend", "backend"))
        self.assertEqual(p.source, "config")

    def test_unknown_key_in_defaults(self):
        self.write("[defaults]\nprofile = \"frontend\"\nheap = \"2g\"\n")
        with self.assertRaises(PdvError) as cm:
            config.load(self.box.env)
        self.assertIn("heap", str(cm.exception))
        self.assertIn(str(self.cfg / "config.toml"), str(cm.exception))

    def test_unknown_service_in_profile(self):
        self.write("[profile.x]\nservices = [\"nope\"]\n")
        with self.assertRaises(PdvError) as cm:
            config.load(self.box.env)
        self.assertIn("nope", str(cm.exception))

    def test_reads_default_services(self):
        self.write('[defaults]\nservices = ["frontend:static", "backend"]\n')
        c = config.load(self.box.env)
        self.assertEqual(c.default_services, ("frontend:static", "backend"))
        self.assertIsNone(c.default_profile)

    def test_default_services_may_be_empty(self):
        self.write("[defaults]\nservices = []\n")
        self.assertEqual(config.load(self.box.env).default_services, ())

    def test_default_profile_and_services_conflict(self):
        self.write('[defaults]\nprofile = "frontend"\nservices = ["backend"]\n')
        with self.assertRaises(PdvError) as cm:
            config.load(self.box.env)
        self.assertIn("both profile and services", str(cm.exception))

    def test_unknown_service_in_defaults(self):
        self.write('[defaults]\nservices = ["nope"]\n')
        with self.assertRaises(PdvError) as cm:
            config.load(self.box.env)
        self.assertIn("[defaults] services", str(cm.exception))

    def test_unknown_table_is_an_error(self):
        self.write('[frontned]\nshadow_heap = "2g"\n')
        with self.assertRaises(PdvError) as cm:
            config.load(self.box.env)
        self.assertIn("frontned", str(cm.exception))
        self.assertIn(str(self.cfg / "config.toml"), str(cm.exception))

    def test_unknown_top_level_key_is_an_error(self):
        self.write('profile = "frontend"\n')
        with self.assertRaises(PdvError) as cm:
            config.load(self.box.env)
        self.assertIn("profile", str(cm.exception))

    def test_unknown_key_in_pdv(self):
        self.write('[pdv]\nrepos = "~/penpot"\n')
        with self.assertRaises(PdvError) as cm:
            config.load(self.box.env)
        self.assertIn("repos", str(cm.exception))

    def test_agents_default_profile(self):
        self.write('[agents]\ndefault_profile = "backend"\n')
        self.assertEqual(config.load(self.box.env).agent_profile, "backend")

    def test_agents_default_profile_may_be_a_custom_one(self):
        self.write('[agents]\ndefault_profile = "lean"\n\n[profile.lean]\nservices = ["backend"]\n')
        self.assertEqual(config.load(self.box.env).agent_profile, "lean")

    def test_agents_unknown_profile(self):
        self.write('[agents]\ndefault_profile = "nope"\n')
        with self.assertRaises(PdvError) as cm:
            config.load(self.box.env)
        self.assertIn("nope", str(cm.exception))

    def test_agents_unknown_key(self):
        self.write('[agents]\nprofile = "agent"\n')
        with self.assertRaises(PdvError) as cm:
            config.load(self.box.env)
        self.assertIn("[agents]", str(cm.exception))

    def test_ignores_pdv_section(self):
        self.write(f'[pdv]\nrepo = "{self.box.checkout}"\n\n[defaults]\nprofile = "frontend"\n')
        c = config.load(self.box.env)
        self.assertEqual(c.default_profile, "frontend")


class DefaultProfileStartTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)
        self.cfg = self.box.root / "xdg" / "pdv"
        self.cfg.mkdir(parents=True)
        self.box.env["XDG_CONFIG_HOME"] = str(self.box.root / "xdg")

    def test_ws_start_uses_defaults_profile(self):
        (self.cfg / "config.toml").write_text("[defaults]\nprofile = \"frontend\"\n")
        r = no_session(fresh_runner())
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))[services.VARIABLE], "frontend,backend")

    def test_ws_start_uses_defaults_services(self):
        (self.cfg / "config.toml").write_text('[defaults]\nservices = ["frontend:static", "backend"]\n')
        r = no_session(fresh_runner())
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))[services.VARIABLE], "frontend:static,backend")

    def test_ws_services_beat_defaults_services(self):
        (self.cfg / "config.toml").write_text(
            '[defaults]\nservices = ["backend"]\n\n[ws.1]\nprofile = "frontend"\n')
        r = no_session(fresh_runner())
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))[services.VARIABLE], "frontend,backend")

    def test_config_shows_defaults_services(self):
        (self.cfg / "config.toml").write_text('[defaults]\nservices = ["backend"]\n')
        status, out, err = self.box.run(fresh_runner(), "config", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertRegex(out, r"services\s+backend\s+\(config \[defaults\]\)")

    def test_explicit_services_wins_over_defaults_profile(self):
        (self.cfg / "config.toml").write_text("[defaults]\nprofile = \"full\"\n")
        r = no_session(fresh_runner())
        status, _, err = self.box.run(
            r, "ws", "start", "--ws", "1", "--services", "backend")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))[services.VARIABLE], "backend")

    def test_profiles_list_includes_custom(self):
        (self.cfg / "config.toml").write_text(
            "[profile.shell]\nservices = []\n")
        status, out, err = self.box.run(fresh_runner(), "profiles", "list")
        self.assertEqual(status, 0, err)
        self.assertIn("shell", out)
        self.assertIn("(none)", out)
        self.assertIn("(config)", out)


if __name__ == "__main__":
    unittest.main()
