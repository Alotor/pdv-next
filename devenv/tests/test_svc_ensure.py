import json
import unittest

from pdv.runner import Result

from .fake import FakeRunner, Sandbox, starts

STATE = starts("docker", "inspect", "-f", "{{.State.Status}}")
HAS = lambda a: a[:2] == ["docker", "exec"] and "has-session" in a  # noqa: E731
LIST = lambda a: a[:2] == ["docker", "exec"] and "list-windows" in a  # noqa: E731
PANES_DEAD = lambda a: (a[:2] == ["docker", "exec"] and "list-panes" in a
                        and "#{pane_dead}" in a)  # noqa: E731
PANES_PID = lambda a: (a[:2] == ["docker", "exec"] and "list-panes" in a
                       and "#{pane_pid}" in a)  # noqa: E731
BUSY = lambda a: a[:2] == ["docker", "exec"] and "pane-busy" in a  # noqa: E731
READYZ = lambda a: a[:2] == ["docker", "exec"] and "readyz" in " ".join(a)  # noqa: E731
SHADOW = lambda a: (a[:2] == ["docker", "exec"] and "3448" in " ".join(a)
                    and "readyz" not in " ".join(a))  # noqa: E731
CAPTURE = lambda a: a[:2] == ["docker", "exec"] and "capture-pane" in a  # noqa: E731
NEW = lambda a: a[:2] == ["docker", "exec"] and "new-window" in a  # noqa: E731
SEND = lambda a: a[:2] == ["docker", "exec"] and "send-keys" in a  # noqa: E731
KILL = lambda a: a[:2] == ["docker", "exec"] and "kill-window" in a  # noqa: E731
PIPE = lambda a: a[:2] == ["docker", "exec"] and "pipe-pane" in a  # noqa: E731
LOG_PREP = lambda a: (a[:2] == ["docker", "exec"] and "bash" in a
                      and ".devenv/logs" in " ".join(a))  # noqa: E731

PANE_OK = (
    "[:main] Build completed. (1 files, 0 warnings, 0.1s)\n"
    "[:worker] Build completed. (1 files, 0 warnings, 0.1s)\n"
)


def windows_text(*pairs):
    return "".join(f"{i}\t{name}\t{panes}\n" for i, name, panes in pairs)


def with_panes(r, *, busy=True):
    return (r.on(PANES_DEAD, stdout="0\n")
             .on(PANES_PID, stdout="4242\n")
             .on(BUSY, Result(0) if busy else Result(1))
             .on(LOG_PREP, Result(0))
             .on(PIPE, Result(0)))


class SvcEnsureTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def test_already_ready(self):
        wins = windows_text((0, "backend", 1))
        r = with_panes(FakeRunner()
                       .on(STATE, Result(0, "running\n"))
                       .on(HAS, returncode=0)
                       .on(LIST, stdout=wins)
                       .on(READYZ, Result(0)))
        status, out, err = self.box.run(r, "svc", "ensure", "--ws", "1", "backend")
        self.assertEqual(status, 0, err)
        self.assertIn("backend ready", out)
        self.assertIn("http://127.0.0.1:6060", out)
        self.assertFalse([a for a in r.argvs() if NEW(a)])

    def test_json_ready(self):
        wins = windows_text((0, "backend", 1))
        r = with_panes(FakeRunner()
                       .on(STATE, Result(0, "running\n"))
                       .on(HAS, returncode=0)
                       .on(LIST, stdout=wins)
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

        r = with_panes(FakeRunner()
                       .on(STATE, Result(0, "running\n"))
                       .on(HAS, returncode=0)
                       .on(LIST, on_list)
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
        r = with_panes(FakeRunner()
                       .on(STATE, Result(0, "running\n"))
                       .on(HAS, returncode=0)
                       .on(LIST, stdout=wins)
                       .on(READYZ, Result(1)))
        status, out, err = self.box.run(
            r, "svc", "ensure", "--ws", "1", "--timeout", "0.01", "backend")
        self.assertEqual(status, 5, err)
        self.assertIn("starting", out)
        self.assertIn("readyz", out)

    def test_idle_shell_restarts_then_ready(self):
        """Ctrl-C in tmux leaves an idle shell; ensure must restart, not wait forever."""
        wins_alive = windows_text((0, "shell", 1), (1, "backend", 1))
        wins_shell = windows_text((0, "shell", 1))
        state = {"phase": "idle"}  # idle → stopped after kill → busy+ready after new

        def on_list(argv):
            if state["phase"] == "idle":
                return Result(0, wins_alive)
            if state["phase"] == "stopped":
                return Result(0, wins_shell)
            return Result(0, wins_alive)

        def on_busy(argv):
            return Result(1 if state["phase"] == "idle" else 0)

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
             .on(PANES_DEAD, stdout="0\n")
             .on(PANES_PID, stdout="4242\n")
             .on(BUSY, on_busy)
             .on(LOG_PREP, Result(0))
             .on(PIPE, Result(0))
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

    def test_failed_pane_restarts_then_ready(self):
        wins_alive = windows_text((0, "shell", 1), (1, "backend", 1))
        wins_shell = windows_text((0, "shell", 1))
        state = {"phase": "dead"}

        def on_list(argv):
            if state["phase"] == "dead":
                return Result(0, wins_alive)
            if state["phase"] == "stopped":
                return Result(0, wins_shell)
            return Result(0, wins_alive)

        def on_panes_dead(argv):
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
             .on(PANES_DEAD, on_panes_dead)
             .on(PANES_PID, stdout="4242\n")
             .on(BUSY, Result(0))
             .on(LOG_PREP, Result(0))
             .on(PIPE, Result(0))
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

        def on_busy(argv):
            probes["n"] += 1
            # First classify: busy+not ready → starting; then idle → failed.
            return Result(0 if probes["n"] <= 1 else 1)

        r = with_panes(FakeRunner()
                       .on(STATE, Result(0, "running\n"))
                       .on(HAS, returncode=0)
                       .on(LIST, stdout=wins)
                       .on(READYZ, Result(1)), busy=True)
        # Override BUSY with the dynamic handler (last matching rule wins — FakeRunner
        # uses first match, so rebuild without the static BUSY).
        r = (FakeRunner()
             .on(STATE, Result(0, "running\n"))
             .on(HAS, returncode=0)
             .on(LIST, stdout=wins)
             .on(PANES_DEAD, stdout="0\n")
             .on(PANES_PID, stdout="4242\n")
             .on(BUSY, on_busy)
             .on(LOG_PREP, Result(0))
             .on(PIPE, Result(0))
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

    def test_exporter_already_ready(self):
        wins = windows_text((0, "exporter", 2))
        r = with_panes(FakeRunner()
                       .on(STATE, Result(0, "running\n"))
                       .on(HAS, returncode=0)
                       .on(LIST, stdout=wins)
                       .on(lambda a: a[:2] == ["docker", "exec"] and "6061" in " ".join(a),
                           Result(0)))
        status, out, err = self.box.run(r, "svc", "ensure", "--ws", "1", "exporter")
        self.assertEqual(status, 0, err)
        self.assertIn("exporter ready", out)

    def test_failed_includes_log_tail(self):
        wins = windows_text((0, "backend", 1))
        from pdv import devenv_dir
        log = devenv_dir.log_file(self.box.workspaces / "ws1", "backend")
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("boom line one\nboom line two\n")
        probes = {"n": 0}

        def on_busy(argv):
            probes["n"] += 1
            return Result(0 if probes["n"] <= 1 else 1)

        r = (FakeRunner()
             .on(STATE, Result(0, "running\n"))
             .on(HAS, returncode=0)
             .on(LIST, stdout=wins)
             .on(PANES_DEAD, stdout="0\n")
             .on(PANES_PID, stdout="4242\n")
             .on(BUSY, on_busy)
             .on(LOG_PREP, Result(0))
             .on(PIPE, Result(0))
             .on(READYZ, Result(1)))
        status, out, err = self.box.run(
            r, "svc", "ensure", "--ws", "1", "--timeout", "5", "--json", "backend")
        self.assertEqual(status, 4, err)
        payload = json.loads(out)
        self.assertEqual(payload["state"], "failed")
        self.assertIn("boom line one", payload.get("log_tail", ""))

    def test_frontend_already_ready(self):
        wins = windows_text((0, "frontend watch", 1))
        r = with_panes(FakeRunner()
                       .on(STATE, Result(0, "running\n"))
                       .on(HAS, returncode=0)
                       .on(LIST, stdout=wins)
                       .on(SHADOW, Result(0))
                       .on(CAPTURE, Result(0, PANE_OK)))
        status, out, err = self.box.run(r, "svc", "ensure", "--ws", "1", "frontend")
        self.assertEqual(status, 0, err)
        self.assertIn("frontend ready", out)
        self.assertIn("https://localhost:", out)

    def test_frontend_build_failed_exit_3(self):
        capture = (
            "[:main] Build completed. (1 files, 0 warnings, 0.1s)\n"
            "[:worker] Build completed. (1 files, 0 warnings, 0.1s)\n"
            "[:main] Build failure:\n"
            "app/main/ui/x.cljs:1 Unable to resolve symbol\n"
        )
        wins = windows_text((0, "frontend watch", 1))
        r = with_panes(FakeRunner()
                       .on(STATE, Result(0, "running\n"))
                       .on(HAS, returncode=0)
                       .on(LIST, stdout=wins)
                       .on(SHADOW, Result(0))
                       .on(CAPTURE, Result(0, capture)))
        status, out, err = self.box.run(r, "svc", "ensure", "--ws", "1", "--json", "frontend")
        self.assertEqual(status, 3, err)
        payload = json.loads(out)
        self.assertEqual(payload["state"], "ready")
        self.assertEqual(payload["build"]["status"], "failed")
        self.assertIn("Unable to resolve symbol", payload["build"]["error"])

    def test_frontend_timeout_waiting_for_builds(self):
        wins = windows_text((0, "frontend watch", 1))
        r = with_panes(FakeRunner()
                       .on(STATE, Result(0, "running\n"))
                       .on(HAS, returncode=0)
                       .on(LIST, stdout=wins)
                       .on(SHADOW, Result(0))
                       .on(CAPTURE, Result(0, "booting\n")))
        status, out, err = self.box.run(
            r, "svc", "ensure", "--ws", "1", "--timeout", "0.01", "frontend")
        self.assertEqual(status, 5, err)
        self.assertIn("starting", out)
        self.assertIn("shadow builds", out)

    def test_ctrl_c_stops_the_window(self):
        wins = windows_text((0, "shell", 1), (1, "backend", 1))
        polls = {"n": 0}

        def on_readyz(argv):
            polls["n"] += 1
            if polls["n"] >= 2:
                raise KeyboardInterrupt
            return Result(1)

        r = with_panes(FakeRunner()
                       .on(STATE, Result(0, "running\n"))
                       .on(HAS, returncode=0)
                       .on(LIST, stdout=wins)
                       .on(READYZ, on_readyz)
                       .on(KILL, Result(0))
                       .on(NEW, Result(0))
                       .on(LOG_PREP, Result(0))
                       .on(PIPE, Result(0)))
        status, out, err = self.box.run(
            r, "svc", "ensure", "--ws", "1", "--timeout", "5", "backend")
        self.assertEqual(status, 130, err)
        self.assertIn("interrupted", out)
        self.assertIn("stopped backend", out)
        self.assertTrue([a for a in r.argvs() if KILL(a) and "backend" in " ".join(a)])

    def test_container_down(self):
        status, _, err = self.box.run(
            FakeRunner().on(STATE, Result(1)),
            "svc", "ensure", "--ws", "1", "backend")
        self.assertEqual(status, 1)
        self.assertIn("not running", err)

    def test_ensure_storybook_ensures_frontend_first(self):
        wins = windows_text((0, "frontend watch", 1))
        have_story = {"yes": False}

        def on_list(argv):
            if have_story["yes"]:
                return Result(0, windows_text((0, "frontend watch", 1),
                                             (1, "frontend storybook", 1)))
            return Result(0, wins)

        def on_new(argv):
            if any("storybook" in part for part in argv):
                have_story["yes"] = True
            return Result(0)

        r = with_panes(FakeRunner()
                       .on(STATE, Result(0, "running\n"))
                       .on(HAS, returncode=0)
                       .on(LIST, on_list)
                       .on(NEW, on_new)
                       .on(SEND, Result(0))
                       .on(SHADOW, Result(0))
                       .on(CAPTURE, Result(0, PANE_OK))
                       .on(lambda a: a[:2] == ["docker", "exec"] and "13451" in " ".join(a),
                           Result(0)))
        status, out, err = self.box.run(
            r, "svc", "ensure", "--ws", "1", "--json", "storybook")
        self.assertEqual(status, 0, err)
        payload = json.loads(out)
        self.assertIsInstance(payload, list)
        self.assertEqual([row["name"] for row in payload], ["frontend", "storybook"])
        self.assertTrue(all(row["state"] == "ready" for row in payload))
        self.assertTrue([a for a in r.argvs() if NEW(a) and any("storybook" in p for p in a)])
        self.assertFalse([a for a in r.argvs() if NEW(a) and "frontend watch" in a])


if __name__ == "__main__":
    unittest.main()
