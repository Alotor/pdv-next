import unittest

from pdv.runner import Result
from pdv import services

from .fake import FakeRunner, Sandbox, starts

STATE = starts("docker", "inspect", "-f", "{{.State.Status}}")
HAS = lambda a: a[:2] == ["docker", "exec"] and "has-session" in a  # noqa: E731
LIST = lambda a: a[:2] == ["docker", "exec"] and "list-windows" in a  # noqa: E731
KILL = lambda a: a[:2] == ["docker", "exec"] and "kill-window" in a  # noqa: E731
NEW = lambda a: a[:2] == ["docker", "exec"] and "new-window" in a  # noqa: E731
SEND = lambda a: a[:2] == ["docker", "exec"] and "send-keys" in a  # noqa: E731
SPLIT = lambda a: a[:2] == ["docker", "exec"] and "split-window" in a  # noqa: E731
PANES_DEAD = lambda a: (a[:2] == ["docker", "exec"] and "list-panes" in a
                        and "#{pane_dead}" in a)  # noqa: E731
PANES_PID = lambda a: (a[:2] == ["docker", "exec"] and "list-panes" in a
                       and "#{pane_pid}" in a)  # noqa: E731
BUSY = lambda a: a[:2] == ["docker", "exec"] and "pane-busy" in a  # noqa: E731
PIPE = lambda a: a[:2] == ["docker", "exec"] and "pipe-pane" in a  # noqa: E731
LOG_PREP = lambda a: (a[:2] == ["docker", "exec"] and "bash" in a
                      and ".devenv/logs" in " ".join(a))  # noqa: E731


def windows_text(*pairs):
    """pairs of (index, name, panes)."""
    return "".join(f"{i}\t{name}\t{panes}\n" for i, name, panes in pairs)


def base_runner(state="running", windows=None):
    r = FakeRunner().on(STATE, Result(0, f"{state}\n") if state else Result(1))
    if windows is None:
        r.on(HAS, returncode=1)
    else:
        r.on(HAS, returncode=0).on(LIST, stdout=windows)
    # start() prepares the log, pipes the pane, then waits until busy.
    r.on(LOG_PREP, Result(0)).on(PIPE, Result(0))
    r.on(PANES_DEAD, stdout="0\n").on(PANES_PID, stdout="4242\n").on(BUSY, Result(0))
    return r


class SvcStopTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def test_stops_window(self):
        wins = windows_text((0, "frontend watch", 1), (1, "backend", 1))
        r = base_runner(windows=wins)
        status, out, err = self.box.run(r, "svc", "stop", "--ws", "1", "backend")
        self.assertEqual(status, 0, err)
        self.assertIn("stopped backend", out)
        kills = [a for a in r.argvs() if KILL(a)]
        self.assertEqual(len(kills), 1)
        self.assertIn("penpot:backend", kills[0])

    def test_stopping_frontend_also_stops_storybook(self):
        wins = windows_text((0, "frontend watch", 1), (1, "frontend storybook", 1))
        r = base_runner(windows=wins)
        status, out, err = self.box.run(r, "svc", "stop", "--ws", "1", "frontend")
        self.assertEqual(status, 0, err)
        self.assertIn("storybook", out)
        kills = [a for a in r.argvs() if KILL(a)]
        self.assertEqual(len(kills), 2)

    def test_stopping_frontend_also_stops_frontend_tests(self):
        wins = windows_text((0, "frontend watch", 1), (1, "frontend-tests", 1))
        r = base_runner(windows=wins)
        status, out, err = self.box.run(r, "svc", "stop", "--ws", "1", "frontend")
        self.assertEqual(status, 0, err)
        self.assertIn("frontend-tests", out)
        kills = [a for a in r.argvs() if KILL(a)]
        self.assertEqual(len(kills), 2)

    def test_already_stopped(self):
        wins = windows_text((0, "backend", 1))
        r = base_runner(windows=wins)
        status, out, err = self.box.run(r, "svc", "stop", "--ws", "1", "frontend")
        self.assertEqual(status, 0, err)
        self.assertIn("already stopped", out)
        self.assertFalse([a for a in r.argvs() if KILL(a)])

    def test_keeps_a_shell_when_stopping_the_last_window(self):
        wins = windows_text((0, "backend", 1))
        r = base_runner(windows=wins)
        status, _, err = self.box.run(r, "svc", "stop", "--ws", "1", "backend")
        self.assertEqual(status, 0, err)
        self.assertTrue([a for a in r.argvs() if NEW(a) and "shell" in a])

    def test_unknown_service(self):
        status, _, err = self.box.run(base_runner(windows=windows_text((0, "backend", 1))),
                                      "svc", "stop", "--ws", "1", "nope")
        self.assertEqual(status, 2)
        self.assertIn("nope", err)


class SvcStartTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def test_starts_missing_service(self):
        wins = windows_text((0, "backend", 1))
        r = base_runner(windows=wins)
        status, out, err = self.box.run(r, "svc", "start", "--ws", "1", "frontend")
        self.assertEqual(status, 0, err)
        self.assertIn("started frontend", out)
        self.assertTrue([a for a in r.argvs() if NEW(a) and "frontend watch" in a])
        sends = [a for a in r.argvs() if SEND(a)]
        self.assertTrue(any("~/penpot/frontend" in part for a in sends for part in a))
        self.assertTrue(any("./scripts/watch app" in part for a in sends for part in a))
        prep = [a for a in r.argvs() if LOG_PREP(a)][0]
        self.assertIn("penpot", prep)
        pipe = [a for a in r.argvs() if PIPE(a)][0]
        self.assertTrue(any("stdbuf" in part for part in pipe))
        self.assertTrue(any("date +" in part or "%Y-%m-%dT" in part for part in pipe),
                        pipe)

    def test_skips_already_running(self):
        wins = windows_text((0, "frontend watch", 1))
        r = base_runner(windows=wins)
        status, out, err = self.box.run(r, "svc", "start", "--ws", "1", "frontend")
        self.assertEqual(status, 0, err)
        self.assertIn("already running", out)
        self.assertFalse([a for a in r.argvs() if NEW(a)])

    def test_the_browser_runs_pdvs_script_in_its_own_window(self):
        r = base_runner(windows=windows_text((0, "backend", 1)))
        status, out, err = self.box.run(r, "svc", "start", "--ws", "1", "browser")
        self.assertEqual(status, 0, err)
        self.assertIn("started browser", out)
        self.assertTrue([a for a in r.argvs() if NEW(a) and "browser" in a])
        sends = " ".join(part for a in r.argvs() if SEND(a) for part in a)
        self.assertIn("/home/penpot/penpot/.devenv/bin/browser-start", sends)

    def test_a_plain_start_leaves_the_browser_out(self):
        self.assertNotIn("browser", services.PLAIN)

    def test_exporter_gets_a_split(self):
        wins = windows_text((0, "shell", 1))
        r = base_runner(windows=wins)
        status, _, err = self.box.run(r, "svc", "start", "--ws", "1", "exporter")
        self.assertEqual(status, 0, err)
        self.assertTrue([a for a in r.argvs() if SPLIT(a)])
        self.assertTrue(any("wait-and-start.sh" in part for a in r.argvs() if SEND(a) for part in a))
        pipes = [a for a in r.argvs() if PIPE(a)]
        self.assertEqual(len(pipes), 2, "both exporter panes should be piped")
        self.assertTrue(any("exporter.1" in part for a in pipes for part in a))

    def test_start_storybook_starts_frontend_first(self):
        wins = windows_text((0, "shell", 1))
        r = base_runner(windows=wins)
        status, out, err = self.box.run(r, "svc", "start", "--ws", "1", "storybook")
        self.assertEqual(status, 0, err)
        self.assertIn("frontend", out)
        self.assertIn("storybook", out)
        self.assertIn("which the service needs", out)
        news = [a for a in r.argvs() if NEW(a)]
        self.assertTrue(any("frontend watch" in a for a in news))
        self.assertTrue(any("frontend storybook" in a for a in news))

    def test_starts_media_processor(self):
        wins = windows_text((0, "shell", 1))
        r = base_runner(windows=wins)
        status, out, err = self.box.run(r, "svc", "start", "--ws", "1", "media-processor")
        self.assertEqual(status, 0, err)
        self.assertIn("started media-processor", out)
        self.assertTrue([a for a in r.argvs() if NEW(a) and "media-processor" in a])
        self.assertTrue(any("pnpm run start:dev" in part
                            for a in r.argvs() if SEND(a) for part in a))

    def test_creates_session_when_missing(self):
        r = base_runner(windows=None)
        # After ensure_session, list_windows is called again — answer with shell once session exists.
        created = {"done": False}

        def has(a):
            return a[:2] == ["docker", "exec"] and "has-session" in a

        def list_w(a):
            return a[:2] == ["docker", "exec"] and "list-windows" in a

        def new_session(a):
            return a[:2] == ["docker", "exec"] and "new-session" in a

        r = FakeRunner().on(STATE, Result(0, "running\n"))

        def on_has(argv):
            return Result(0 if created["done"] else 1)

        def on_new_session(argv):
            created["done"] = True
            return Result(0)

        def on_list(argv):
            return Result(0, windows_text((0, "shell", 1)) if created["done"] else "")

        r.on(has, on_has).on(new_session, on_new_session).on(list_w, on_list)
        r.on(LOG_PREP, Result(0)).on(PIPE, Result(0))
        r.on(PANES_DEAD, stdout="0\n").on(PANES_PID, stdout="4242\n").on(BUSY, Result(0))
        status, out, err = self.box.run(r, "svc", "start", "--ws", "1", "backend")
        self.assertEqual(status, 0, err)
        self.assertIn("started backend", out)
        self.assertTrue([a for a in r.argvs() if new_session(a)])
        self.assertTrue([a for a in r.argvs() if PIPE(a)])


class RequireKnownTest(unittest.TestCase):
    def test_dedupes(self):
        self.assertEqual(services.require_known(["backend", "backend"]), ["backend"])


class SvcRestartTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def test_stop_then_start(self):
        have = {"backend": True}

        def on_list(argv):
            if have["backend"]:
                return Result(0, windows_text((0, "backend", 1)))
            return Result(0, windows_text((0, "shell", 1)))

        def on_kill(argv):
            have["backend"] = False
            return Result(0)

        def on_new(argv):
            have["backend"] = True
            return Result(0)

        r = (FakeRunner()
             .on(STATE, Result(0, "running\n"))
             .on(HAS, returncode=0)
             .on(LIST, on_list)
             .on(KILL, on_kill)
             .on(NEW, on_new)
             .on(SEND, Result(0))
             .on(LOG_PREP, Result(0))
             .on(PIPE, Result(0))
             .on(PANES_DEAD, stdout="0\n")
             .on(PANES_PID, stdout="4242\n")
             .on(BUSY, Result(0)))
        status, out, err = self.box.run(r, "svc", "restart", "--ws", "1", "backend")
        self.assertEqual(status, 0, err)
        self.assertIn("stopped backend", out)
        self.assertIn("started backend", out)
        self.assertTrue([a for a in r.argvs() if KILL(a)])
        self.assertTrue([a for a in r.argvs() if NEW(a)])

    def test_clean_clears_frontend_caches(self):
        have = {"frontend": True}

        def on_list(argv):
            if have["frontend"]:
                return Result(0, windows_text((0, "frontend watch", 1)))
            return Result(0, windows_text((0, "shell", 1)))

        def on_kill(argv):
            have["frontend"] = False
            return Result(0)

        def on_new(argv):
            have["frontend"] = True
            return Result(0)

        CLEAR = lambda a: (a[:2] == ["docker", "exec"] and "bash" in a
                           and (".shadow-cljs" in " ".join(a) or "./clean" in " ".join(a)))

        r = (FakeRunner()
             .on(STATE, Result(0, "running\n"))
             .on(HAS, returncode=0)
             .on(LIST, on_list)
             .on(KILL, on_kill)
             .on(NEW, on_new)
             .on(SEND, Result(0))
             .on(CLEAR, Result(0))
             .on(LOG_PREP, Result(0))
             .on(PIPE, Result(0))
             .on(PANES_DEAD, stdout="0\n")
             .on(PANES_PID, stdout="4242\n")
             .on(BUSY, Result(0)))
        status, out, err = self.box.run(
            r, "svc", "restart", "--ws", "1", "--clean", "frontend")
        self.assertEqual(status, 0, err)
        self.assertIn("cleared", out)
        self.assertIn("frontend/.shadow-cljs", out)
        clears = [a for a in r.argvs() if CLEAR(a)]
        self.assertGreaterEqual(len(clears), 2)  # shadow + wasm


class RestartDependentsTest(unittest.TestCase):
    """Windows kept in a set: what new-window opens and kill-window closes."""

    CLEAR = staticmethod(lambda a: a[:2] == ["docker", "exec"] and "bash" in a and ".shadow-cljs" in " ".join(a))

    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def runner(self, windows):
        def name_of(argv):
            return argv[argv.index("-n") + 1] if "-n" in argv else argv[argv.index("-t") + 1].split(":", 1)[-1]

        def on_list(argv):
            return Result(0, windows_text(*((i, n, 1) for i, n in enumerate(sorted(windows)))))

        def on_kill(argv):
            windows.discard(name_of(argv))
            return Result(0)

        def on_new(argv):
            windows.add(name_of(argv))
            return Result(0)

        return (FakeRunner()
                .on(STATE, Result(0, "running\n"))
                .on(HAS, returncode=0)
                .on(LIST, on_list)
                .on(KILL, on_kill)
                .on(NEW, on_new)
                .on(SEND, Result(0))
                .on(self.CLEAR, Result(0))
                .on(lambda a: a[:2] == ["docker", "exec"] and "./clean" in " ".join(a), Result(0))
                .on(LOG_PREP, Result(0))
                .on(PIPE, Result(0))
                .on(PANES_DEAD, stdout="0\n")
                .on(PANES_PID, stdout="4242\n")
                .on(BUSY, Result(0)))

    def test_a_frontend_restart_starts_storybook_again(self):
        windows = {"frontend watch", "frontend storybook", "backend"}
        status, out, err = self.box.run(self.runner(windows), "svc", "restart", "--ws", "1", "frontend")
        self.assertEqual(status, 0, err)
        self.assertIn("started frontend, storybook", out)
        self.assertEqual(windows, {"frontend watch", "frontend storybook", "backend"})

    def test_clean_storybook_keeps_the_running_frontends_cache(self):
        windows = {"frontend watch", "frontend storybook"}
        r = self.runner(windows)
        status, out, err = self.box.run(r, "svc", "restart", "--ws", "1", "--clean", "storybook")
        self.assertEqual(status, 0, err)
        self.assertFalse([a for a in r.argvs() if self.CLEAR(a)])
        self.assertIn("not frontend/.shadow-cljs", out)


if __name__ == "__main__":
    unittest.main()


class StaticFrontendTest(RestartDependentsTest):
    """frontend:static: one build in a `frontend static` window, replaced by the watch when that is asked for."""

    def sent(self, r):
        return " ".join(" ".join(a) for a in r.argvs() if SEND(a))

    def test_frontend_static_opens_the_build_window(self):
        windows = {"backend"}
        r = self.runner(windows)
        status, out, err = self.box.run(r, "svc", "start", "--ws", "1", "frontend:static")
        self.assertEqual(status, 0, err)
        self.assertEqual(windows, {"frontend static", "backend"})
        self.assertIn("frontend-build /home/penpot/penpot", self.sent(r))

    def test_a_plain_frontend_replaces_the_static_one_with_the_watch(self):
        windows = {"frontend static", "backend"}
        status, _, err = self.box.run(self.runner(windows), "svc", "start", "--ws", "1", "frontend")
        self.assertEqual(status, 0, err)
        self.assertEqual(windows, {"frontend watch", "backend"})

    def test_storybook_brings_the_watch_back(self):
        windows = {"frontend static"}
        status, _, err = self.box.run(self.runner(windows), "svc", "start", "--ws", "1", "storybook")
        self.assertEqual(status, 0, err)
        self.assertEqual(windows - {"shell"}, {"frontend watch", "frontend storybook"})

    def test_storybook_with_a_static_frontend_is_refused(self):
        windows = {"backend"}
        status, _, err = self.box.run(self.runner(windows), "svc", "start", "--ws", "1",
                                      "frontend:static", "storybook")
        self.assertEqual(status, 1)
        self.assertIn("frontend:static has none", err)
        self.assertEqual(windows, {"backend"})

    def test_a_restart_keeps_the_mode(self):
        windows = {"frontend static"}
        r = self.runner(windows)
        status, _, err = self.box.run(r, "svc", "restart", "--ws", "1", "frontend")
        self.assertEqual(status, 0, err)
        self.assertEqual(windows - {"shell"}, {"frontend static"})
        status, _, err = self.box.run(self.runner(windows), "svc", "restart", "--ws", "1", "frontend:watch")
        self.assertEqual(status, 0, err)
        self.assertEqual(windows - {"shell"}, {"frontend watch"})


class StaticStatusTest(unittest.TestCase):
    def test_a_log_that_catches_up_is_ready(self):
        from unittest import mock
        from pdv import tmux
        window = tmux.Window(0, services.STATIC_WINDOW, 1)
        texts = iter(["[frontend-build] libs\n", "[frontend-build] libs\n", "[frontend-build] built /x\n"])
        with mock.patch.object(services.readiness, "service_text", side_effect=lambda *a: next(texts)), \
                mock.patch.object(services.tmux, "pane_dead", return_value=False), \
                mock.patch.object(services.tmux, "pane_busy", return_value=False), \
                mock.patch.object(services.time, "sleep"):
            self.assertEqual(services._classify(object(), "frontend", window).state, "ready")

    def classify(self, log, busy):
        from unittest import mock
        from pdv import tmux
        window = tmux.Window(0, services.STATIC_WINDOW, 1)
        with mock.patch.object(services.readiness, "service_text", return_value=log), \
                mock.patch.object(services.tmux, "pane_dead", return_value=False), \
                mock.patch.object(services.tmux, "pane_busy", return_value=busy):
            return services._classify(object(), "frontend", window)

    def test_ready_once_built_though_the_window_is_idle(self):
        row = self.classify("[frontend-build] compile main worker\n[frontend-build] built /home/penpot/penpot\n", False)
        self.assertEqual((row.state, row.build), ("ready", {"status": "ok", "mode": "static"}))

    def test_starting_while_it_builds(self):
        self.assertEqual(self.classify("[frontend-build] assets\n", True).state, "starting")

    def test_failed_when_it_stops_unbuilt(self):
        from unittest import mock
        with mock.patch.object(services.time, "sleep"):
            row = self.classify("[frontend-build] compile main worker\nerror\n", False)
        self.assertEqual((row.state, row.build["status"]), ("failed", "failed"))
