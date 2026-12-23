"""Developer config.toml: [container], [ws.N], and `pdv config`."""

import json
import unittest

from pdv import config
from pdv.command import PdvError

from .fake import Sandbox
from .test_ws_start import opened, env_of, fresh_runner, no_session, session_start
from .test_ws_start_recreate import first
from .test_workspace import COPYING, git, ups
from pdv import services


class ContainerAndWsLoadTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.cfg = self.box.root / "xdg" / "pdv"
        self.cfg.mkdir(parents=True)
        self.box.env["XDG_CONFIG_HOME"] = str(self.box.root / "xdg")

    def write(self, text: str):
        (self.cfg / "config.toml").write_text(text)

    def test_reads_container_and_ws(self):
        self.write("""
[container]
workdir = "~/work"
opencode_config = "~/oc"

[ws.1]
profile = "frontend"

[ws.2]
services = ["backend"]
""")
        c = config.load(self.box.env)
        self.assertEqual(c.workdir, "~/work")
        self.assertEqual(c.opencode_config, "~/oc")
        self.assertEqual(c.workspaces[1].profile, "frontend")
        self.assertIsNone(c.workspaces[1].services)
        self.assertEqual(c.workspaces[2].services, ("backend",))

    def test_ws_cannot_set_both_profile_and_services(self):
        self.write("[ws.1]\nprofile = \"frontend\"\nservices = [\"backend\"]\n")
        with self.assertRaises(PdvError) as cm:
            config.load(self.box.env)
        self.assertIn("both profile and services", str(cm.exception))

    def test_unknown_container_key(self):
        self.write("[container]\nfoo = \"bar\"\n")
        with self.assertRaises(PdvError) as cm:
            config.load(self.box.env)
        self.assertIn("foo", str(cm.exception))

    def test_ws_needs_profile_or_services(self):
        self.write("[ws.1]\n")
        with self.assertRaises(PdvError) as cm:
            config.load(self.box.env)
        self.assertIn("resource key", str(cm.exception))

    def test_resolve_ws_override_beats_defaults(self):
        self.write("""
[defaults]
profile = "full"

[ws.1]
services = ["frontend"]
""")
        c = config.load(self.box.env)
        r = config.resolve(c, 1)
        self.assertEqual(r.services.value, "frontend")
        self.assertEqual(r.services.source, "config [ws.1]")
        self.assertIsNone(r.profile.value)
        r0 = config.resolve(c, 0)
        self.assertEqual(r0.profile.value, "full")
        self.assertEqual(r0.services.source, "config [defaults]")


class ConfigCommandTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.cfg = self.box.root / "xdg" / "pdv"
        self.cfg.mkdir(parents=True)
        self.box.env["XDG_CONFIG_HOME"] = str(self.box.root / "xdg")

    def test_no_file_shows_defaults(self):
        status, out, err = self.box.run(fresh_runner(), "config", "--ws", "0")
        self.assertEqual(status, 0, err)
        self.assertIn("(no ~/.config/pdv/config.toml)", out)
        self.assertIn("(none)", out)
        self.assertIn("(default)", out)

    def test_json_shows_sources(self):
        (self.cfg / "config.toml").write_text("""
[defaults]
profile = "frontend"

[container]
opencode_config = "/tmp/oc"
""")
        status, out, err = self.box.run(fresh_runner(), "config", "--ws", "0", "--json")
        self.assertEqual(status, 0, err)
        data = json.loads(out)
        self.assertEqual(data["workspace"], 0)
        self.assertEqual(data["profile"]["value"], "frontend")
        self.assertEqual(data["profile"]["source"], "config [defaults]")
        self.assertEqual(data["services"]["value"], "frontend,backend")
        self.assertEqual(data["opencode_config"]["value"], "/tmp/oc")
        self.assertEqual(data["opencode_config"]["source"], "config [container]")


class WsOverrideStartTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)
        self.cfg = self.box.root / "xdg" / "pdv"
        self.cfg.mkdir(parents=True)
        self.box.env["XDG_CONFIG_HOME"] = str(self.box.root / "xdg")

    def test_ws_profile_on_start(self):
        (self.cfg / "config.toml").write_text("""
[defaults]
profile = "full"

[ws.1]
profile = "frontend"
""")
        r = no_session(fresh_runner())
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))[services.VARIABLE], "frontend,backend")

    def test_ws_services_list(self):
        (self.cfg / "config.toml").write_text("[ws.1]\nservices = [\"backend\"]\n")
        r = no_session(fresh_runner())
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))[services.VARIABLE], "backend")

    def test_a_mode_in_the_profile_reaches_the_session_and_the_window(self):
        r = no_session(fresh_runner())
        status, out, err = self.box.run(r, "ws", "start", "--ws", "1", "--profile", "backend")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))[services.VARIABLE], "frontend:static,backend")
        self.assertIn("frontend static", opened(r))
        self.assertIn("(frontend:static, backend)", out)

    def test_a_mode_in_a_config_list(self):
        (self.cfg / "config.toml").write_text("[ws.1]\nservices = [\"frontend:static\", \"backend\"]\n")
        r = no_session(fresh_runner())
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertEqual(opened(r)[:2], ["frontend static", "backend"])

    def test_an_unknown_mode_in_config_is_refused(self):
        (self.cfg / "config.toml").write_text("[ws.1]\nservices = [\"frontend:fast\"]\n")
        status, _, err = self.box.run(no_session(fresh_runner()), "ws", "start", "--ws", "1")
        self.assertEqual(status, 2)
        self.assertIn("frontend:fast", err)

    def test_flag_wins_over_ws(self):
        (self.cfg / "config.toml").write_text("[ws.1]\nprofile = \"full\"\n")
        r = no_session(fresh_runner())
        status, _, err = self.box.run(
            r, "ws", "start", "--ws", "1", "--services", "frontend")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))[services.VARIABLE], "frontend")


class BackendUriTest(unittest.TestCase):
    """backend_uri in [defaults] and [ws.N]: the address `backend:remote` uses."""

    NGINX = "location /api { proxy_pass http://127.0.0.1:6060/api; }\n"

    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)
        self.cfg = self.box.root / "xdg" / "pdv"
        self.cfg.mkdir(parents=True)
        self.box.env["XDG_CONFIG_HOME"] = str(self.box.root / "xdg")

    def write(self, text):
        (self.cfg / "config.toml").write_text(text)

    def runner(self):
        return (no_session(fresh_runner())
                .on(lambda a: a[:2] == ["docker", "exec"] and "cat" in a
                    and any("nginx.conf" in x for x in a), stdout=self.NGINX))

    def remote_starts(self, r):
        return [a for a in r.argvs() if a[:2] == ["docker", "cp"]
                and a[-1].endswith(":/tmp/pdv-nginx-remote.conf")]

    def test_the_config_uri_serves_backend_remote(self):
        self.write('[defaults]\nbackend_uri = "https://hourly.penpot.dev/"\n')
        r = self.runner()
        status, out, err = self.box.run(
            r, "ws", "start", "--ws", "1", "--services", "frontend,backend:remote")
        self.assertEqual(status, 0, err)
        self.assertTrue(self.remote_starts(r))
        self.assertIn("https://hourly.penpot.dev (remote)", out)

    def test_a_config_list_may_ask_for_the_remote_backend(self):
        self.write('[ws.1]\nservices = ["frontend:static", "backend:remote"]\n'
                   'backend_uri = "https://hourly.penpot.dev"\n')
        r = self.runner()
        status, out, err = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertEqual(opened(r)[:1], ["frontend static"])
        self.assertNotIn("backend", opened(r))
        self.assertTrue(self.remote_starts(r))

    def test_ws_wins_over_defaults_and_the_flag_over_both(self):
        self.write('[defaults]\nbackend_uri = "https://a.example"\n'
                   '[ws.1]\nbackend_uri = "https://b.example"\n')
        dev = config.load(self.box.env)
        self.assertEqual(config.resolve_backend_uri(dev, 1),
                         config.Setting("https://b.example", "config [ws.1]"))
        self.assertEqual(config.resolve_backend_uri(dev, 2),
                         config.Setting("https://a.example", "config [defaults]"))
        self.assertEqual(config.resolve_backend_uri(dev, 1, "https://c.example/").value,
                         "https://c.example")

    def test_the_config_uri_alone_keeps_the_local_backend(self):
        self.write('[defaults]\nbackend_uri = "https://hourly.penpot.dev"\n')
        r = self.runner()
        status, _, err = self.box.run(
            r, "ws", "start", "--ws", "1", "--services", "frontend,backend")
        self.assertEqual(status, 0, err)
        self.assertFalse(self.remote_starts(r))
        self.assertIn("backend", opened(r))

    def test_a_profile_carries_its_backend(self):
        self.write('[defaults]\nbackend_uri = "https://a.example"\n'
                   '[profile.hourly]\nservices = ["frontend", "backend:remote"]\n'
                   'backend_uri = "https://hourly.penpot.dev"\n')
        r = self.runner()
        status, out, err = self.box.run(r, "ws", "start", "--ws", "1", "--profile", "hourly")
        self.assertEqual(status, 0, err)
        self.assertTrue(self.remote_starts(r))
        self.assertIn("https://hourly.penpot.dev (remote)", out)
        status, out, _ = self.box.run(fresh_runner(), "config", "--ws", "2")
        self.assertRegex(out, r"backend_uri\s+https://a.example\s+\(config \[defaults\]\)")

    def test_a_bad_uri_is_refused(self):
        self.write('[defaults]\nbackend_uri = "hourly.penpot.dev"\n')
        status, _, err = self.box.run(fresh_runner(), "ws", "start", "--ws", "1")
        self.assertEqual(status, 2)
        self.assertIn("[defaults] backend_uri", err)

    def test_pdv_config_shows_it(self):
        self.write('[ws.1]\nbackend_uri = "https://hourly.penpot.dev"\n')
        status, out, err = self.box.run(fresh_runner(), "config", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertRegex(out, r"backend_uri\s+https://hourly.penpot.dev\s+\(config \[ws.1\]\)")


class ContainerPathsStartTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.workdir = self.box.root / "work"
        self.checkout = self.workdir / "penpot"
        self.checkout.mkdir(parents=True)
        git(self.checkout, "init", "-q")
        for rel in ("docker/devenv/docker-compose.main.yml", "docker/devenv/docker-compose.infra.yml",
                    "docker/devenv/docker-compose.workdir.yml",
                    "docker/devenv/docker-compose.opencode.yml"):
            (self.checkout / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.checkout / rel).write_text("")
        (self.checkout / "docker/devenv/defaults.env").write_text(
            (self.box.checkout / "docker/devenv/defaults.env").read_text())
        for d in ("frontend", "backend", ".devenv"):
            (self.checkout / d).mkdir()
        self.oc = self.box.root / "oc"
        self.oc.mkdir()
        self.cfg = self.box.root / "xdg" / "pdv"
        self.cfg.mkdir(parents=True)
        self.env = {
            "PDV_CHECKOUT": str(self.checkout),
            "XDG_CONFIG_HOME": str(self.box.root / "xdg"),
            "HOME": str(self.box.root),
        }

    def runner(self):
        return first(fresh_runner(), COPYING)

    def test_container_workdir_and_opencode(self):
        (self.cfg / "config.toml").write_text(f"""
[container]
workdir = "{self.workdir}"
opencode_config = "{self.oc}"
""")
        r = self.runner()
        status, out, err = self.box.run(r, "ws", "start", env=self.env)
        self.assertEqual(status, 0, err)
        [up] = ups(r, 0)
        self.assertIn("docker/devenv/docker-compose.workdir.yml", up)
        self.assertIn("docker/devenv/docker-compose.opencode.yml", up)
        call = r.find(lambda a: a is up)[0]
        self.assertEqual(call.env["PENPOT_WORKDIR"], str(self.workdir))
        self.assertEqual(call.env["PENPOT_OPENCODE_CONFIG_DIR"], str(self.oc.resolve()))
        self.assertIn("mounting workdir", out)
        self.assertIn("mounting personal opencode config", out)

    def test_flag_workdir_wins(self):
        # Point config at a missing workdir so the flag must win.
        (self.cfg / "config.toml").write_text(f"""
[container]
workdir = "{self.box.root / 'missing'}"
""")
        r = self.runner()
        status, _, err = self.box.run(
            r, "ws", "start", "--workdir", str(self.workdir), env=self.env)
        self.assertEqual(status, 0, err)
        [up] = ups(r, 0)
        call = r.find(lambda a: a is up)[0]
        self.assertEqual(call.env["PENPOT_WORKDIR"], str(self.workdir))

    def test_workdir_from_config_only_on_ws0(self):
        self.box.copy(1)
        (self.cfg / "config.toml").write_text(f"""
[container]
workdir = "{self.workdir}"
""")
        # Normal sandbox checkout: applying workdir would fail the checkout check.
        # ws1 must ignore [container] workdir.
        r = no_session(fresh_runner())
        env = {**self.box.env, "XDG_CONFIG_HOME": str(self.box.root / "xdg")}
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1", env=env)
        self.assertEqual(status, 0, err)
        self.assertFalse(any("workdir.yml" in " ".join(a) for a in ups(r, 1)))


if __name__ == "__main__":
    unittest.main()
