import importlib.machinery
import importlib.util
import tempfile
import unittest
from pathlib import Path

LAUNCHER = Path(__file__).resolve().parent.parent / "launcher"
_loader = importlib.machinery.SourceFileLoader("pdv_launcher", str(LAUNCHER))
_spec = importlib.util.spec_from_loader("pdv_launcher", _loader)
launcher = importlib.util.module_from_spec(_spec)
_loader.exec_module(launcher)


def make_checkout(path: Path, with_pdv=True) -> Path:
    (path / "docker" / "devenv").mkdir(parents=True)
    (path / ".git").mkdir()
    if with_pdv:
        (path / "devenv").mkdir()
        (path / "devenv" / "main.py").write_text("")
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

    def test_dot_pdv_finds_its_own_checkout_from_anywhere(self):
        link = self.ws0 / "pdv"
        link.symlink_to(LAUNCHER)
        (self.ws0 / "devenv" / "launcher").write_text("")
        self.write_config(self.ws1)
        found = launcher.find_checkout(None, self.env, str(self.outside), str(self.ws0 / "devenv" / "launcher"))
        self.assertEqual(found, (self.ws0, "launcher"))

    def test_the_current_directory_wins_over_dot_pdv(self):
        found = launcher.find_checkout(None, self.env, str(self.ws1), str(self.ws0 / "devenv" / "launcher"))
        self.assertEqual(found, (self.ws1, "cwd"))

    def test_an_installed_copy_has_no_checkout_of_its_own(self):
        installed = self.home / ".local" / "bin" / "pdv"
        installed.parent.mkdir(parents=True)
        installed.write_text("")
        self.assertIsNone(launcher.own_checkout(str(installed)))

    def write_config(self, repo):
        cfg = self.home / ".config" / "pdv"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "config.toml").write_text(f'[pdv]\nrepo = "{repo}"\n')


class MainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()

    def test_runs_the_checkouts_own_code(self):
        ws1 = make_checkout(self.tmp / "ws1")
        command, env = launcher.main(["ws", "start"], {"HOME": str(self.tmp)}, str(ws1), (3, 11, 0))
        self.assertEqual(command[1:], [str(ws1 / "devenv" / "main.py"), "ws", "start"])
        self.assertEqual((env["PDV_CHECKOUT"], env["PDV_FOUND_BY"]), (str(ws1), "cwd"))

    def test_pdv_devenv_dir_overrides_the_code(self):
        ws1 = make_checkout(self.tmp / "ws1", with_pdv=False)
        code = self.tmp / "code"
        code.mkdir()
        (code / "main.py").write_text("")
        command, _ = launcher.main([], {"HOME": str(self.tmp), "PDV_DEVENV_DIR": str(code)}, str(ws1), (3, 12, 1))
        self.assertEqual(command[1], str(code / "main.py"))

    def test_a_checkout_without_pdv_names_manage_sh(self):
        old = make_checkout(self.tmp / "old", with_pdv=False)
        with self.assertRaises(launcher.LauncherError) as e:
            launcher.main([], {"HOME": str(self.tmp)}, str(old), (3, 11, 0))
        self.assertIn("manage.sh", str(e.exception))

    def test_old_python_gets_one_line_naming_the_version(self):
        with self.assertRaises(launcher.LauncherError) as e:
            launcher.main([], {}, str(self.tmp), (3, 10, 12))
        message = str(e.exception)
        self.assertIn("3.11", message)
        self.assertIn("3.10.12", message)
        self.assertNotIn("\n", message)
        self.assertEqual(e.exception.status, 1)


if __name__ == "__main__":
    unittest.main()
