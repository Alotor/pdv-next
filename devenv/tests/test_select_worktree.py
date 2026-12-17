"""pdv's select-worktree: which checkout a name resolves to, run with bash on a temporary tree."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from pdv import recipes

SCRIPT = recipes.SCRIPTS / "select-worktree"


class ResolveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.checkout = self.root / "home" / "penpot"
        self.workdir = self.root / "home" / "workdir"
        self.make(self.checkout)
        self.workdir.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, path: Path) -> Path:
        path.mkdir(parents=True, exist_ok=True)
        (path / ".git").touch()
        return path

    def resolve(self, name: str) -> subprocess.CompletedProcess:
        script = (f'source "{SCRIPT}"; DEFAULT_CHECKOUT="{self.checkout}"; '
                  f'WORKDIR_ROOT="{self.workdir}"; resolve_checkout "$1"')
        return subprocess.run(["bash", "-c", script, "test", name], capture_output=True, text=True)

    def test_a_worktree_in_the_checkout(self):
        wt = self.make(self.checkout / ".worktrees" / "review")
        r = self.resolve("review")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), str(wt))

    def test_the_workdir_comes_first(self):
        first = self.make(self.workdir / "worktrees" / "review")
        self.make(self.checkout / ".worktrees" / "review")
        self.assertEqual(self.resolve("review").stdout.strip(), str(first))

    def test_a_link_out_of_the_folder_is_refused(self):
        outside = self.make(self.root / "elsewhere")
        (self.checkout / ".worktrees").mkdir()
        (self.checkout / ".worktrees" / "review").symlink_to(outside)
        self.assertNotEqual(self.resolve("review").returncode, 0)

    def test_a_folder_that_leads_out_of_the_checkout_is_refused(self):
        outside = self.root / "elsewhere"
        self.make(outside / "review")
        (self.checkout / ".worktrees").symlink_to(outside)
        self.assertNotEqual(self.resolve("review").returncode, 0)

    def test_the_checkout_itself(self):
        self.assertEqual(self.resolve("penpot").stdout.strip(), str(self.checkout))


if __name__ == "__main__":
    unittest.main()
