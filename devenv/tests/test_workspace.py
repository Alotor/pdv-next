import subprocess
import unittest

from pdv import compose

from pdv.runner import Result, Runner

from .fake import Sandbox, compose_project, starts
from .test_ws_start import fresh_runner, session_starts
from .test_ws_start_recreate import first

REAL = Runner()


def real(argv):
    return REAL(argv, capture=True) if argv[0] == "git" else REAL(argv)


# The copy's git and rsync calls run for real; every other call is faked.
COPYING = (lambda a: a[0] == "rsync" or (a[0] == "git" and any(w in a for w in ("ls-files", "rev-parse", "switch", "config",
                                                                                 "remote"))),
           real)


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def ups(r, n):
    return [a for a in r.argvs() if compose_project(a) == f"penpotdev-ws{n}" and "up" in a]


class CopyTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        repo = self.box.checkout
        git(repo, "init", "-q", "-b", "develop")
        git(repo, "config", "user.email", "dev@example.com")
        git(repo, "config", "user.name", "Dev")
        (repo / ".gitignore").write_text("node_modules/\n")
        (repo / "tracked.txt").write_text("committed\n")
        git(repo, "add", ".")
        git(repo, "commit", "-q", "-m", "first")
        (repo / "tracked.txt").write_text("changed, not committed\n")
        (repo / "untracked.txt").write_text("new\n")
        (repo / "node_modules").mkdir()
        (repo / "node_modules" / "big.js").write_text("ignored\n")

    def start(self, *argv, runner=None):
        r = runner or first(fresh_runner(), COPYING)
        return r, *self.box.run(r, "ws", "start", *argv)

    def test_a_copy_leaves_the_checkouts_worktrees_behind(self):
        repo = self.box.checkout
        (repo / ".gitignore").write_text("node_modules/\n/.worktrees/\n")
        git(repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qam", "ignore worktrees")
        git(repo, "worktree", "add", "-q", "--relative-paths", str(repo / ".worktrees" / "t1"), "-b", "t1")
        r, status, _, err = self.start("--ws", "2")
        self.assertEqual(status, 0, err)
        copy = self.box.workspaces / "ws2"
        self.assertFalse((copy / ".worktrees").exists())
        self.assertFalse((copy / ".git" / "worktrees").exists())
        listed = subprocess.run(["git", "-C", str(copy), "worktree", "list"], capture_output=True, text=True)
        self.assertEqual(len(listed.stdout.splitlines()), 1, listed.stdout)
        ext = subprocess.run(["git", "-C", str(copy), "config", "extensions.relativeWorktrees"], capture_output=True)
        self.assertNotEqual(ext.returncode, 0, "the copy stays readable by git older than 2.48")

    def test_sync_is_refused_while_the_copy_has_worktrees(self):
        self.start("--ws", "2")
        (self.box.workspaces / "ws2" / ".git" / "worktrees" / "t1").mkdir(parents=True)
        r, status, _, err = self.start("--ws", "2", "--sync")
        self.assertEqual(status, 1)
        self.assertIn("--sync replaces", err)
        self.assertFalse([a for a in r.argvs() if a[0] == "rsync"])

    def test_a_missing_copy_is_made_then_started(self):
        r, status, out, err = self.start("--ws", "2")
        self.assertEqual(status, 0, err)
        copy = self.box.workspaces / "ws2"
        self.assertEqual((copy / "tracked.txt").read_text(), "changed, not committed\n")
        self.assertEqual((copy / "untracked.txt").read_text(), "new\n")
        self.assertFalse((copy / "node_modules").exists(), "git-ignored files are never copied")
        branch = subprocess.run(["git", "-C", str(copy), "branch", "--show-current"],
                                capture_output=True, text=True).stdout.strip()
        self.assertEqual(branch, "ws2/develop")
        self.assertIn("creating it", out)
        self.assertEqual(len(ups(r, 2)), 1)

    def test_sync_refreshes_an_existing_copy(self):
        self.start("--ws", "2")
        (self.box.checkout / "untracked.txt").write_text("newer\n")
        r, status, _, err = self.start("--ws", "2", "--sync")
        self.assertEqual(status, 0, err)
        self.assertEqual((self.box.workspaces / "ws2" / "untracked.txt").read_text(), "newer\n")

    def test_an_existing_copy_is_not_synced_without_the_flag(self):
        self.start("--ws", "2")
        (self.box.checkout / "untracked.txt").write_text("newer\n")
        self.start("--ws", "2")
        self.assertEqual((self.box.workspaces / "ws2" / "untracked.txt").read_text(), "new\n")

    def test_an_operation_in_progress_creates_nothing(self):
        (self.box.checkout / ".git" / "MERGE_HEAD").write_text("x\n")
        r, status, _, err = self.start("--ws", "2")
        self.assertEqual(status, 1)
        self.assertIn("merge", err)
        self.assertFalse((self.box.workspaces / "ws2").exists())
        self.assertFalse([a for a in r.argvs() if compose_project(a)])

    def test_a_slot_linked_to_a_worktree_is_not_synced(self):
        other = self.box.root / "worktree"
        other.mkdir()
        (self.box.workspaces / "ws3").symlink_to(other)
        r, status, _, err = self.start("--ws", "3", "--sync")
        self.assertEqual(status, 1)
        self.assertIn("linked to", err)
        self.assertEqual(list(other.iterdir()), [])

    def test_sync_on_ws0_is_refused(self):
        r, status, _, err = self.start("--sync")
        self.assertEqual(status, 2)
        self.assertFalse([a for a in r.argvs() if compose_project(a)])

    def test_sync_on_a_running_workspace_is_refused(self):
        self.start("--ws", "2")
        r = first(fresh_runner(state="running"), COPYING)
        r, status, _, err = self.start("--ws", "2", "--sync", runner=r)
        self.assertEqual(status, 1)
        self.assertIn("ws stop --ws 2", err)
        self.assertFalse([a for a in r.argvs() if a[0] == "rsync"])


def out_of(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True).stdout.strip()


class RemoteTest(unittest.TestCase):
    """The main checkout gets a remote wsN for each copy pdv makes (D80)."""

    setUp = CopyTest.setUp
    start = CopyTest.start

    def test_a_commit_in_the_copy_comes_back_with_a_fetch(self):
        _, status, out, err = self.start("--ws", "2")
        self.assertEqual(status, 0, err)
        repo, copy = self.box.checkout, self.box.workspaces / "ws2"
        self.assertIn("added the git remote ws2", out)
        self.assertEqual(out_of(repo, "config", "remote.ws2.url"), str(copy))
        self.assertEqual(out_of(repo, "config", "remote.ws2.fetch"), "+refs/heads/ws2/*:refs/remotes/ws2/*")
        self.assertEqual(out_of(repo, "config", "remote.ws2.pdv"), "true")
        git(copy, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qam", "in ws2")
        git(repo, "fetch", "-q", "ws2")
        self.assertEqual(out_of(repo, "log", "-1", "--format=%s", "ws2/develop"), "in ws2")
        self.assertEqual(out_of(repo, "branch", "-r"), "ws2/develop", "only the copy's ws2/ branches")

    def test_a_later_start_says_nothing_and_mends_the_url(self):
        self.start("--ws", "2")
        git(self.box.checkout, "remote", "set-url", "ws2", "/elsewhere")
        _, status, out, err = self.start("--ws", "2")
        self.assertEqual(status, 0, err)
        self.assertNotIn("git remote", out)
        self.assertEqual(out_of(self.box.checkout, "config", "remote.ws2.url"), str(self.box.workspaces / "ws2"))

    def test_the_developers_own_remote_is_left_alone(self):
        git(self.box.checkout, "remote", "add", "ws2", "/somewhere/else")
        _, status, out, err = self.start("--ws", "2")
        self.assertEqual(status, 0, err)
        self.assertIn("has a remote ws2 of its own (/somewhere/else); pdv leaves it", out)
        self.assertEqual(out_of(self.box.checkout, "config", "remote.ws2.url"), "/somewhere/else")
        self.assertEqual(out_of(self.box.checkout, "config", "remote.ws2.pdv"), "")

    def test_the_copy_does_not_keep_the_checkouts_remotes(self):
        self.start("--ws", "2")
        self.start("--ws", "3")
        copy = self.box.workspaces / "ws3"
        self.assertEqual(out_of(copy, "config", "--get-regexp", r"^remote\."), "")
        self.assertEqual(out_of(self.box.checkout, "remote"), "ws2\nws3")

    def test_a_remote_whose_folder_is_gone_is_dropped_but_its_branches_stay(self):
        self.start("--ws", "2")
        repo, copy = self.box.checkout, self.box.workspaces / "ws2"
        git(copy, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qam", "in ws2")
        git(repo, "fetch", "-q", "ws2")
        import shutil
        shutil.rmtree(copy)
        _, status, _, err = self.start("--ws", "3")
        self.assertEqual(status, 0, err)
        self.assertIn("removed the git remote ws2", err)
        self.assertEqual(out_of(repo, "remote"), "ws3")
        self.assertEqual(out_of(repo, "log", "-1", "--format=%s", "refs/remotes/ws2/develop"), "in ws2")

    def test_a_linked_slot_gets_no_remote(self):
        other = self.box.root / "clone"
        git(self.box.root, "clone", "-q", str(self.box.checkout), str(other))
        (self.box.workspaces / "ws3").symlink_to(other)
        _, status, _, err = self.start("--ws", "3")
        self.assertEqual(status, 0, err)
        self.assertEqual(out_of(self.box.checkout, "remote"), "")

    def test_the_fetch_runs_nothing_the_copy_sets(self):
        self.start("--ws", "2")
        repo, copy = self.box.checkout, self.box.workspaces / "ws2"
        marks = self.box.root / "marks"
        marks.mkdir()
        for hook in ("post-checkout", "pre-push", "reference-transaction", "post-merge", "post-receive",
                     "update", "pre-receive", "push-to-checkout"):
            path = copy / ".git" / "hooks" / hook
            path.write_text(f"#!/bin/sh\ntouch {marks}/{hook}\n")
            path.chmod(0o755)
        git(copy, "config", "core.fsmonitor", f"touch {marks}/fsmonitor; false")
        git(copy, "config", "uploadpack.packObjectsHook", f"touch {marks}/packobjects; false")
        git(copy, "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
            "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qam", "in ws2")
        for name in list(marks.iterdir()):
            name.unlink()
        git(repo, "fetch", "-q", "ws2")
        self.assertEqual(out_of(repo, "log", "-1", "--format=%s", "ws2/develop"), "in ws2")
        self.assertEqual(sorted(p.name for p in marks.iterdir()), [])


class BranchTest(unittest.TestCase):
    """`--branch REF`: a new copy starts on wsN/NAME at REF, without the live files (D80)."""

    setUp = CopyTest.setUp
    start = CopyTest.start

    def feature(self):
        repo = self.box.checkout
        git(repo, "stash", "-q", "--include-untracked")
        git(repo, "switch", "-q", "-c", "feature")
        (repo / "tracked.txt").write_text("on feature\n")
        git(repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qam", "feature")
        git(repo, "switch", "-q", "develop")
        git(repo, "stash", "pop", "-q")

    def test_a_new_copy_starts_on_the_branch_without_the_live_files(self):
        self.feature()
        r, status, out, err = self.start("--ws", "2", "--branch", "feature")
        self.assertEqual(status, 0, err)
        copy = self.box.workspaces / "ws2"
        self.assertEqual(out_of(copy, "branch", "--show-current"), "ws2/feature")
        self.assertEqual((copy / "tracked.txt").read_text(), "on feature\n")
        self.assertFalse((copy / "untracked.txt").exists())
        self.assertEqual(out_of(copy, "status", "--porcelain", "--untracked-files=no"), "")
        self.assertIn("the copy is on ws2/feature", out)
        self.assertEqual(len(ups(r, 2)), 1)

    def test_a_remote_branch_loses_its_remote_and_a_commit_keeps_its_hash(self):
        repo = self.box.checkout
        git(repo, "update-ref", "refs/remotes/origin/topic/x", "HEAD")
        _, status, _, err = self.start("--ws", "2", "--branch", "origin/topic/x")
        self.assertEqual(status, 0, err)
        self.assertEqual(out_of(self.box.workspaces / "ws2", "branch", "--show-current"), "ws2/topic/x")
        commit = out_of(repo, "rev-parse", "HEAD")
        _, status, _, err = self.start("--ws", "3", "--branch", commit)
        self.assertEqual(status, 0, err)
        self.assertEqual(out_of(self.box.workspaces / "ws3", "branch", "--show-current"), f"ws3/{commit[:7]}")

    def test_an_unknown_ref_makes_nothing(self):
        r, status, _, err = self.start("--ws", "2", "--branch", "no-such-branch")
        self.assertEqual(status, 2)
        self.assertIn("names no commit", err)
        self.assertFalse((self.box.workspaces / "ws2").exists())
        self.assertFalse([a for a in r.argvs() if compose_project(a)])

    def test_an_unknown_ref_claims_no_new_slot(self):
        r, status, _, err = self.start("--ws", "new", "--yes", "--branch", "no-such-branch")
        self.assertEqual(status, 2)
        self.assertEqual(list(self.box.workspaces.iterdir()), [])

    def test_only_with_a_copy_being_made(self):
        self.feature()
        self.start("--ws", "2")
        _, status, _, err = self.start("--ws", "2", "--branch", "feature")
        self.assertEqual(status, 2)
        self.assertIn("add --sync", err)
        _, status, _, err = self.start("--ws", "2", "--sync", "--branch", "feature")
        self.assertEqual(status, 0, err)
        self.assertEqual(out_of(self.box.workspaces / "ws2", "branch", "--show-current"), "ws2/feature")
        _, status, _, err = self.start("--branch", "feature")
        self.assertEqual(status, 2)
        self.assertIn("ws0 is the main checkout", err)


class AgentBranchTest(unittest.TestCase):
    def test_pdv_agent_passes_the_branch_to_its_start(self):
        import argparse
        from pdv.commands import agent
        parser = argparse.ArgumentParser()
        agent.arguments(parser)
        start = agent.start_args(parser.parse_args(["--branch", "origin/fix", "claude"]), 3)
        self.assertEqual(start.branch, "origin/fix")
        self.assertIsNone(agent.start_args(parser.parse_args(["claude"]), 3).branch)


class WorkdirTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.workdir = self.box.root / "work"
        self.checkout = self.workdir / "penpot"
        self.checkout.mkdir(parents=True)
        git(self.checkout, "init", "-q")
        for rel in ("docker/devenv/docker-compose.main.yml", "docker/devenv/docker-compose.infra.yml",
                    "docker/devenv/docker-compose.workdir.yml"):
            (self.checkout / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.checkout / rel).write_text("")
        (self.checkout / "docker/devenv/defaults.env").write_text(
            (self.box.checkout / "docker/devenv/defaults.env").read_text())
        for d in ("frontend", "backend", ".devenv"):
            (self.checkout / d).mkdir()
        self.env = {"PDV_CHECKOUT": str(self.checkout)}

    def runner(self):
        return first(fresh_runner(), COPYING)

    def test_the_workdir_is_mounted(self):
        r = self.runner()
        status, out, err = self.box.run(r, "ws", "start", "--workdir", str(self.workdir), env=self.env)
        self.assertEqual(status, 0, err)
        [up] = ups(r, 0)
        self.assertIn("docker/devenv/docker-compose.workdir.yml", up)
        call = r.find(lambda a: a is up)[0]
        self.assertEqual(call.env["PENPOT_WORKDIR"], str(self.workdir))
        self.assertEqual(call.env["PENPOT_SOURCE_PATH"], str(self.checkout))

    def test_another_checkout_is_refused(self):
        r = self.runner()
        status, _, err = self.box.run(r, "ws", "start", "--workdir", str(self.workdir))
        self.assertEqual(status, 2)
        self.assertIn("--repo", err)
        self.assertFalse([a for a in r.argvs() if compose_project(a)])

    def test_not_with_ws_or_sync(self):
        for extra in (["--ws", "0"], ["--sync"]):
            with self.subTest(extra=extra):
                r = self.runner()
                status, _, _ = self.box.run(r, "ws", "start", "--workdir", str(self.workdir), *extra, env=self.env)
                self.assertEqual(status, 2)

    def test_a_worktree_is_refused(self):
        git_dir = self.checkout / ".git"
        subprocess.run(["rm", "-rf", str(git_dir)], check=True)
        git_dir.write_text("gitdir: /elsewhere\n")
        status, _, err = self.box.run(self.runner(), "ws", "start", "--workdir", str(self.workdir), env=self.env)
        self.assertEqual(status, 2)
        self.assertIn("worktree", err)

    def test_missing_devenv_files_are_named(self):
        (self.checkout / "docker/devenv/docker-compose.workdir.yml").unlink()
        status, _, err = self.box.run(self.runner(), "ws", "start", "--workdir", str(self.workdir), env=self.env)
        self.assertEqual(status, 2)
        self.assertIn("docker-compose.workdir.yml", err)


class GpuAndNreplTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def test_gpu_without_the_nvidia_runtime_creates_nothing(self):
        r = first(fresh_runner(), (starts("docker", "info"), Result(0, "io.containerd.runc.v2 runc\n")))
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1", "--gpu")
        self.assertEqual(status, 1)
        self.assertIn("nvidia", err)
        self.assertFalse([a for a in r.argvs() if compose_project(a)])

    def test_the_nrepl_overlay_comes_with_the_checkout_file(self):
        overlay = self.box.checkout / "docker/devenv/docker-compose.nrepl.yml"
        overlay.write_text("services: {}\n")
        r = fresh_runner()
        status, out, err = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0, err)
        [up] = ups(r, 1)
        self.assertIn("docker/devenv/docker-compose.nrepl.yml", up)
        call = r.find(lambda a: a is up)[0]
        self.assertEqual(call.env["PENPOT_NREPL_PORT"], "16064")
        self.assertIn("127.0.0.1:16064", out)

    def test_every_start_publishes_the_relay_port_with_pdvs_file(self):
        r = fresh_runner()
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0, err)
        [up] = ups(r, 1)
        self.assertIn(str(compose.BROWSE_FILE), up)
        call = r.find(lambda a: a is up)[0]
        self.assertEqual(call.env["PDV_BROWSE_PORT"], "19991")
        self.assertIn(str(compose.BROWSER_FILE), up)
        self.assertEqual(call.env["PDV_BROWSER_PORT"], "19223")

    def test_no_nrepl_overlay_without_the_file(self):
        r = fresh_runner()
        _, out, _ = self.box.run(r, "ws", "start", "--ws", "1")
        [up] = ups(r, 1)
        self.assertNotIn("docker/devenv/docker-compose.nrepl.yml", up)
        self.assertNotIn("nREPL", out)
        self.assertTrue(session_starts(r))


if __name__ == "__main__":
    unittest.main()
