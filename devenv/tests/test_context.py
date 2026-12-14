import unittest

from pdv.context import Context

from .fake import Sandbox


def context(box, checkout, found_by):
    return Context(checkout=checkout, found_by=found_by, environ=box.env, code_dir=box.root)


class DefaultWorkspaceTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()

    def test_the_main_checkout_defaults_to_ws0(self):
        ctx = context(self.box, self.box.checkout, "cwd")
        self.assertEqual((ctx.copy, ctx.default_ws), (None, 0))

    def test_a_copy_defaults_to_its_own_number_however_it_was_found(self):
        copy = self.box.copy(2)
        for found_by in ("cwd", "launcher", "repo-flag", "env", "config"):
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
