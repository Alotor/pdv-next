import tempfile
import unittest
from pathlib import Path

from pdv import devenv_dir, logs
from pdv.command import PdvError
from pdv.runner import Result

from .fake import FakeRunner, Sandbox, starts

STATE = starts("docker", "inspect", "-f", "{{.State.Status}}")


class StripAnsiTest(unittest.TestCase):
    def test_strips_csi(self):
        self.assertEqual(logs.strip_ansi("\x1b[31mred\x1b[0m"), "red")


class ParseSinceTest(unittest.TestCase):
    def test_minutes(self):
        delta, tail = logs.parse_since("5m")
        self.assertEqual(delta.total_seconds(), 300)
        self.assertGreaterEqual(tail, 200)

    def test_invalid(self):
        with self.assertRaises(PdvError) as cm:
            logs.parse_since("nope")
        self.assertEqual(cm.exception.status, 2)


class DevenvLayoutTest(unittest.TestCase):
    def test_creates_dirs_and_gitignore(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            devenv_dir.ensure_layout(source)
            self.assertTrue((source / ".devenv" / "logs").is_dir())
            self.assertTrue((source / ".devenv" / "locks").is_dir())
            text = (source / ".devenv" / ".gitignore").read_text()
            self.assertIn("logs/", text)
            self.assertIn("locks/", text)


class SvcLogsTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
        self.ws = self.box.copy(1)
        log = devenv_dir.log_file(self.ws, "backend")
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("\x1b[32mhello\x1b[0m\nworld\n")

    def test_prints_stripped_log(self):
        r = FakeRunner().on(STATE, Result(0, "running\n"))
        status, out, err = self.box.run(r, "svc", "logs", "--ws", "1", "backend")
        self.assertEqual(status, 0, err)
        self.assertIn("hello", out)
        self.assertNotIn("\x1b[", out)
        self.assertIn("world", out)

    def test_missing_log(self):
        r = FakeRunner().on(STATE, Result(0, "running\n"))
        status, _, err = self.box.run(r, "svc", "logs", "--ws", "1", "frontend")
        self.assertEqual(status, 1)
        self.assertIn("no log", err)


if __name__ == "__main__":
    unittest.main()
