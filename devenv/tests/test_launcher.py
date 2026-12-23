import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import shutil
import tempfile
import unittest
from pathlib import Path

DEVENV = Path(__file__).resolve().parent.parent
LAUNCHER = DEVENV / "launcher"
_loader = importlib.machinery.SourceFileLoader("pdv_launcher", str(LAUNCHER))
_spec = importlib.util.spec_from_loader("pdv_launcher", _loader)
launcher = importlib.util.module_from_spec(_spec)
_loader.exec_module(launcher)


def make_checkout(path: Path) -> Path:
    """A Penpot checkout as pdv sees one: no devenv/ of its own."""
    (path / "docker" / "devenv").mkdir(parents=True)
    (path / ".git").mkdir()
    return path


def make_code(path: Path) -> Path:
    """A pdv code folder: a launcher with main.py beside it."""
    path.mkdir(parents=True)
    (path / "launcher").write_text("")
    (path / "main.py").write_text("")
    return path


class SplitRepoTest(unittest.TestCase):
    def test_takes_repo_out(self):
        self.assertEqual(launcher.split_repo(["--repo", "/a", "ws", "start"]), ("/a", ["ws", "start"]))
        self.assertEqual(launcher.split_repo(["ws", "--repo=/a", "stop"]), ("/a", ["ws", "stop"]))

    def test_leaves_what_follows_double_dash(self):
        self.assertEqual(launcher.split_repo(["ws", "exec", "--", "x", "--repo", "/a"]),
                         (None, ["ws", "exec", "--", "x", "--repo", "/a"]))

    def test_repo_without_a_path_is_a_usage_error(self):
        for argv in (["--repo"], ["--repo="]):
            with self.subTest(argv=argv), self.assertRaises(launcher.LauncherError) as e:
                launcher.split_repo(argv)
            self.assertEqual(e.exception.status, 2)


class FindCheckoutTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.ws0 = make_checkout(self.tmp / "penpot")
        self.ws1 = make_checkout(self.tmp / "workspaces" / "ws1")
        self.outside = self.tmp / "elsewhere"
        self.outside.mkdir()
        self.home = self.tmp / "home"
        self.env = {"HOME": str(self.home)}

    def find(self, repo=None, env=None, cwd=None):
        return launcher.find_checkout(repo, {**self.env, **(env or {})}, str(cwd or self.outside))

    def test_order_is_flag_env_cwd_config(self):
        self.write_config(self.ws1)
        self.assertEqual(self.find(repo=str(self.ws0), env={"PENPOT_REPO": str(self.ws1)}, cwd=self.ws1),
                         (self.ws0, "repo-flag"))
        self.assertEqual(self.find(env={"PENPOT_REPO": str(self.ws0)}, cwd=self.ws1), (self.ws0, "env"))
        self.assertEqual(self.find(cwd=self.ws1), (self.ws1, "cwd"))
        self.assertEqual(self.find(), (self.ws1, "config"))

    def test_a_subdirectory_finds_its_checkout(self):
        sub = self.ws0 / "frontend" / "src"
        sub.mkdir(parents=True)
        self.assertEqual(self.find(cwd=sub), (self.ws0, "cwd"))
        self.assertEqual(self.find(repo=str(sub)), (self.ws0, "repo-flag"))

    def test_a_workspace_copy_is_its_own_checkout(self):
        sub = self.ws1 / "backend"
        sub.mkdir()
        self.assertEqual(self.find(cwd=sub), (self.ws1, "cwd"))

    def test_a_repository_that_is_not_penpot_stops_the_walk(self):
        other = self.ws0 / "tmp" / "other-project"
        (other / ".git").mkdir(parents=True)
        self.write_config(self.ws1)
        self.assertEqual(self.find(cwd=other), (self.ws1, "config"))

    def test_nothing_found(self):
        with self.assertRaises(launcher.LauncherError) as e:
            self.find()
        self.assertIn("no Penpot checkout found", str(e.exception))

    def test_inside_the_container_the_mounted_checkout_comes_after_cwd(self):
        old = launcher.CONTAINER_PENPOT
        launcher.CONTAINER_PENPOT = str(self.ws0)
        try:
            self.assertEqual(self.find(env={"PDV_IN_CONTAINER": "1"}), (self.ws0, "container"))
            self.assertEqual(self.find(env={"PDV_IN_CONTAINER": "1"}, cwd=self.ws1), (self.ws1, "cwd"))
            with self.assertRaises(launcher.LauncherError):
                self.find(env={"PDV_IN_CONTAINER": "0"})
        finally:
            launcher.CONTAINER_PENPOT = old

    def test_a_bad_repo_flag_is_a_usage_error(self):
        with self.assertRaises(launcher.LauncherError) as e:
            self.find(repo=str(self.outside))
        self.assertEqual(e.exception.status, 2)

    def test_xdg_config_home_is_honoured(self):
        cfg = self.tmp / "xdg" / "pdv"
        cfg.mkdir(parents=True)
        (cfg / "config.toml").write_text(f'[pdv]\nrepo = "{self.ws0}"\n')
        self.assertEqual(self.find(env={"XDG_CONFIG_HOME": str(self.tmp / "xdg")}), (self.ws0, "config"))

    def test_a_broken_config_file_is_named(self):
        cfg = self.home / ".config" / "pdv"
        cfg.mkdir(parents=True)
        (cfg / "config.toml").write_text("[pdv\n")
        with self.assertRaises(launcher.LauncherError) as e:
            self.find()
        self.assertIn("config.toml", str(e.exception))

    def write_config(self, repo):
        cfg = self.home / ".config" / "pdv"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "config.toml").write_text(f'[pdv]\nrepo = "{repo}"\n')


class MainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.code = make_code(self.tmp / "pdv-repo" / "devenv")
        self.ws1 = make_checkout(self.tmp / "ws1")

    def main(self, env=None, launcher_path=None, version=(3, 11, 0)):
        return launcher.main(["ws", "start"], {"HOME": str(self.tmp), **(env or {})}, str(self.ws1),
                             version, str(launcher_path or self.code / "launcher"))

    def test_runs_the_code_beside_the_launcher_on_any_checkout(self):
        command, env = self.main()
        self.assertEqual(command[1:], [str(self.code / "main.py"), "ws", "start"])
        self.assertEqual((env["PDV_CHECKOUT"], env["PDV_FOUND_BY"]), (str(self.ws1), "cwd"))

    def test_no_checkout_is_handed_on_for_the_command_to_judge(self):
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        command, env = launcher.main(["status"], {"HOME": str(self.tmp), "PDV_CHECKOUT": "/stale"},
                                     str(elsewhere), (3, 11, 0), str(self.code / "launcher"))
        self.assertEqual(command[1:], [str(self.code / "main.py"), "status"])
        self.assertNotIn("PDV_CHECKOUT", env)
        self.assertIn("no Penpot checkout found", env["PDV_NO_CHECKOUT"])
        _, env = self.main(env={"PDV_NO_CHECKOUT": "old"})
        self.assertNotIn("PDV_NO_CHECKOUT", env)

    def test_a_link_to_the_launcher_runs_the_code_it_points_to(self):
        link = self.tmp / "bin" / "pdv"
        link.parent.mkdir()
        link.symlink_to(self.code / "launcher")
        command, _ = self.main(launcher_path=link)
        self.assertEqual(command[1], str(self.code / "main.py"))

    def test_pdv_devenv_dir_overrides_the_code(self):
        other = make_code(self.tmp / "other")
        command, _ = self.main(env={"PDV_DEVENV_DIR": str(other)})
        self.assertEqual(command[1], str(other / "main.py"))

    def test_a_copied_launcher_names_the_install_script(self):
        copy = self.tmp / "bin" / "pdv"
        copy.parent.mkdir()
        copy.write_text("")
        with self.assertRaises(launcher.LauncherError) as e:
            self.main(launcher_path=copy)
        self.assertIn("devenv/install", str(e.exception))

    def test_old_python_gets_one_line_naming_the_version(self):
        with self.assertRaises(launcher.LauncherError) as e:
            self.main(version=(3, 10, 12))
        message = str(e.exception)
        self.assertIn("3.11", message)
        self.assertIn("3.10.12", message)
        self.assertNotIn("\n", message)
        self.assertEqual(e.exception.status, 1)


class InstallTest(unittest.TestCase):
    def test_installs_a_link_that_runs_pdv_on_a_checkout_without_devenv(self):
        tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, tmp)
        checkout = make_checkout(tmp / "penpot")
        env = {"HOME": str(tmp), "PATH": os.environ["PATH"], "PDV_BIN_DIR": str(tmp / "bin")}
        subprocess.run([str(DEVENV / "install")], env=env, check=True, capture_output=True)
        installed = tmp / "bin" / "pdv"
        self.assertTrue(installed.is_symlink())
        self.assertEqual(installed.resolve(), LAUNCHER)
        r = subprocess.run([sys.executable, str(installed), "--repo", str(checkout), "help"],
                           env=env, capture_output=True, text=True, cwd=tmp)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("pdv", r.stdout)


if __name__ == "__main__":
    unittest.main()
