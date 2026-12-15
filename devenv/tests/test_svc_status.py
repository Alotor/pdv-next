import json
import unittest

from pdv.runner import Result

from .fake import FakeRunner, Sandbox, starts

STATE = starts("docker", "inspect", "-f", "{{.State.Status}}")
HAS = lambda a: a[:2] == ["docker", "exec"] and "has-session" in a  # noqa: E731
LIST = lambda a: a[:2] == ["docker", "exec"] and "list-windows" in a  # noqa: E731


def runner(state="running", windows="0\tfrontend watch\t1\n1\tbackend\t1\n"):
    r = FakeRunner().on(STATE, Result(0, f"{state}\n") if state else Result(1))
    if windows is None:
        r.on(HAS, returncode=1)
    else:
        r.on(HAS, returncode=0).on(LIST, stdout=windows)
    return r


class SvcStatusTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
        self.box.copy(1)

    def test_lists_running_and_stopped(self):
        status, out, err = self.box.run(runner(), "svc", "status", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertIn("[ws1]", out)
        self.assertRegex(out, r"frontend\s+running\s+frontend watch")
        self.assertRegex(out, r"backend\s+running\s+backend")
        self.assertRegex(out, r"storybook\s+stopped")
        self.assertRegex(out, r"exporter\s+stopped")

    def test_json(self):
        status, out, err = self.box.run(runner(), "svc", "status", "--ws", "1", "--json")
        self.assertEqual(status, 0, err)
        rows = json.loads(out)
        by_name = {r["name"]: r for r in rows}
        self.assertEqual(by_name["frontend"]["state"], "running")
        self.assertEqual(by_name["frontend"]["window"], "frontend watch")
        self.assertEqual(by_name["backend"]["state"], "running")
        self.assertEqual(by_name["storybook"]["state"], "stopped")
        self.assertNotIn("window", by_name["storybook"])

    def test_exporter_window_reports_two_panes(self):
        windows = "0\texporter\t2\n"
        status, out, err = self.box.run(runner(windows=windows), "svc", "status", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertRegex(out, r"exporter\s+running\s+exporter \(2 panes\)")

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
        self.assertRegex(out, r"storybook\s+running\s+frontend storybook")
        fmt = [a for a in r.argvs() if "list-windows" in a][0]
        self.assertIn("#{window_index}\t#{window_name}\t#{window_panes}", fmt)


if __name__ == "__main__":
    unittest.main()
