import os
import unittest
from unittest import mock

from pdv import rootless
from pdv.runner import Result

from .fake import Sandbox, compose_project, has, starts
from .test_ws_start import fresh_runner
from .test_ws_start_recreate import first

INFO = starts("docker", "info", "--format", "{{json .SecurityOptions}}")
ROOTLESS = (INFO, Result(0, '["name=seccomp,profile=builtin","name=rootless","name=cgroupns"]\n'))
ROOTFUL = (INFO, Result(0, '["name=seccomp,profile=builtin","name=cgroupns"]\n'))
CUID = 100999


def finds(r):
    return [a for a in r.argvs() if a[0] == "find"]


class RootlessTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.tree = self.box.copy(1)

    def start(self, *rules, uid=CUID):
        r = first(fresh_runner(), *rules)
        with mock.patch.object(rootless, "container_uid", return_value=uid):
            status, out, err = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0, err)
        return r, out

    def test_rootful_docker_grants_nothing_and_runs_no_probe(self):
        r, _ = self.start(ROOTFUL)
        self.assertEqual(finds(r), [])
        self.assertFalse(r.find(starts("docker", "run")))

    def test_rootless_grants_the_tree_before_the_container_starts(self):
        r, out = self.start(ROOTLESS)
        me = str(os.getuid())
        self.assertEqual(finds(r), [
            ["find", str(self.tree), "-user", me, "!", "-type", "l",
             "-exec", "setfacl", "-m", f"u:{CUID}:rwX", "{}", "+"],
            ["find", str(self.tree), "-user", me, "-type", "d",
             "-exec", "setfacl", "-m", f"d:u:{CUID}:rwx,d:u:{me}:rwx", "{}", "+"],
        ])
        order = [("find" if a[0] == "find" else "up") for a in r.argvs()
                 if a[0] == "find" or (compose_project(a) == "penpotdev-ws1" and "up" in a)]
        self.assertEqual(order, ["find", "find", "up"])
        self.assertTrue(r.find(has("--user", "penpot", "-c")), "the access is checked from a container")
        self.assertIn(f"host uid {CUID}", out)

    def test_an_existing_grant_is_not_walked_again(self):
        acl = Result(0, f"user::rwx\nuser:{CUID}:rwx\ndefault:user:{CUID}:rwx\n")
        r, _ = self.start(ROOTLESS, (starts("getfacl"), acl))
        self.assertEqual(finds(r), [])

    def test_the_same_uid_needs_no_grant(self):
        r, _ = self.start(ROOTLESS, uid=os.getuid())
        self.assertEqual(finds(r), [])

    def test_without_setfacl_it_says_so_and_starts(self):
        with mock.patch.object(rootless.shutil, "which", return_value=None):
            r, out = self.start(ROOTLESS)
        self.assertEqual(finds(r), [])
        self.assertIn("setfacl is missing", out)
        self.assertTrue([a for a in r.argvs() if compose_project(a) == "penpotdev-ws1" and "up" in a])

    def test_the_uid_is_measured_from_a_file_the_container_writes(self):
        def touch(argv):
            mount = argv[argv.index("-v") + 1].split(":")[0]
            open(os.path.join(mount, "uid"), "w").close()
            return Result(0)
        r = first(fresh_runner(), (starts("docker", "run"), touch))
        self.assertEqual(rootless.container_uid(rootless.Docker(r), "img"), os.getuid())

    def test_a_probe_left_behind_is_named(self):
        import contextlib
        import io
        import shutil
        made, rmtree = [], shutil.rmtree

        def touch(argv):
            made.append(argv[argv.index("-v") + 1].split(":")[0])
            self.addCleanup(rmtree, made[0])
            open(os.path.join(made[0], "uid"), "w").close()
            return Result(0)
        r = first(fresh_runner(), (starts("docker", "run"), touch))
        out = io.StringIO()
        with mock.patch.object(rootless.shutil, "rmtree", side_effect=PermissionError("denied")), \
                contextlib.redirect_stdout(out):
            self.assertEqual(rootless.container_uid(rootless.Docker(r), "img"), os.getuid())
        self.assertIn(f"warning: could not remove {made[0]}: denied; remove it by hand", out.getvalue())


if __name__ == "__main__":
    unittest.main()
