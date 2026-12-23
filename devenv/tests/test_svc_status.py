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

PANE_OK = (
    "[:main] Build completed. (1 files, 0 warnings, 0.1s)\n"
    "[:worker] Build completed. (1 files, 0 warnings, 0.1s)\n"
)


def runner(state="running", windows="0\tfrontend watch\t1\n1\tbackend\t1\n",
           pane_dead="0\n", busy=True, readyz=True, shadow=True, capture=PANE_OK):
    r = FakeRunner().on(STATE, Result(0, f"{state}\n") if state else Result(1))
    if windows is None:
        r.on(HAS, returncode=1)
    else:
        r.on(HAS, returncode=0).on(LIST, stdout=windows)
        r.on(PANES_DEAD, stdout=pane_dead)
        r.on(PANES_PID, stdout="4242\n")
        r.on(BUSY, Result(0) if busy else Result(1))
        r.on(READYZ, Result(0) if readyz else Result(1))
        r.on(SHADOW, Result(0) if shadow else Result(1))
        r.on(CAPTURE, Result(0, capture))
    return r


class SvcStatusTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def test_lists_running_and_stopped(self):
        status, out, err = self.box.run(runner(), "svc", "status", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertIn("[ws1]", out)
        self.assertRegex(out, r"frontend\s+ready\s+frontend watch")
        self.assertRegex(out, r"backend\s+ready\s+backend")
        self.assertRegex(out, r"storybook\s+stopped")
        self.assertRegex(out, r"exporter\s+stopped")

    def test_frontend_starting_before_compiles(self):
        status, out, err = self.box.run(runner(capture="booting…\n"), "svc", "status", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertRegex(out, r"frontend\s+starting\s+frontend watch")

    def test_frontend_build_failed(self):
        capture = (
            "[:main] Build completed. (1 files, 0 warnings, 0.1s)\n"
            "[:worker] Build completed. (1 files, 0 warnings, 0.1s)\n"
            "[:main] Build failure:\n"
            "app/main/ui/x.cljs:1 Unable to resolve symbol\n"
        )
        status, out, err = self.box.run(runner(capture=capture), "svc", "status", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertRegex(out, r"frontend\s+ready")
        self.assertIn("build failed", out)
        self.assertIn("Unable to resolve symbol", out)

    def test_backend_starting_when_readyz_fails(self):
        status, out, err = self.box.run(runner(readyz=False), "svc", "status", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertRegex(out, r"backend\s+starting\s+backend")

    def test_backend_failed_when_pane_dead(self):
        status, out, err = self.box.run(runner(pane_dead="1\n", readyz=False),
                                        "svc", "status", "--ws", "1")
        self.assertEqual(status, 1, err)
        self.assertRegex(out, r"backend\s+failed\s+backend")

    def test_idle_shell_after_ctrl_c_is_failed(self):
        status, out, err = self.box.run(runner(busy=False, readyz=False), "svc", "status", "--ws", "1")
        self.assertEqual(status, 1, err)
        self.assertRegex(out, r"backend\s+failed")
        self.assertRegex(out, r"frontend\s+failed")

    def test_json(self):
        status, out, err = self.box.run(runner(), "svc", "status", "--ws", "1", "--json")
        self.assertEqual(status, 0, err)
        rows = json.loads(out)
        by_name = {r["name"]: r for r in rows}
        self.assertEqual(by_name["frontend"]["state"], "ready")
        self.assertEqual(by_name["frontend"]["window"], "frontend watch")
        self.assertEqual(by_name["frontend"]["build"], {"status": "ok"})
        self.assertEqual(by_name["backend"]["state"], "ready")
        self.assertEqual(by_name["storybook"]["state"], "stopped")
        self.assertNotIn("window", by_name["storybook"])

    def test_exporter_window_reports_two_panes(self):
        windows = "0\texporter\t2\n"
        status, out, err = self.box.run(runner(windows=windows), "svc", "status", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertRegex(out, r"exporter\s+ready\s+exporter \(2 panes\)")

    def test_exporter_failed_when_either_pane_idle(self):
        windows = "0\texporter\t2\n"
        status, out, err = self.box.run(
            runner(windows=windows, busy=False), "svc", "status", "--ws", "1")
        self.assertEqual(status, 1, err)
        self.assertRegex(out, r"exporter\s+failed\s+exporter \(2 panes\)")

    def test_no_container(self):
        status, _, err = self.box.run(runner(state=None), "svc", "status", "--ws", "1")
        self.assertEqual(status, 1)
        self.assertIn("not running", err)

    def test_stopped_container(self):
        status, _, err = self.box.run(runner(state="exited"), "svc", "status", "--ws", "1")
        self.assertEqual(status, 1)
        self.assertIn("exited", err)

    def test_no_tmux_session(self):
        status, _, err = self.box.run(runner(windows=None), "svc", "status", "--ws", "1")
        self.assertEqual(status, 1)
        self.assertIn("no tmux session", err)

    def test_list_windows_uses_tabs(self):
        r = runner(windows="0\tfrontend storybook\t1\n")
        status, out, err = self.box.run(r, "svc", "status", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertRegex(out, r"storybook\s+ready\s+frontend storybook")
        fmt = [a for a in r.argvs() if "list-windows" in a][0]
        self.assertIn("#{window_index}\t#{window_name}\t#{window_panes}", fmt)

    def test_extra_services_listed_stopped(self):
        status, out, err = self.box.run(runner(), "svc", "status", "--ws", "1")
        self.assertEqual(status, 0, err)
        for name in ("media-processor", "wasm", "plugins", "frontend-tests"):
            self.assertRegex(out, rf"{name}\s+stopped")

    def test_media_processor_ready_on_port(self):
        windows = "0\tmedia-processor\t1\n"
        r = runner(windows=windows)
        # Default runner answers any curl with Result(0) via SHADOW/READYZ patterns;
        # 6065 is matched by neither — FakeRunner defaults to Result(0).
        status, out, err = self.box.run(r, "svc", "status", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertRegex(out, r"media-processor\s+ready\s+media-processor")

    def test_wasm_ready_when_log_shows_cargo_watch(self):
        windows = "0\twasm\t1\n"
        r = runner(windows=windows, capture="+ cargo watch --why --postpone\n")
        status, out, err = self.box.run(r, "svc", "status", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertRegex(out, r"wasm\s+ready\s+wasm")

    def test_wasm_starting_before_watcher(self):
        windows = "0\twasm\t1\n"
        r = runner(windows=windows, capture="compiling render_wasm…\n")
        status, out, err = self.box.run(r, "svc", "status", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertRegex(out, r"wasm\s+starting\s+wasm")

    def test_plugins_ready_on_vite_build_line(self):
        windows = "0\tplugins\t1\n"
        r = runner(windows=windows, capture="built in 42ms.\nwatching for file changes...\n")
        status, out, err = self.box.run(r, "svc", "status", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertRegex(out, r"plugins\s+ready\s+plugins")

    def test_plugins_starting_before_first_build(self):
        windows = "0\tplugins\t1\n"
        r = runner(windows=windows, capture="vite v5.0.0 building...\n")
        status, out, err = self.box.run(r, "svc", "status", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertRegex(out, r"plugins\s+starting\s+plugins")


if __name__ == "__main__":
    unittest.main()
