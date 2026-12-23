"""config.toml heaps and clean_cache → session and config.env."""

import json
import unittest

from pdv import config, config_env
from pdv.command import PdvError

from .fake import Sandbox
from .test_ws_start import env_of, fresh_runner, no_session, session_start



def sent_lines(r):
    """Every line sent into a window with send-keys."""
    return [a for argv in r.argvs() if "send-keys" in argv for a in argv]

class HeapsLoadTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.cfg = self.box.root / "xdg" / "pdv"
        self.cfg.mkdir(parents=True)
        self.box.env["XDG_CONFIG_HOME"] = str(self.box.root / "xdg")

    def write(self, text: str):
        (self.cfg / "config.toml").write_text(text)

    def test_reads_sections_and_ws_override(self):
        self.write("""
[frontend]
shadow_heap = "2g"
clean_cache = "never"

[backend]
heap = "1g"

[exporter]
shadow_heap = "900m"

[tests]
heap = "2g"

[ws.1]
frontend.shadow_heap = "3g"
""")
        c = config.load(self.box.env)
        self.assertEqual(c.resources.frontend_heap, "2g")
        self.assertEqual(c.resources.clean_cache, "never")
        self.assertEqual(c.resources.backend_heap, "1g")
        self.assertEqual(c.workspaces[1].resources.frontend_heap, "3g")
        res = config.resolve_resources(c, 1)
        self.assertEqual(res["frontend.shadow_heap"].value, "3g")
        self.assertIn("[ws.1]", res["frontend.shadow_heap"].source)
        self.assertEqual(res["backend.heap"].value, "1g")
        self.assertEqual(res["frontend.clean_cache"].value, "never")

    def test_bad_heap_size(self):
        self.write('[frontend]\nshadow_heap = "big"\n')
        with self.assertRaises(PdvError) as cm:
            config.load(self.box.env)
        self.assertIn("JVM size", str(cm.exception))

    def test_bad_clean_cache(self):
        self.write('[frontend]\nclean_cache = "sometimes"\n')
        with self.assertRaises(PdvError) as cm:
            config.load(self.box.env)
        self.assertIn("always", str(cm.exception))


class HeapsStartTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)
        self.cfg = self.box.root / "xdg" / "pdv"
        self.cfg.mkdir(parents=True)
        self.box.env["XDG_CONFIG_HOME"] = str(self.box.root / "xdg")

    def test_heaps_reach_session_and_config_env(self):
        (self.cfg / "config.toml").write_text("""
[frontend]
shadow_heap = "2g"
clean_cache = "never"

[backend]
heap = "768m"

[ws.1]
frontend.shadow_heap = "1536m"
""")
        r = no_session(fresh_runner())
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0, err)
        env = env_of(session_start(r))
        self.assertEqual(env["PENPOT_DEVENV_FRONTEND_HEAP"], "1536m")
        self.assertEqual(env["PENPOT_DEVENV_CLEAN_CACHE"], "never")
        self.assertEqual(env["PENPOT_DEVENV_BACKEND_HEAP"], "768m")
        # exporter / test still from pdv defaults
        self.assertEqual(env["PENPOT_DEVENV_EXPORTER_HEAP"], "1152m")
        text = config_env.path_for(self.box.workspaces / "ws1").read_text()
        self.assertIn("PENPOT_DEVENV_FRONTEND_HEAP=1536m", text)
        self.assertIn("PENPOT_DEVENV_BACKEND_HEAP=768m", text)
        self.assertIn("PENPOT_DEVENV_CLEAN_CACHE=never", text)

    def test_clean_flag_wins(self):
        (self.cfg / "config.toml").write_text(
            '[frontend]\nclean_cache = "never"\n')
        r = no_session(fresh_runner())
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1", "--clean")
        self.assertEqual(status, 0, err)
        # The session keeps the file's mode; --clean is for this start's windows only.
        self.assertEqual(env_of(session_start(r))["PENPOT_DEVENV_CLEAN_CACHE"], "never")
        self.assertIn("export PENPOT_DEVENV_CLEAN_CACHE=always", sent_lines(r))

    def test_env_wins_over_config(self):
        (self.cfg / "config.toml").write_text(
            '[frontend]\nshadow_heap = "2g"\n')
        r = no_session(fresh_runner())
        status, _, err = self.box.run(
            r, "ws", "start", "--ws", "1",
            env={**self.box.env, "PENPOT_DEVENV_FRONTEND_HEAP": "4g"})
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))["PENPOT_DEVENV_FRONTEND_HEAP"], "4g")

    def test_config_command_shows_heaps(self):
        (self.cfg / "config.toml").write_text("""
[frontend]
shadow_heap = "2g"
[backend]
heap = "1g"
""")
        status, out, err = self.box.run(fresh_runner(), "config", "--ws", "0", "--json")
        self.assertEqual(status, 0, err)
        data = json.loads(out)
        self.assertEqual(data["frontend.shadow_heap"]["value"], "2g")
        self.assertEqual(data["backend.heap"]["value"], "1g")
        self.assertEqual(data["frontend.clean_cache"]["value"], "auto")
        self.assertEqual(data["frontend.clean_cache"]["source"], "default")


if __name__ == "__main__":
    unittest.main()
