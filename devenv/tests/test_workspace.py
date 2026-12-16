import subprocess
import unittest

from pdv.runner import Result, Runner

from .fake import Sandbox, compose_project, starts
from .test_ws_start import detached_execs, fresh_runner
from .test_ws_start_recreate import first

REAL = Runner()


def real(argv):
    return REAL(argv, capture=True) if argv[0] == "git" else REAL(argv)


# The copy's git and rsync calls run for real; every other call is faked.
COPYING = (lambda a: a[0] == "rsync" or (a[0] == "git" and any(w in a for w in ("ls-files", "rev-parse", "switch"))),
           real)


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def ups(r, n):
    return [a for a in r.argvs() if compose_project(a) == f"penpotdev-ws{n}" and "up" in a]


class CopyTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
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

    def test_a_copys_worktrees_folder_is_mounted(self):
        self.start("--ws", "2")
        (self.box.workspaces / "ws2-worktrees").mkdir()
        r, status, _, err = self.start("--ws", "2")
        self.assertEqual(status, 0, err)
        [up] = ups(r, 2)
        call = r.find(lambda a: a is up)[0]
        self.assertEqual(call.env["PDV_WORKTREES"], str(self.box.workspaces / "ws2-worktrees"))
        self.assertEqual(call.env["PDV_WORKTREES_TARGET"], "/home/penpot/ws2-worktrees")
        self.assertEqual(call.env["PDV_CHECKOUT_ALIAS_SOURCE"], str((self.box.workspaces / "ws2").resolve()))
        self.assertEqual(call.env["PDV_CHECKOUT_ALIAS_TARGET"], "/home/penpot/ws2")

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


class WorkdirTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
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

    def test_the_checkouts_worktrees_folder_is_mounted_beside_it(self):
        r = self.runner()
        self.box.run(r, "ws", "start", "--workdir", str(self.workdir), env=self.env)
        [up] = ups(r, 0)
        self.assertNotIn("PDV_WORKTREES", r.find(lambda a: a is up)[0].env)
        (self.workdir / "penpot-worktrees").mkdir()
        r = self.runner()
        status, _, err = self.box.run(r, "ws", "start", "--workdir", str(self.workdir), env=self.env)
        self.assertEqual(status, 0, err)
        [up] = ups(r, 0)
        self.assertIn("docker-compose.worktrees.yml", " ".join(up))
        call = r.find(lambda a: a is up)[0]
        self.assertEqual(call.env["PDV_WORKTREES"], str(self.workdir / "penpot-worktrees"))
        self.assertEqual(call.env["PDV_WORKTREES_TARGET"], "/home/penpot/penpot-worktrees")
        self.assertNotIn("PDV_CHECKOUT_ALIAS_TARGET", call.env, "a checkout named penpot is ~/penpot already")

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
        self.box = Sandbox()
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

    def test_no_nrepl_overlay_without_the_file(self):
        r = fresh_runner()
        _, out, _ = self.box.run(r, "ws", "start", "--ws", "1")
        [up] = ups(r, 1)
        self.assertNotIn("docker/devenv/docker-compose.nrepl.yml", up)
        self.assertNotIn("nREPL", out)
        self.assertTrue(detached_execs(r))


if __name__ == "__main__":
    unittest.main()
