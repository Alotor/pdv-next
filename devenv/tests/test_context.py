import unittest
from pathlib import Path

from pdv.context import Context

from .fake import Sandbox


def context(box, checkout, found_by):
    return Context(checkout=checkout, found_by=found_by, environ=box.env, code_dir=box.root)


class DefaultWorkspaceTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)

    def test_the_main_checkout_defaults_to_ws0(self):
        ctx = context(self.box, self.box.checkout, "cwd")
        self.assertEqual((ctx.copy, ctx.default_ws), (None, 0))

    def test_a_copy_defaults_to_its_own_number_however_it_was_found(self):
        copy = self.box.copy(2)
        for found_by in ("cwd", "repo-flag", "env", "config"):
            with self.subTest(found_by=found_by):
                self.assertEqual(context(self.box, copy, found_by).default_ws, 2)

    def test_a_slot_linked_to_a_worktree_defaults_to_its_number(self):
        worktree = self.box.root / "worktrees" / "feature"
        worktree.mkdir(parents=True)
        (self.box.workspaces / "ws3").symlink_to(worktree)
        self.assertEqual(context(self.box, worktree, "cwd").default_ws, 3)

    def test_a_directory_named_like_a_slot_elsewhere_is_not_a_copy(self):
        elsewhere = self.box.root / "other" / "ws4"
        elsewhere.mkdir(parents=True)
        self.assertIsNone(context(self.box, elsewhere, "cwd").copy)

    def test_an_explicit_ws_wins_over_the_default(self):
        copy = self.box.copy(2)
        self.assertEqual(context(self.box, copy, "cwd").ws("1"), 1)


if __name__ == "__main__":
    unittest.main()


class OwningCheckoutTest(unittest.TestCase):
    """pdv run from inside <C>/.worktrees/NAME acts on C, the checkout whose workspace runs it."""

    def setUp(self):
        import shutil
        import tempfile
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.co = self.tmp / "penpot"
        (self.co / ".git").mkdir(parents=True)
        self.wt = self.co / ".worktrees" / "fix"
        self.wt.mkdir(parents=True)
        (self.wt / ".git").write_text("gitdir: ../../.git/worktrees/fix\n")
        self.workspaces = self.tmp / "workspaces"
        self.workspaces.mkdir()

    def test_a_worktree_acts_on_its_checkout(self):
        from pdv.context import owning_checkout
        self.assertEqual(owning_checkout(self.wt, self.workspaces), (self.co, self.wt))

    def test_the_checkout_itself(self):
        from pdv.context import owning_checkout
        self.assertEqual(owning_checkout(self.co, self.workspaces), (self.co, None))

    def test_a_worktree_a_slot_links_to_is_a_workspace_of_its_own(self):
        from pdv.context import owning_checkout
        (self.workspaces / "ws3").symlink_to(self.wt)
        self.assertEqual(owning_checkout(self.wt, self.workspaces), (self.wt, None))


class MissingProgramTest(unittest.TestCase):
    def test_a_missing_program_is_pdvs_error_not_a_traceback(self):
        from pdv.command import PdvError
        from pdv.runner import Runner
        with self.assertRaises(PdvError) as raised:
            Runner()(["pdv-no-such-program", "--version"], capture=True)
        self.assertEqual(raised.exception.status, 127)
        self.assertIn("pdv-no-such-program", str(raised.exception))
