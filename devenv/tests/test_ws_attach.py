import unittest
from unittest import mock

from pdv.runner import Result

from .fake import FakeRunner, Sandbox, has, starts

STATE = starts("docker", "inspect", "-f", "{{.State.Status}}")
HAS_SESSION = has("tmux", "has-session")


def attaches(r):
    return [c.argv for c in r.calls if has("tmux", "attach")(c.argv)]


class WsAttachTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)

    def test_attaches_with_a_terminal_as_penpot(self):
        r = FakeRunner().on(STATE, stdout="running\n")
        status, _, _ = self.box.run(r, "ws", "attach", "--ws", "1")
        self.assertEqual(status, 0)
        self.assertEqual(attaches(r), [[
            "docker", "exec", "-ti", "penpot-devenv-ws1-main",
            "sudo", "-EH", "-u", "penpot", "tmux", "attach", "-t", "penpot"]])

    def test_returns_the_status_of_the_session(self):
        r = FakeRunner().on(STATE, stdout="running\n").on(has("tmux", "attach"), returncode=130)
        status, _, _ = self.box.run(r, "ws", "attach")
        self.assertEqual(status, 130)

    def test_a_stopped_workspace_names_the_start_command(self):
        r = FakeRunner().on(STATE, stdout="exited\n")
        status, _, err = self.box.run(r, "ws", "attach", "--ws", "2")
        self.assertEqual(status, 1)
        self.assertIn("pdv ws start --ws 2", err)
        self.assertEqual(attaches(r), [])

    def test_waits_for_a_session_that_is_starting(self):
        answers = iter([Result(1), Result(1), Result(0)])
        r = FakeRunner().on(STATE, stdout="running\n").on(HAS_SESSION, lambda argv: next(answers))
        with mock.patch("pdv.tmux.time.sleep"):
            status, out, _ = self.box.run(r, "ws", "attach")
        self.assertEqual(status, 0)
        self.assertIn("waiting for the tmux session", out)
        self.assertEqual(len(attaches(r)), 1)

    def test_gives_up_on_a_closed_session(self):
        r = FakeRunner().on(STATE, stdout="running\n").on(HAS_SESSION, returncode=1)
        with mock.patch("pdv.tmux.time.sleep"), mock.patch("pdv.tmux.time.monotonic", side_effect=[0, 0, 31]):
            status, _, err = self.box.run(r, "ws", "attach")
        self.assertEqual(status, 1)
        self.assertIn("no tmux session", err)
        self.assertEqual(attaches(r), [])

    def test_from_a_copy_attaches_to_that_copy(self):
        copy = self.box.copy(2)
        r = FakeRunner().on(STATE, stdout="running\n")
        self.box.run(r, "ws", "attach", env={"PDV_CHECKOUT": str(copy)})
        self.assertIn("penpot-devenv-ws2-main", attaches(r)[0])


if __name__ == "__main__":
    unittest.main()
