import json
import unittest

from pdv.runner import Result

from .fake import FakeRunner, Sandbox, starts

PS_ALL = starts("docker", "ps", "-a")
STATE = starts("docker", "inspect", "-f", "{{.State.Status}}")
EXIT = starts("docker", "inspect", "-f", "{{.State.ExitCode}}")
LOGS = lambda a: a[:2] == ["docker", "logs"]  # noqa: E731
HAS = lambda a: a[:2] == ["docker", "exec"] and "has-session" in a  # noqa: E731
LIST = lambda a: a[:2] == ["docker", "exec"] and "list-windows" in a  # noqa: E731
PANES_DEAD = lambda a: (a[:2] == ["docker", "exec"] and "list-panes" in a
                        and "#{pane_dead}" in a)  # noqa: E731
PANES_PID = lambda a: (a[:2] == ["docker", "exec"] and "list-panes" in a
                       and "#{pane_pid}" in a)  # noqa: E731
BUSY = lambda a: a[:2] == ["docker", "exec"] and "pane-busy" in a  # noqa: E731
READYZ = lambda a: a[:2] == ["docker", "exec"] and "readyz" in " ".join(a)  # noqa: E731
MEM_CUR = lambda a: (a[:2] == ["docker", "exec"]
                     and "memory.current" in " ".join(a))  # noqa: E731
MEM_MAX = lambda a: (a[:2] == ["docker", "exec"]
                     and "memory.max" in " ".join(a))  # noqa: E731


def ps_labels(*names):
    return "".join(f"penpotdev-{n}\n" for n in names)


def with_memory(r, current=2 * 1024 * 1024 * 1024, limit="max"):
    return (r.on(MEM_CUR, Result(0, f"{current}\n"))
             .on(MEM_MAX, Result(0, f"{limit}\n")))


class WsListTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
        self.box.copy(1)

    def test_empty(self):
        r = FakeRunner().on(PS_ALL, stdout="")
        status, out, err = self.box.run(r, "ws", "list")
        self.assertEqual(status, 0, err)
        self.assertIn("no workspace containers", out)

    def test_running_and_stopped(self):
        # ws0 running with backend ready; ws1 exited 0.
        def on_state(argv):
            name = argv[-1] if argv else ""
            if "ws0" in name:
                return Result(0, "running\n")
            if "ws1" in name:
                return Result(0, "exited\n")
            return Result(1)

        def on_exit(argv):
            return Result(0, "0\n")

        r = with_memory(FakeRunner()
                        .on(PS_ALL, stdout=ps_labels("ws0", "ws1"))
                        .on(STATE, on_state)
                        .on(EXIT, on_exit)
                        .on(HAS, returncode=0)
                        .on(LIST, stdout="0\tbackend\t1\n")
                        .on(PANES_DEAD, stdout="0\n")
                        .on(PANES_PID, stdout="4242\n")
                        .on(BUSY, Result(0))
                        .on(READYZ, Result(0)))
        status, out, err = self.box.run(r, "ws", "list")
        self.assertEqual(status, 0, err)
        self.assertIn("[ws0]  running", out)
        self.assertIn("memory  2048 MiB", out)
        self.assertRegex(out, r"backend\s+ready")
        self.assertIn("[ws1]  exited (exit 0)", out)
        self.assertIn("pdv ws start --ws 1", out)

    def test_failed_exit_shows_log(self):
        r = (FakeRunner()
             .on(PS_ALL, stdout=ps_labels("ws0"))
             .on(STATE, Result(0, "exited\n"))
             .on(EXIT, Result(0, "1\n"))
             .on(LOGS, Result(0, "boom\nline2\n")))
        status, out, err = self.box.run(r, "ws", "list")
        self.assertEqual(status, 1, err)
        self.assertIn("failed", out)
        self.assertIn("boom", out)
        self.assertIn("--recreate", out)

    def test_json(self):
        r = with_memory(FakeRunner()
                        .on(PS_ALL, stdout=ps_labels("ws0"))
                        .on(STATE, Result(0, "running\n"))
                        .on(HAS, returncode=0)
                        .on(LIST, stdout="0\tbackend\t1\n")
                        .on(PANES_DEAD, stdout="0\n")
                        .on(PANES_PID, stdout="4242\n")
                        .on(BUSY, Result(0))
                        .on(READYZ, Result(0)),
                        current=512 * 1024 * 1024, limit=str(8 * 1024 * 1024 * 1024))
        status, out, err = self.box.run(r, "ws", "list", "--json")
        self.assertEqual(status, 0, err)
        rows = json.loads(out)
        self.assertEqual(rows[0]["name"], "ws0")
        self.assertEqual(rows[0]["state"], "running")
        self.assertEqual(rows[0]["memory_mb"], 512)
        self.assertEqual(rows[0]["memory_limit_mb"], 8192)
        by_svc = {s["name"]: s for s in rows[0]["services"]}
        self.assertEqual(by_svc["backend"]["state"], "ready")

    def test_failed_service_exits_1(self):
        r = with_memory(FakeRunner()
                        .on(PS_ALL, stdout=ps_labels("ws0"))
                        .on(STATE, Result(0, "running\n"))
                        .on(HAS, returncode=0)
                        .on(LIST, stdout="0\tbackend\t1\n")
                        .on(PANES_DEAD, stdout="0\n")
                        .on(PANES_PID, stdout="4242\n")
                        .on(BUSY, Result(1))  # idle shell → failed
                        .on(READYZ, Result(1)))
        status, out, err = self.box.run(r, "ws", "list")
        self.assertEqual(status, 1, err)
        self.assertRegex(out, r"backend\s+failed")


if __name__ == "__main__":
    unittest.main()
