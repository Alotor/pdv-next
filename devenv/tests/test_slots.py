import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from pdv import confirm, slots
from pdv.context import from_environ
from pdv.runner import Result

from .fake import FakeRunner, Sandbox, compose_project, starts
from .test_ws_start import fresh_runner

STATE = starts("docker", "inspect", "-f", "{{.State.Status}}")


def docker(containers=None, volumes=()):
    """Docker answering with these containers' states and these home volumes; nothing else exists."""
    containers = containers or {}

    def state(argv):
        s = containers.get(argv[-1])
        return Result(0, f"{s}\n") if s else Result(1)

    def volume(argv):
        return Result(0 if argv[-1] in volumes else 1)

    return FakeRunner().on(STATE, state).on(starts("docker", "volume", "inspect"), volume)


class SlotsTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)

    def ctx(self, runner):
        ctx = from_environ(self.box.env, Path(__file__).parent.parent)
        ctx.run = runner
        return ctx

    def test_the_lowest_slot_never_used_is_taken_with_its_folder_and_marker(self):
        ctx = self.ctx(docker())
        self.assertEqual(slots.take(ctx), 1)
        self.assertTrue(slots.unfinished(self.box.workspaces / "ws1"))
        self.assertTrue(slots.lock_path(self.box.workspaces).is_file())

    def test_a_stopped_slot_with_work_in_it_is_not_taken(self):
        ws1 = self.box.copy(1)
        (ws1 / "uncommitted.txt").write_text("work")
        ctx = self.ctx(docker({"penpot-devenv-ws2-main": "exited"}, volumes={"penpotdev_ws3_user_data"}))
        self.assertEqual(slots.take(ctx), 4)
        self.assertEqual((ws1 / "uncommitted.txt").read_text(), "work")

    def test_two_requests_at_once_get_two_slots(self):
        taken = []

        def take():
            taken.append(slots.take(self.ctx(docker())))

        threads = [threading.Thread(target=take) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(taken), [1, 2])

    def test_a_start_killed_halfway_keeps_its_slot(self):
        ctx = self.ctx(docker())
        self.assertEqual(slots.take(ctx), 1)
        # The start died before its copy: the folder and its marker stay, so the slot is used.
        self.assertEqual(slots.take(ctx), 2)
        self.assertEqual(slots.state(ctx, 1), "unfinished")

    def test_every_slot_used_lists_them(self):
        for n in range(1, 6):
            self.box.copy(n)
        ctx = self.ctx(docker({"penpot-devenv-ws2-main": "running"}))
        with self.assertRaises(slots.PdvError) as e:
            slots.take(ctx)
        self.assertIn("every slot is used (ws1 has a checkout, ws2 running, ws3 has a checkout", str(e.exception))
        self.assertIn("--ws N", str(e.exception))


class WsStartNewTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        (self.box.checkout / ".git").mkdir()
        self.box.copy(1)

    def runner(self):
        return fresh_runner().on(starts("docker", "volume", "inspect"), returncode=1)

    def test_yes_copies_the_live_repository_into_the_new_slot(self):
        r = self.runner()
        status, out, err = self.box.run(r, "ws", "start", "--ws", "new", "--profile", "backend", "--yes")
        self.assertEqual(status, 0, err)
        self.assertIn("Start ws2: profile backend (frontend:static, backend), about 3.9 GiB.", out)
        self.assertTrue(r.find(lambda a: a[:1] == ["rsync"] and a[-1] == f"{self.box.workspaces / 'ws2'}/.git/"))
        self.assertFalse(slots.unfinished(self.box.workspaces / "ws2"))
        self.assertTrue(r.find(lambda a: compose_project(a) == "penpotdev-ws2" and "up" in a))

    def test_without_a_terminal_nothing_is_taken(self):
        r = self.runner()
        status, _, err = self.box.run(r, "ws", "start", "--ws", "new")
        self.assertEqual(status, 1)
        self.assertIn("--yes", err)
        self.assertFalse((self.box.workspaces / "ws2").exists())

    def test_an_unfinished_slot_copies_again_when_started_by_number(self):
        ws2 = self.box.workspaces / "ws2"
        ws2.mkdir()
        (ws2 / slots.MARKER).write_text("")
        r = self.runner()
        status, out, err = self.box.run(r, "ws", "start", "--ws", "2")
        self.assertEqual(status, 0, err)
        self.assertIn("has no copy", out)
        self.assertFalse(slots.unfinished(ws2))

    def test_new_takes_no_sync(self):
        status, _, err = self.box.run(self.runner(), "ws", "start", "--ws", "new", "--sync", "--yes")
        self.assertEqual(status, 2)
        self.assertIn("no --sync", err)


class MemoryNoteTest(unittest.TestCase):
    def meminfo(self, available_kb):
        f = tempfile.NamedTemporaryFile("w", suffix="meminfo", delete=False)
        f.write(f"MemTotal: 32000000 kB\nMemAvailable: {available_kb} kB\n")
        f.close()
        self.addCleanup(os.unlink, f.name)
        return mock.patch.object(confirm, "MEMINFO", Path(f.name))

    def test_a_start_that_does_not_fit_says_so_in_one_line_and_starts(self):
        box = Sandbox(self)
        box.copy(1)
        with self.meminfo(3 * 1024 * 1024):
            status, out, err = box.run(fresh_runner(), "ws", "start", "--ws", "1", "--profile", "full")
        self.assertEqual(status, 0, err)
        self.assertIn("[ws1] note: this start needs about 10.7 GiB and 3.0 GiB is available; "
                      "the backend profile needs about 3.9 GiB.", out)

    def test_a_start_that_fits_says_nothing(self):
        with self.meminfo(30 * 1024 * 1024):
            self.assertIsNone(confirm.memory_note("ws1", 11_000))

    def test_a_list_is_estimated_by_the_shipped_profile_it_is(self):
        self.assertEqual(confirm.estimate_mb(["frontend", "backend", "mcp", "serena"], None), 6_500)
        self.assertEqual(confirm.estimate_mb(["frontend:static", "backend"], None), 4_000)
        self.assertEqual(confirm.estimate_mb(None, None), 11_000)
        self.assertIsNone(confirm.estimate_mb(["exporter"], None))


if __name__ == "__main__":
    unittest.main()
