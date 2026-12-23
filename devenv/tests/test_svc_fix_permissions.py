import unittest

from pdv.runner import Result

from .fake import FakeRunner, Sandbox, starts

STATE = starts("docker", "inspect", "-f", "{{.State.Status}}")


def is_fix(argv):
    return (argv[:2] == ["docker", "exec"]
            and "pdv-fix-permissions" in argv)


class SvcFixPermissionsTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def test_reports_summary(self):
        r = (FakeRunner()
             .on(STATE, Result(0, "running\n"))
             .on(is_fix, Result(0, "fixed 3 file(s), 1 dir(s), 0 symlink(s)\n")))
        status, out, err = self.box.run(r, "svc", "fix-permissions", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertIn("[ws1] fixed 3 file(s), 1 dir(s), 0 symlink(s)", out)
        fixes = [a for a in r.argvs() if is_fix(a)]
        self.assertEqual(len(fixes), 1)
        self.assertIn("frontend/.shadow-cljs", fixes[0])
        self.assertIn("/tmp/penpot", fixes[0])
        self.assertIn("/opt/cargo", fixes[0])
        self.assertIn("/home/penpot/penpot", fixes[0])

    def test_already_writable(self):
        r = (FakeRunner()
             .on(STATE, Result(0, "running\n"))
             .on(is_fix, Result(0, "already writable by penpot\n")))
        status, out, err = self.box.run(r, "svc", "fix-permissions", "--ws", "0")
        self.assertEqual(status, 0, err)
        self.assertIn("[ws0] already writable by penpot", out)

    def test_workspace_not_running(self):
        r = FakeRunner().on(STATE, Result(0, "exited\n"))
        status, out, err = self.box.run(r, "svc", "fix-permissions", "--ws", "1")
        self.assertEqual(status, 1)
        self.assertIn("not running", err)
        self.assertFalse([a for a in r.argvs() if is_fix(a)])

    def test_fix_script_failure(self):
        r = (FakeRunner()
             .on(STATE, Result(0, "running\n"))
             .on(is_fix, Result(1, "", "chown: boom\n")))
        status, out, err = self.box.run(r, "svc", "fix-permissions", "--ws", "1")
        self.assertEqual(status, 1)
        self.assertIn("fix-permissions failed", err)
        self.assertIn("chown: boom", err)
