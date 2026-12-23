import os
import subprocess
import sys
import shutil
import tempfile
import unittest
from pathlib import Path

from pdv import selfcopy


class SelfCopyTest(unittest.TestCase):
    def setUp(self):
        self.source = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.source)

    def test_copies_the_code_and_a_wrapper(self):
        self.assertTrue(selfcopy.install(self.source))
        copy = self.source / ".devenv" / "pdv"
        self.assertTrue((copy / "launcher").is_file())
        self.assertTrue((copy / "main.py").is_file())
        self.assertTrue((copy / "pdv" / "cli.py").is_file())
        self.assertTrue((copy / "pdv" / "scripts" / "frontend-watch").is_file())
        self.assertFalse(list(copy.rglob("__pycache__")))
        wrapper = self.source / ".devenv" / "bin" / "pdv"
        self.assertTrue(os.access(wrapper, os.X_OK))

    def test_a_second_install_with_the_same_code_copies_nothing(self):
        selfcopy.install(self.source)
        self.assertFalse(selfcopy.install(self.source))

    def test_a_changed_copy_is_replaced_whole(self):
        selfcopy.install(self.source)
        copy = self.source / ".devenv" / "pdv"
        (copy / "pdv" / "stray.py").write_text("")
        (copy / selfcopy.STAMP).write_text("old\n")
        self.assertTrue(selfcopy.install(self.source))
        self.assertFalse((copy / "pdv" / "stray.py").exists())
        self.assertFalse((self.source / ".devenv" / ".pdv.old").exists())

    def test_the_copy_does_not_copy_itself(self):
        selfcopy.install(self.source)
        self.assertFalse(selfcopy.install(self.source, code=self.source / ".devenv" / "pdv"))

    def test_the_wrapper_runs_the_copy(self):
        checkout = self.source / "penpot"
        (checkout / "docker" / "devenv").mkdir(parents=True)
        (checkout / ".git").mkdir()
        selfcopy.install(checkout)
        env = {**os.environ, "PDV_IN_CONTAINER": "0", "PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}"}
        r = subprocess.run([str(checkout / ".devenv" / "bin" / "pdv"), "--repo", str(checkout), "--help"],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("act on the services inside a workspace", r.stdout)


if __name__ == "__main__":
    unittest.main()
