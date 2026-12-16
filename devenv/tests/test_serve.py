import unittest
from unittest import mock

from pdv import serving
from pdv.runner import Result

from .fake import has, starts
from .test_wt import EXEC_GIT, SERVED, STATE, WtBase

HAS_SESSION = has("tmux", "has-session")
WINDOWS = has("tmux", "list-windows")
WATCH_PATH = has("tmux", "display-message")
WORKERS = has("ps", "-C", "nginx")
SELECT = lambda a: a[:2] == ["docker", "exec"] and any("select-worktree" in x for x in a)  # noqa: E731
BUILD = lambda a: a[:2] == ["docker", "exec"] and any("shadow-cljs compile" in x for x in a)  # noqa: E731
NEW_WINDOW = has("tmux", "new-window")
SEND = has("tmux", "send-keys")
KILL = has("tmux", "kill-window")
PANES = has("tmux", "list-panes")
PANE_BUSY = has("pane-busy")


class NameTest(unittest.TestCase):
    def test_paths_name_their_checkout(self):
        self.assertEqual(serving.name_of("/home/penpot/penpot"), "penpot")
        self.assertEqual(serving.name_of("/home/penpot/penpot/frontend"), "penpot")
        self.assertEqual(serving.name_of("/home/penpot/penpot/.worktrees/review"), "review")
        self.assertEqual(serving.name_of("/home/penpot/penpot/.worktrees/review/frontend"), "review")
        self.assertEqual(serving.name_of("/home/penpot/workdir/other"), "/home/penpot/workdir/other")
        self.assertIsNone(serving.name_of(None))


class ServeTest(WtBase):
    def setUp(self):
        super().setUp()
        self.new("review")
        patcher = mock.patch("pdv.serving.wait_ready", return_value="ready")
        self.wait_ready = patcher.start()
        self.addCleanup(patcher.stop)

    def runner(self, *, watch=None, served="/home/penpot/penpot", **kw):
        """A running workspace whose frontend watch runs in `watch` (a container path), or none."""
        r = super().runner(ws0=True, served=served, **kw)
        windows = "0\tshell\t1\n" + ("1\tfrontend watch\t1\n" if watch else "")
        # nginx's workers before select-worktree, then the ones its reload starts.
        generations = iter(["11 nginx: worker process\n", "11 nginx: worker process is shutting down\n"
                            "12 nginx: worker process\n"])
        for rule in ((HAS_SESSION, Result(0)), (WINDOWS, Result(0, windows)),
                     (WATCH_PATH, Result(0, f"{watch}\n" if watch else "")),
                     (WORKERS, lambda a: Result(0, next(generations, "12 nginx: worker process\n"))),
                     (PANES, Result(0, "4242\n")), (PANE_BUSY, Result(0)),
                     (SELECT, Result(0)), (BUILD, Result(0)), (NEW_WINDOW, Result(0)), (SEND, Result(0)),
                     (KILL, Result(0))):
            r.rules.insert(0, rule)
        return r

    def serve(self, *args, **kw):
        r = self.runner(**kw)
        return (r, *self.box.run(r, "serve", *args))

    def test_without_a_name_it_names_what_is_served_and_watched(self):
        _, status, out, err = self.serve(served="/home/penpot/penpot/.worktrees/review",
                                         watch="/home/penpot/penpot/frontend")
        self.assertEqual(status, 0, err)
        self.assertIn("serving review; the frontend watch runs in penpot", out)

    def test_a_worktree_is_built_once_then_selected(self):
        r, status, out, err = self.serve("review", watch="/home/penpot/penpot/frontend")
        self.assertEqual(status, 0, err)
        [build] = r.find(BUILD)
        self.assertIn("/home/penpot/penpot/.worktrees/review/frontend", build.argv)
        self.assertNotIn("build:wasm", " ".join(build.argv), "the copied renderer output is kept")
        [select] = r.find(SELECT)
        self.assertEqual(select.argv[-1], "review")
        self.assertFalse(r.find(KILL), "the checkout's watch stays")
        self.assertIn("serving review", out)

    def test_a_changed_renderer_is_built(self):
        (self.worktrees / "review" / "render-wasm" / "Cargo.toml").write_text("[package]\nname = 'x'\n")
        r, status, out, err = self.serve("review")
        self.assertEqual(status, 0, err)
        [build] = r.find(BUILD)
        self.assertIn("pnpm run build:wasm", " ".join(build.argv))

    def test_a_failed_build_selects_nothing(self):
        r = self.runner()
        r.rules.insert(0, (BUILD, Result(1)))
        status, _, err = self.box.run(r, "serve", "review")
        self.assertEqual(status, 1)
        self.assertIn("served checkout is unchanged", err)
        self.assertFalse(r.find(SELECT))

    def test_the_branch_select_worktree_runs_when_the_checkout_has_it(self):
        script = self.box.checkout / serving.BRANCH_SELECT
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text("#!/bin/sh\n")
        r, status, _, err = self.serve("penpot")
        self.assertEqual(status, 0, err)
        [select] = r.find(SELECT)
        self.assertIn("bash", select.argv)
        self.assertIn(f"/home/penpot/penpot/{serving.BRANCH_SELECT}", select.argv)

    def test_watch_moves_the_frontend_watch_to_the_worktree(self):
        r, status, out, err = self.serve("review", "--watch", watch="/home/penpot/penpot/frontend")
        self.assertEqual(status, 0, err)
        self.assertTrue(r.find(KILL), "the checkout's watch stops")
        self.assertFalse(r.find(BUILD))
        sent = [c.argv[-2] for c in r.find(SEND)]
        self.assertEqual(sent[0], "cd /home/penpot/penpot/.worktrees/review/frontend")
        self.assertIn("export PENPOT_DEVENV_WASM_BUILD=false", sent)
        self.assertIn("./scripts/watch app", sent[-1])
        self.assertEqual(r.find(SELECT)[0].argv[-1], "review")

    def test_penpot_moves_the_watch_back(self):
        r, status, _, err = self.serve("penpot", watch="/home/penpot/penpot/.worktrees/review/frontend",
                                       served="/home/penpot/penpot/.worktrees/review")
        self.assertEqual(status, 0, err)
        self.assertTrue(r.find(KILL))
        sent = [c.argv[-2] for c in r.find(SEND)]
        self.assertEqual(sent[0], "cd /home/penpot/penpot/frontend")
        self.assertNotIn("export PENPOT_DEVENV_WASM_BUILD=false", sent)
        self.assertEqual(r.find(SELECT)[0].argv[-1], "penpot")

    def test_a_watch_that_does_not_get_ready_selects_nothing(self):
        self.wait_ready.return_value = "failed"
        r, status, _, err = self.serve("review", "--watch", watch="/home/penpot/penpot/frontend")
        self.assertEqual(status, 1)
        self.assertIn("is failed", err)
        self.assertFalse(r.find(SELECT))

    def test_an_unknown_worktree_is_refused(self):
        _, status, _, err = self.serve("nope")
        self.assertEqual(status, 1)
        self.assertIn("no worktree nope", err)

    def test_a_stopped_workspace_is_refused(self):
        r = self.runner()
        r.rules.insert(0, (STATE, Result(1)))
        status, _, err = self.box.run(r, "serve", "review")
        self.assertEqual(status, 1)
        self.assertIn("pdv ws start", err)

    def test_rm_refuses_the_watched_worktree(self):
        r = self.runner(watch="/home/penpot/penpot/.worktrees/review/frontend")
        status, _, err = self.box.run(r, "wt", "rm", "review")
        self.assertEqual(status, 1)
        self.assertIn("frontend watch runs in review", err)


if __name__ == "__main__":
    unittest.main()
