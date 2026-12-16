import json
import subprocess
import unittest
from pathlib import Path

from pdv.runner import Result, Runner

from .fake import FakeRunner, Sandbox, starts

STATE = starts("docker", "inspect", "-f", "{{.State.Status}}")
MOUNTS = lambda a: a[:2] == ["docker", "inspect"] and any("Mounts" in x for x in a)  # noqa: E731
IMAGE = starts("docker", "image", "inspect")
IMAGE_GIT = lambda a: a[:3] == ["docker", "run", "--rm"] and a[-1] == "--version"  # noqa: E731
EXEC_GIT = lambda a: a[:2] == ["docker", "exec"] and a[-2:] == ["git", "--version"]  # noqa: E731
SERVED = lambda a: a[:2] == ["docker", "exec"] and a[-2:] == ["cat", "/etc/nginx/penpot-checkout.conf"]  # noqa: E731
HOST_GIT = lambda a: a == ["git", "--version"]  # noqa: E731
REAL = lambda a: a[0] in ("git", "cp", "du")  # noqa: E731


def real(argv):
    return Runner()(argv, capture=True)


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                          check=True, capture_output=True, text=True).stdout


class WtBase(unittest.TestCase):
    """A real git repository at <root>/penpot, its worktrees in <root>/penpot-worktrees; Docker is faked."""

    def setUp(self):
        self.box = Sandbox()
        co = self.box.checkout
        (co / "render-wasm").mkdir()
        (co / "render-wasm" / "Cargo.toml").write_text("[package]\n")
        (co / ".gitignore").write_text("/.pnpm-store\nfrontend/.shadow-cljs/\n.devenv/\nfrontend/resources/public/js/\n"
                                       "frontend/src/app/render_wasm/api/shared.js\n")
        git(co, "init", "-q", "-b", "develop")
        git(co, "add", ".")
        git(co, "commit", "-q", "-m", "init")
        # What a start of ws0 leaves built in the checkout.
        for rel, text in (("frontend/.shadow-cljs/builds/main/x.cache", "cache"),
                          (".devenv/run/frontend-shadow.stamp", "abc"),
                          ("frontend/resources/public/js/config.js", "var penpotFlags = '';"),
                          ("frontend/resources/public/js/render-wasm.js", "js"),
                          ("frontend/resources/public/js/render-wasm.wasm", "wasm"),
                          ("frontend/src/app/render_wasm/api/shared.js", "shared")):
            (co / rel).parent.mkdir(parents=True, exist_ok=True)
            (co / rel).write_text(text)
        self.worktrees = self.box.root / "penpot-worktrees"

    def runner(self, *, ws0=None, image_git="git version 2.53.0", host_git=None, served=None):
        """ws0 None: no container; else the host folder mounted at the worktrees' container path, or ''."""
        r = FakeRunner()
        if host_git:
            r.on(HOST_GIT, stdout=host_git)
        r.on(REAL, real)
        if ws0 is None:
            r.on(STATE, Result(1))
        else:
            r.on(STATE, stdout="running\n")
            r.on(MOUNTS, stdout=f"/home/penpot/penpot-worktrees\t{ws0}\n" if ws0 else "")
            r.on(EXEC_GIT, stdout=image_git)
            r.on(SERVED, Result(0, f'set $penpot_checkout "{served}";\n') if served else Result(1))
        r.on(IMAGE, Result(0))
        r.on(IMAGE_GIT, stdout=image_git)
        return r

    def new(self, *args, **kw):
        return self.box.run(self.runner(**kw), "wt", "new", *args)


class WtNewTest(WtBase):
    def test_makes_a_relative_worktree_on_a_new_branch(self):
        status, out, err = self.new("t1")
        self.assertEqual(status, 0, err)
        wt = self.worktrees / "t1"
        self.assertTrue((wt / ".git").read_text().startswith("gitdir: ../"))
        self.assertEqual(git(self.box.checkout, "config", "extensions.relativeWorktrees").strip(), "true")
        self.assertEqual(git(self.box.checkout, "config", "worktree.useRelativePaths").strip(), "true")
        self.assertEqual(git(wt, "branch", "--show-current").strip(), "t1")
        self.assertIn("/home/penpot/penpot-worktrees/t1", out)
        self.assertEqual(Path(wt, ".pnpm-store").readlink(), Path("../.pnpm-store"))
        self.assertTrue((self.worktrees / ".pnpm-store").is_dir())

    def test_copies_the_cache_its_stamp_config_js_and_the_renderer(self):
        status, out, err = self.new("t1")
        self.assertEqual(status, 0, err)
        wt = self.worktrees / "t1"
        for rel in ("frontend/.shadow-cljs/builds/main/x.cache", ".devenv/run/frontend-shadow.stamp",
                    "frontend/resources/public/js/config.js", "frontend/resources/public/js/render-wasm.wasm",
                    "frontend/src/app/render_wasm/api/shared.js"):
            self.assertTrue((wt / rel).is_file(), rel)
        self.assertIn("renderer output copied", out)

    def test_the_renderer_is_not_copied_when_render_wasm_differs(self):
        co = self.box.checkout
        git(co, "switch", "-q", "-c", "other")
        (co / "render-wasm" / "Cargo.toml").write_text("[package]\nname = 'x'\n")
        git(co, "commit", "-q", "-am", "renderer change")
        git(co, "switch", "-q", "develop")
        status, out, err = self.new("t1", "other")
        self.assertEqual(status, 0, err)
        self.assertFalse((self.worktrees / "t1" / "frontend/resources/public/js/render-wasm.wasm").exists())
        self.assertIn("renderer not copied", out)

    def test_branch_from_a_ref(self):
        status, _, err = self.new("t1", "develop", "-b", "fix/x")
        self.assertEqual(status, 0, err)
        self.assertEqual(git(self.worktrees / "t1", "branch", "--show-current").strip(), "fix/x")

    def test_an_old_host_git_is_refused_and_nothing_is_made(self):
        status, _, err = self.new("t1", host_git="git version 2.47.3")
        self.assertEqual(status, 1)
        self.assertIn("the host has git 2.47", err)
        self.assertFalse((self.worktrees / "t1").exists())

    def test_an_old_image_git_is_refused_and_the_repository_keeps_no_extension(self):
        status, _, err = self.new("t1", image_git="git version 2.47.3")
        self.assertEqual(status, 1)
        self.assertIn("penpotapp/devenv:latest has git 2.47", err)
        self.assertFalse((self.worktrees / "t1").exists())
        r = subprocess.run(["git", "-C", str(self.box.checkout), "config", "extensions.relativeWorktrees"],
                           capture_output=True)
        self.assertNotEqual(r.returncode, 0)

    def test_a_running_ws0_is_asked_for_its_git(self):
        r = self.runner(ws0=self.worktrees, image_git="git version 2.47.3")
        r.rules.insert(0, (EXEC_GIT, Result(0, "git version 2.53.0")))
        status, _, err = self.box.run(r, "wt", "new", "t1")
        self.assertEqual(status, 0, err)

    def test_a_running_container_without_the_folder_is_refused_and_the_folder_made(self):
        status, _, err = self.new("t1", ws0="")
        self.assertEqual(status, 1)
        self.assertIn("pdv ws start --recreate", err)
        self.assertTrue(self.worktrees.is_dir())
        self.assertFalse((self.worktrees / "t1").exists())

    def test_a_running_copy_without_the_checkout_under_its_own_name_is_refused(self):
        copy = self.box.copy(1)
        git(copy, "init", "-q", "-b", "develop")
        git(copy, "add", ".")
        git(copy, "commit", "-q", "-m", "init")
        folder = self.box.workspaces / "ws1-worktrees"
        r = self.runner(ws0=folder)
        r.rules.insert(0, (MOUNTS, Result(0, f"/home/penpot/ws1-worktrees\t{folder}\n")))
        status, _, err = self.box.run(r, "wt", "new", "t1", env={"PDV_CHECKOUT": str(copy)})
        self.assertEqual(status, 1)
        self.assertIn("--recreate", err)
        r = self.runner()
        r.rules.insert(0, (STATE, Result(0, "running\n")))
        r.rules.insert(0, (MOUNTS, Result(0, f"/home/penpot/ws1-worktrees\t{folder}\n/home/penpot/ws1\t{copy}\n")))
        r.rules.insert(0, (EXEC_GIT, Result(0, "git version 2.53.0")))
        r.rules.insert(0, (SERVED, Result(1)))
        status, _, err = self.box.run(r, "wt", "new", "t1", env={"PDV_CHECKOUT": str(copy)})
        self.assertEqual(status, 0, err)

    def test_bad_names_are_refused(self):
        for name in ("a/b", "..", ".pnpm-store", "x y"):
            status, _, err = self.new(name)
            self.assertEqual(status, 2, (name, err))

    def test_a_workspace_copy_gets_worktrees_of_its_own(self):
        copy = self.box.copy(1)
        git(copy, "init", "-q", "-b", "develop")
        git(copy, "add", ".")
        git(copy, "commit", "-q", "-m", "init")
        r = self.runner()
        status, out, err = self.box.run(r, "wt", "new", "t1", env={"PDV_CHECKOUT": str(copy)})
        self.assertEqual(status, 0, err)
        self.assertEqual((self.box.workspaces / "ws1-worktrees" / "t1" / ".git").read_text().strip(),
                         "gitdir: ../../ws1/.git/worktrees/t1")
        self.assertTrue((self.box.workspaces / "ws1-worktrees" / "t1" / ".git").is_file())
        self.assertIn("ws1's container: /home/penpot/ws1-worktrees/t1", out)
        [state] = r.find(STATE)
        self.assertIn("ws1", state.argv[-1])

    def test_run_from_inside_a_worktree_acts_on_the_checkout(self):
        self.new("t1")
        status, _, err = self.box.run(self.runner(), "wt", "new", "t2",
                                      env={"PDV_CHECKOUT": str(self.worktrees / "t1")})
        self.assertEqual(status, 0, err)
        self.assertTrue((self.worktrees / "t2").is_dir())

    def test_pull_request_becomes_a_branch(self):
        upstream = self.box.root / "upstream"
        git(self.box.root, "clone", "-q", str(self.box.checkout), str(upstream))
        (upstream / "pr.txt").write_text("change")
        git(upstream, "add", "pr.txt")
        git(upstream, "commit", "-q", "-m", "pr")
        git(upstream, "update-ref", "refs/pull/7/head", "HEAD")
        git(self.box.checkout, "remote", "add", "origin", str(upstream))
        status, _, err = self.new("pr-7", "--pr", "7")
        self.assertEqual(status, 0, err)
        wt = self.worktrees / "pr-7"
        self.assertEqual(git(wt, "branch", "--show-current").strip(), "pr/7")
        self.assertTrue((wt / "pr.txt").is_file())
        status, _, err = self.new("pr-7b", "--pr", "7")
        self.assertEqual(status, 1)
        self.assertIn("pr/7 exists", err)


class WtListRmTest(WtBase):
    def test_list_names_branch_changes_and_served(self):
        self.new("t1")
        self.new("t2")
        (self.worktrees / "t2" / "edit.txt").write_text("x")
        r = self.runner(ws0=self.worktrees, served="/home/penpot/penpot-worktrees/t1")
        status, out, err = self.box.run(r, "wt", "list", "--json")
        self.assertEqual(status, 0, err)
        rows = {row["name"]: row for row in json.loads(out)}
        self.assertEqual(set(rows), {"t1", "t2"})
        self.assertTrue(rows["t1"]["served"])
        self.assertFalse(rows["t1"]["changes"])
        self.assertTrue(rows["t2"]["changes"])
        self.assertEqual(rows["t2"]["branch"], "t2")
        self.assertIsInstance(rows["t1"]["size_kib"], int)
        status, out, _ = self.box.run(r, "wt", "list")
        self.assertIn("served", out)
        self.assertIn("uncommitted changes", out)

    def test_rm_refuses_changes_without_force_and_keeps_the_branch(self):
        self.new("t1")
        (self.worktrees / "t1" / "edit.txt").write_text("x")
        status, _, err = self.box.run(self.runner(), "wt", "rm", "t1")
        self.assertEqual(status, 1)
        self.assertIn("--force", err)
        status, out, err = self.box.run(self.runner(), "wt", "rm", "t1", "--force")
        self.assertEqual(status, 0, err)
        self.assertFalse((self.worktrees / "t1").exists())
        self.assertIn("t1", git(self.box.checkout, "branch", "--list", "t1"))

    def test_rm_refuses_the_served_worktree(self):
        self.new("t1")
        r = self.runner(ws0=self.worktrees, served="/home/penpot/penpot-worktrees/t1")
        status, _, err = self.box.run(r, "wt", "rm", "t1")
        self.assertEqual(status, 1)
        self.assertIn("serves t1", err)
        self.assertTrue((self.worktrees / "t1").is_dir())

    def test_removing_the_last_worktree_lets_older_git_read_the_repository(self):
        self.new("t1")
        self.new("t2")
        self.box.run(self.runner(), "wt", "rm", "t1")
        self.assertEqual(git(self.box.checkout, "config", "extensions.relativeWorktrees").strip(), "true")
        status, out, _ = self.box.run(self.runner(), "wt", "rm", "t2")
        self.assertIn("older than 2.48", out)
        r = subprocess.run(["git", "-C", str(self.box.checkout), "config", "extensions.relativeWorktrees"],
                           capture_output=True)
        self.assertNotEqual(r.returncode, 0)

    def test_list_repairs_a_worktree_made_in_the_container(self):
        self.new("t1")
        # What `git worktree add` from the container's ~/penpot writes: the checkout as `penpot`.
        made = self.worktrees / "c1"
        git(self.box.checkout, "worktree", "add", "-q", "--relative-paths", str(made), "-b", "c1")
        (made / ".git").write_text("gitdir: ../../elsewhere/.git/worktrees/c1\n")
        status, out, err = self.box.run(self.runner(), "wt", "list")
        self.assertEqual(status, 0, err)
        self.assertIn("repaired", out)
        self.assertEqual((made / ".git").read_text().strip(), "gitdir: ../../penpot/.git/worktrees/c1")
        self.assertEqual((made / ".pnpm-store").readlink(), Path("../.pnpm-store"))
        self.assertEqual(git(made, "branch", "--show-current").strip(), "c1")

    def test_rm_of_an_unknown_name(self):
        status, _, err = self.box.run(self.runner(), "wt", "rm", "nope")
        self.assertEqual(status, 1)
        self.assertIn("no worktree nope", err)


if __name__ == "__main__":
    unittest.main()
