"""[container] memory and bind."""

import json
import unittest

from pathlib import Path

from pdv import compose, config
from pdv.command import PdvError
from pdv.instance import Instance
from pdv.runner import Result

from .fake import Sandbox
from .test_compose import BASES, CHECKOUT, HOST
from .test_ws_start import fresh_runner, no_session
from .test_workspace import ups
from .test_ws_start_recreate import first


class ContainerLoadTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.cfg = self.box.root / "xdg" / "pdv"
        self.cfg.mkdir(parents=True)
        self.box.env["XDG_CONFIG_HOME"] = str(self.box.root / "xdg")

    def write(self, text: str):
        (self.cfg / "config.toml").write_text(text)

    def test_reads_memory_and_bind(self):
        self.write("""
[container]
memory = "7g"
bind = "127.0.0.1"
""")
        c = config.load(self.box.env)
        self.assertEqual(c.memory, "7g")
        self.assertEqual(c.bind, "127.0.0.1")
        memory, bind = config.resolve_container(c)
        self.assertEqual(memory.value, "7g")
        self.assertEqual(bind.value, "127.0.0.1")
        self.assertEqual(bind.source, "config [container]")

    def test_default_bind(self):
        memory, bind = config.resolve_container(config.DeveloperConfig())
        self.assertIsNone(memory.value)
        self.assertEqual(bind.value, "0.0.0.0")
        self.assertEqual(bind.source, "default")

    def test_bad_bind(self):
        self.write('[container]\nbind = "localhost"\n')
        with self.assertRaises(PdvError) as cm:
            config.load(self.box.env)
        self.assertIn("IPv4", str(cm.exception))


class BindComposeTest(unittest.TestCase):
    def test_bind_prefixes_public_ports(self):
        inst = Instance(1, BASES, Path(CHECKOUT), Path("/w"))
        call = compose.instance(inst, HOST, "up", bind="127.0.0.1")
        self.assertEqual(call.env["PENPOT_PUBLIC_HTTPS_PORT"], "127.0.0.1:13449")
        self.assertEqual(call.env["PENPOT_PUBLIC_HTTP_PORT"], "127.0.0.1:13450")
        self.assertEqual(call.env["PENPOT_MCP_SERVER_PORT"], "127.0.0.1:14401")
        # OpenCode stays a bare port; the compose file already binds loopback.
        self.assertEqual(call.env["OPENCODE_EXTERNAL_PORT"], "24280")

    def test_no_bind_keeps_manage_sh_ports(self):
        inst = Instance(1, BASES, Path(CHECKOUT), Path("/w"))
        plain = compose.instance(inst, HOST, "up")
        bound = compose.instance(inst, HOST, "up", bind="0.0.0.0")
        self.assertEqual(plain.env["PENPOT_PUBLIC_HTTPS_PORT"], "13449")
        self.assertEqual(bound.env["PENPOT_PUBLIC_HTTPS_PORT"], "13449")


class ContainerStartTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)
        self.cfg = self.box.root / "xdg" / "pdv"
        self.cfg.mkdir(parents=True)
        self.box.env["XDG_CONFIG_HOME"] = str(self.box.root / "xdg")

    def test_start_applies_bind_and_memory(self):
        (self.cfg / "config.toml").write_text("""
[container]
memory = "6g"
bind = "127.0.0.1"
""")
        r = no_session(fresh_runner())
        status, out, err = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0, err)
        [up] = ups(r, 1)
        call = r.find(lambda a: a is up)[0]
        self.assertTrue(call.env["PENPOT_PUBLIC_HTTPS_PORT"].startswith("127.0.0.1:"))
        self.assertIn("publishing ports on 127.0.0.1", out)
        self.assertIn("memory limit 6g", out)
        updates = [a for a in r.argvs() if a[:2] == ["docker", "update"]]
        self.assertTrue(updates)
        self.assertIn("--memory=6g", updates[0])
        self.assertIn("--memory-swap=6g", updates[0])

    def test_memory_failure_is_a_warning(self):
        (self.cfg / "config.toml").write_text('[container]\nmemory = "6g"\n')
        r = no_session(fresh_runner())
        r = first(r, (lambda a: a[:2] == ["docker", "update"], Result(1, "", "denied")))
        status, out, err = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertIn("warning: could not set memory limit", out + err)

    def test_config_command_shows_container(self):
        (self.cfg / "config.toml").write_text("""
[container]
memory = "5g"
bind = "127.0.0.1"
""")
        status, out, err = self.box.run(fresh_runner(), "config", "--ws", "0", "--json")
        self.assertEqual(status, 0, err)
        data = json.loads(out)
        self.assertEqual(data["container.memory"]["value"], "5g")
        self.assertEqual(data["container.bind"]["value"], "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
