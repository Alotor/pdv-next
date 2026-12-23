import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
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


class TimestampFilterTest(unittest.TestCase):
    def test_parse_line_time(self):
        ts = logs.parse_line_time("[2026-12-16T14:07:00+0100] hello")
        self.assertIsNotNone(ts)
        self.assertEqual(ts.year, 2026)
        self.assertEqual(logs.strip_line_timestamp("[2026-12-16T14:07:00+0100] hello"),
                         "hello")
        self.assertIsNone(logs.parse_line_time("no stamp"))

    def test_lines_since_filters_by_timestamp(self):
        now = datetime(2026, 12, 16, 14, 10, 0, tzinfo=timezone(timedelta(hours=1)))
        lines = [
            "[2026-12-16T14:00:00+0100] old",
            "[2026-12-16T14:08:00+0100] recent",
            "[2026-12-16T14:09:30+0100] newer",
        ]
        kept, used = logs.lines_since(lines, timedelta(minutes=5), now=now)
        self.assertTrue(used)
        self.assertEqual(kept, lines[1:])

    def test_read_plain_since_with_timestamps(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "svc.log"
            path.write_text(
                "[2026-12-16T14:00:00+0100] old\n"
                "[2026-12-16T14:08:00+0100] recent\n"
            )
            now = datetime(2026, 12, 16, 14, 10, 0, tzinfo=timezone(timedelta(hours=1)))
            text = logs.read_plain(path, since=timedelta(minutes=5), now=now)
            self.assertIn("recent", text)
            self.assertNotIn("old", text)

    def test_read_plain_since_fallback_without_timestamps(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "svc.log"
            path.write_text("a\nb\nc\nd\ne\n")
            text = logs.read_plain(path, since=timedelta(minutes=5), since_fallback_tail=2)
            self.assertEqual(text, "d\ne\n")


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

    def test_git_sees_nothing_pdv_writes(self):
        """The ignore file ignores itself, so a checkout pdv starts stays clean."""
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            subprocess.run(["git", "init", "-q", str(source)], check=True)
            devenv_dir.ensure_layout(source)
            for rel in ("logs/frontend.log", "run/frontend-shadow.stamp", "bin/frontend-watch", "config.env"):
                (source / ".devenv" / rel).parent.mkdir(parents=True, exist_ok=True)
                (source / ".devenv" / rel).write_text("x")
            status = subprocess.run(["git", "-C", str(source), "status", "--porcelain", "-uall"],
                                    capture_output=True, text=True, check=True).stdout
            self.assertEqual(status, "")


class SvcLogsTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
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

    def test_since_filters_timestamped_lines(self):
        log = devenv_dir.log_file(self.ws, "backend")
        now = datetime.now().astimezone()
        old = (now - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S%z")
        recent = (now - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%S%z")
        log.write_text(f"[{old}] old\n[{recent}] recent\n")
        r = FakeRunner().on(STATE, Result(0, "running\n"))
        status, out, err = self.box.run(
            r, "svc", "logs", "--ws", "1", "--since", "5m", "backend")
        self.assertEqual(status, 0, err)
        self.assertIn("recent", out)
        self.assertNotIn("old", out)

    def test_missing_log(self):
        r = FakeRunner().on(STATE, Result(0, "running\n"))
        status, _, err = self.box.run(r, "svc", "logs", "--ws", "1", "frontend")
        self.assertEqual(status, 1)
        self.assertIn("no log", err)


if __name__ == "__main__":
    unittest.main()
