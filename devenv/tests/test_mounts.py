"""Extra host directories mounted in the container (item 4B.7, D63, C5)."""

import json
import unittest
from pathlib import Path

from pdv import config, last_start, mounts
from pdv.command import PdvError
from pdv.runner import Result

from .fake import Sandbox, compose_project
from .test_ws_start import fresh_runner, no_session

CONTAINER = "penpot-devenv-ws1-main"


def up_call(r):
    return next(a for a in r.argvs() if compose_project(a) == "penpotdev-ws1" and "up" in a)


def files_of(argv):
    return [argv[i + 1] for i, a in enumerate(argv) if a == "-f"]


class ParseTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.home = self.box.root / "home"
        (self.home / "notes").mkdir(parents=True)
        (self.home / "data").mkdir()

    def parse(self, spec, source="flag"):
        return mounts.parse(spec, source, str(self.home))

    def test_the_target_defaults_under_mnt(self):
        m = self.parse("~/notes")
        self.assertEqual((m.host, m.target, m.readonly), (self.home / "notes", "/home/penpot/mnt/notes", False))
        self.assertEqual(m.text, f"{self.home}/notes:/home/penpot/mnt/notes")

    def test_a_relative_target_is_under_home_and_ro_is_read_only(self):
        m = self.parse(f"{self.home}/data:data/set:ro")
        self.assertEqual((m.target, m.readonly), ("/home/penpot/data/set", True))
        self.assertEqual(self.parse("~/data:/data").target, "/data")
        self.assertTrue(self.parse("~/data:ro").readonly)
        self.assertEqual(self.parse("~/data:ro").target, "/home/penpot/mnt/data")

    def test_refusals(self):
        for spec, words in (("notes", "absolute"), ("~other/notes", "absolute"),
                            ("~/missing", "no such directory"), ("~/notes:a:b:ro", "HOST[:CONTAINER]"),
                            ("~/notes:penpot", "pdv mounts itself"),
                            ("~/notes:/home/penpot/penpot/x", "pdv mounts itself"),
                            ("~/notes:workdir", "pdv mounts itself"),
                            ("~/notes:.config/opencode/x", "pdv mounts itself"),
                            ("~/notes:/home/penpot", "home or root"), ("", "non-empty")):
            with self.subTest(spec=spec):
                with self.assertRaises(mounts.MountError) as cm:
                    self.parse(spec)
                self.assertIn(words, str(cm.exception))

    def test_two_mounts_on_one_target(self):
        with self.assertRaises(mounts.MountError) as cm:
            mounts.check_targets([self.parse("~/notes:/x", "config [container]"), self.parse("~/data:/x")])
        self.assertIn("two mounts on /x", str(cm.exception))
        self.assertIn("config [container]", str(cm.exception))

    def test_the_compose_file(self):
        run = self.box.root / "run"
        path = mounts.compose_file(run, [self.parse("~/notes"), self.parse("~/data:/data:ro")])
        text = path.read_text()
        self.assertIn(f'"{mounts.LABEL}": "{self.home}/notes:/home/penpot/mnt/notes {self.home}/data:/data:ro"',
                      text)
        self.assertIn(f'source: "{self.home}/data"\n        target: "/data"\n        read_only: true', text)
        self.assertIsNone(mounts.compose_file(run, []))
        self.assertFalse(path.exists())


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.home = self.box.root / "home"
        for name in ("notes", "data", "ws1only", "prof"):
            (self.home / name).mkdir(parents=True)
        self.cfg = self.box.root / "xdg" / "pdv"
        self.cfg.mkdir(parents=True)
        self.env = {**self.box.env, "XDG_CONFIG_HOME": str(self.box.root / "xdg")}

    def load(self, text):
        (self.cfg / "config.toml").write_text(text)
        return config.load(self.env)

    def test_the_lists_join_container_profile_ws_then_flags(self):
        dev = self.load('[container]\nmounts = ["~/notes"]\n\n'
                        '[profile.lean]\nservices = ["backend"]\ncontainer.mounts = ["~/prof"]\n\n'
                        '[ws.1]\ncontainer.mounts = ["~/ws1only:/w:ro"]\n')
        found = config.resolve_mounts(dev, 1, profile_name="lean", flag_specs=["~/data"], home=str(self.home))
        self.assertEqual([(m.target, m.source) for m in found], [
            ("/home/penpot/mnt/notes", "config [container]"),
            ("/home/penpot/mnt/prof", "config [profile.lean]"),
            ("/w", "config [ws.1]"),
            ("/home/penpot/mnt/data", "flag")])
        self.assertEqual([m.target for m in config.resolve_mounts(dev, 2)], ["/home/penpot/mnt/notes"])

    def test_mistakes_name_the_file_and_the_key(self):
        for text, words in (('[container]\nmounts = ["~/missing"]\n', "[container] mounts"),
                            ('[container]\nmounts = "~/notes"\n', "must be a list"),
                            ('[ws.1]\ncontainer.memory = "8g"\n', "[ws.1.container]"),
                            ('[ws.1]\ncontainer.mounts = ["~/notes:penpot"]\n', "pdv mounts itself")):
            with self.subTest(text=text):
                with self.assertRaises(PdvError) as cm:
                    self.load(text)
                self.assertIn(words, str(cm.exception))
                self.assertIn(str(self.cfg / "config.toml"), str(cm.exception))

    def test_a_flag_on_a_configured_target_is_refused(self):
        dev = self.load('[container]\nmounts = ["~/notes:/x"]\n')
        with self.assertRaises(PdvError) as cm:
            config.resolve_mounts(dev, 1, flag_specs=["~/data:/x"], home=str(self.home))
        self.assertIn("two mounts on /x", str(cm.exception))

    def test_pdv_config_lists_them_with_their_sources(self):
        self.load('[container]\nmounts = ["~/notes"]\n\n[ws.1]\ncontainer.mounts = ["~/data:/data:ro"]\n')
        status, out, err = self.box.run(fresh_runner(), "config", "--ws", "1", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertRegex(out, r"container\.mounts\s+\S+/notes:/home/penpot/mnt/notes\s+\(config \[container\]\)")
        self.assertRegex(out, r"container\.mounts\s+\S+/data:/data:ro\s+\(config \[ws\.1\]\)")
        status, out, err = self.box.run(fresh_runner(), "config", "--ws", "1", "--json", env=self.env)
        self.assertEqual([m["source"] for m in json.loads(out)["container.mounts"]],
                         ["config [container]", "config [ws.1]"])


class StartTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)
        self.home = self.box.root / "home"
        (self.home / "notes").mkdir(parents=True)

    def test_no_mount_adds_no_file(self):
        r = no_session(fresh_runner())
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1", "--services", "backend")
        self.assertEqual(status, 0, err)
        self.assertFalse(any(f.endswith("mounts.yml") for f in files_of(up_call(r))))

    def test_a_mount_flag_adds_pdvs_file(self):
        r = no_session(fresh_runner())
        status, out, err = self.box.run(r, "ws", "start", "--ws", "1", "--services", "backend",
                                        "--mount", "~/notes:ro")
        self.assertEqual(status, 0, err)
        [path] = [f for f in files_of(up_call(r)) if f.endswith("mounts.yml")]
        self.assertEqual(path, str(self.box.workspaces / "ws1" / ".devenv" / "run" / "mounts.yml"))
        self.assertIn(f'target: "/home/penpot/mnt/notes"', Path(path).read_text())
        self.assertIn(f"mounting {self.home}/notes -> /home/penpot/mnt/notes (read-only)", out)
        record = json.loads(last_start.path(self.box.env, CONTAINER).read_text())
        self.assertEqual(record["mount"], ["~/notes:ro"])

    def test_a_refused_mount_touches_nothing(self):
        r = no_session(fresh_runner())
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1", "--mount", "~/missing")
        self.assertEqual(status, 2)
        self.assertIn("--mount ~/missing", err)
        self.assertFalse(any(compose_project(a) == "penpotdev-ws1" for a in r.argvs()))

    def test_a_running_container_with_other_mounts_gets_the_recreate_note(self):
        r = fresh_runner(state="running").on(
            lambda a: a[:3] == ["docker", "inspect", "-f"] and mounts.LABEL in a[3], Result(0, "<no value>\n"))
        status, out, err = self.box.run(r, "ws", "start", "--ws", "1", "--mount", "~/notes")
        self.assertEqual(status, 0, err)
        self.assertIn("extra mounts differ", out)
        self.assertIn("--recreate", out)

    def test_a_running_container_with_the_same_mounts_says_nothing(self):
        label = f"{self.home}/notes:/home/penpot/mnt/notes"
        r = fresh_runner(state="running").on(
            lambda a: a[:3] == ["docker", "inspect", "-f"] and mounts.LABEL in a[3], Result(0, label + "\n"))
        status, out, err = self.box.run(r, "ws", "start", "--ws", "1", "--mount", "~/notes")
        self.assertEqual(status, 0, err)
        self.assertNotIn("extra mounts differ", out)


if __name__ == "__main__":
    unittest.main()
