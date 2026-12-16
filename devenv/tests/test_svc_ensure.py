import json
import unittest

from pdv.runner import Result

from .fake import FakeRunner, Sandbox, starts

STATE = starts("docker", "inspect", "-f", "{{.State.Status}}")
HAS = lambda a: a[:2] == ["docker", "exec"] and "has-session" in a  # noqa: E731
LIST = lambda a: a[:2] == ["docker", "exec"] and "list-windows" in a  # noqa: E731
PANES = lambda a: a[:2] == ["docker", "exec"] and "list-panes" in a  # noqa: E731
READYZ = lambda a: a[:2] == ["docker", "exec"] and "readyz" in " ".join(a)  # noqa: E731
NEW = lambda a: a[:2] == ["docker", "exec"] and "new-window" in a  # noqa: E731
SEND = lambda a: a[:2] == ["docker", "exec"] and "send-keys" in a  # noqa: E731
KILL = lambda a: a[:2] == ["docker", "exec"] and "kill-window" in a  # noqa: E731


def windows_text(*pairs):
    return "".join(f"{i}\t{name}\t{panes}\n" for i, name, panes in pairs)


class SvcEnsureTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
        self.box.copy(1)

    def test_already_ready(self):
        wins = windows_text((0, "backend", 1))
        r = (FakeRunner()
             .on(STATE, Result(0, "running\n"))
             .on(HAS, returncode=0)
             .on(LIST, stdout=wins)
             .on(PANES, stdout="0\n")
             .on(READYZ, Result(0)))
        status, out, err = self.box.run(r, "svc", "ensure", "--ws", "1", "backend")
        self.assertEqual(status, 0, err)
        self.assertIn("backend ready", out)
        self.assertIn("http://127.0.0.1:6060", out)
        self.assertFalse([a for a in r.argvs() if NEW(a)])

    def test_json_ready(self):
        wins = windows_text((0, "backend", 1))
        r = (FakeRunner()
             .on(STATE, Result(0, "running\n"))
             .on(HAS, returncode=0)
             .on(LIST, stdout=wins)
             .on(PANES, stdout="0\n")
             .on(READYZ, Result(0)))
        status, out, err = self.box.run(r, "svc", "ensure", "--ws", "1", "--json", "backend")
        self.assertEqual(status, 0, err)
        payload = json.loads(out)
        self.assertEqual(payload["name"], "backend")
        self.assertEqual(payload["state"], "ready")
        self.assertEqual(payload["url"], "http://127.0.0.1:6060")
        self.assertEqual(payload["build"], {"status": "ok"})

    def test_starts_and_waits_until_ready(self):
        wins_before = windows_text((0, "shell", 1))
        wins_after = windows_text((0, "shell", 1), (1, "backend", 1))
        state = {"started": False}
        probes = {"n": 0}

        def on_list(argv):
            return Result(0, wins_after if state["started"] else wins_before)

        def on_new(argv):
            state["started"] = True
            return Result(0)

        def on_readyz(argv):
            probes["n"] += 1
            return Result(0 if probes["n"] >= 2 else 1)

        r = (FakeRunner()
             .on(STATE, Result(0, "running\n"))
             .on(HAS, returncode=0)
             .on(LIST, on_list)
             .on(PANES, stdout="0\n")
             .on(NEW, on_new)
             .on(SEND, Result(0))
             .on(READYZ, on_readyz))
        status, out, err = self.box.run(
            r, "svc", "ensure", "--ws", "1", "--timeout", "5", "backend")
        self.assertEqual(status, 0, err)
        self.assertIn("backend ready", out)
        self.assertTrue([a for a in r.argvs() if NEW(a) and "backend" in a])
        self.assertGreaterEqual(probes["n"], 2)

    def test_timeout_still_starting(self):
        wins = windows_text((0, "backend", 1))
        r = (FakeRunner()
             .on(STATE, Result(0, "running\n"))
             .on(HAS, returncode=0)
             .on(LIST, stdout=wins)
             .on(PANES, stdout="0\n")
             .on(READYZ, Result(1)))
        status, out, err = self.box.run(
            r, "svc", "ensure", "--ws", "1", "--timeout", "0.01", "backend")
        self.assertEqual(status, 5, err)
        self.assertIn("starting", out)
        self.assertIn("readyz", out)

    def test_failed_pane_restarts_then_ready(self):
        wins_alive = windows_text((0, "shell", 1), (1, "backend", 1))
        wins_shell = windows_text((0, "shell", 1))
        state = {"phase": "dead"}  # dead → stopped after kill → starting after new → ready

        def on_list(argv):
            if state["phase"] == "dead":
                return Result(0, wins_alive)
            if state["phase"] == "stopped":
                return Result(0, wins_shell)
            return Result(0, wins_alive)

        def on_panes(argv):
            return Result(0, "1\n" if state["phase"] == "dead" else "0\n")

        def on_kill(argv):
            state["phase"] = "stopped"
            return Result(0)

        def on_new(argv):
            state["phase"] = "started"
            return Result(0)

        def on_readyz(argv):
            return Result(0 if state["phase"] == "started" else 1)

        r = (FakeRunner()
             .on(STATE, Result(0, "running\n"))
             .on(HAS, returncode=0)
             .on(LIST, on_list)
             .on(PANES, on_panes)
             .on(KILL, on_kill)
             .on(NEW, on_new)
             .on(SEND, Result(0))
             .on(READYZ, on_readyz))
        status, out, err = self.box.run(
            r, "svc", "ensure", "--ws", "1", "--timeout", "5", "backend")
        self.assertEqual(status, 0, err)
        self.assertIn("backend ready", out)
        self.assertTrue([a for a in r.argvs() if KILL(a)])
        self.assertTrue([a for a in r.argvs() if NEW(a)])

    def test_dies_while_starting(self):
        wins = windows_text((0, "backend", 1))
        probes = {"n": 0}

        def on_panes(argv):
            probes["n"] += 1
            return Result(0, "1\n" if probes["n"] > 1 else "0\n")

        r = (FakeRunner()
             .on(STATE, Result(0, "running\n"))
             .on(HAS, returncode=0)
             .on(LIST, stdout=wins)
             .on(PANES, on_panes)
             .on(READYZ, Result(1)))
        status, out, err = self.box.run(
            r, "svc", "ensure", "--ws", "1", "--timeout", "5", "backend")
        self.assertEqual(status, 4, err)
        self.assertIn("failed", out)

    def test_unknown_service(self):
        status, _, err = self.box.run(
            FakeRunner().on(STATE, Result(0, "running\n")),
            "svc", "ensure", "--ws", "1", "nope")
        self.assertEqual(status, 2)
        self.assertIn("nope", err)

    def test_frontend_not_yet(self):
        status, _, err = self.box.run(
            FakeRunner().on(STATE, Result(0, "running\n")),
            "svc", "ensure", "--ws", "1", "frontend")
        self.assertEqual(status, 2)
        self.assertIn("backend", err)
        self.assertIn("frontend", err)

    def test_container_down(self):
        status, _, err = self.box.run(
            FakeRunner().on(STATE, Result(1)),
            "svc", "ensure", "--ws", "1", "backend")
        self.assertEqual(status, 1)
        self.assertIn("not running", err)


if __name__ == "__main__":
    unittest.main()
