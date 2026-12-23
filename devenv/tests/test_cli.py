import contextlib
import io
import shutil
import tempfile
import unittest
from pathlib import Path

from pdv import cli
from pdv.command import Command

FIXTURES = Path(__file__).parent / "fixtures" / "manage-sh"


def fake_commands():
    return [
        Command(("ws", "start"), "bring one workspace up", lambda ctx, a: 0,
                arguments=lambda p: p.add_argument("--services")),
        Command(("ws", "stop"), "stop a workspace", lambda ctx, a: 0),
        Command(("image", "pull"), "pull the image", lambda ctx, a: 0),
        Command(("debug", "secret"), "internal", lambda ctx, a: 0, hidden=True),
    ]


class CliTest(unittest.TestCase):
    def setUp(self):
        self._discover = cli.discover
        cli.discover = fake_commands
        self.checkout = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.checkout)
        (self.checkout / "docker" / "devenv").mkdir(parents=True)
        shutil.copy(FIXTURES / "defaults.env", self.checkout / "docker" / "devenv" / "defaults.env")
        self.env = {"PDV_CHECKOUT": str(self.checkout), "PDV_FOUND_BY": "env", "HOME": "/nonexistent"}

    def tearDown(self):
        cli.discover = self._discover

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        status = None
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                status = cli.main(list(argv), self.env)
            except SystemExit as e:
                status = e.code
        return status, out.getvalue(), err.getvalue()

    def test_no_arguments_and_help_print_the_same(self):
        bare, help_, flag = self.run_cli(), self.run_cli("help"), self.run_cli("--help")
        self.assertEqual(bare[0], 0)
        self.assertEqual(bare[1], help_[1])
        self.assertEqual(bare[1], flag[1])

    def test_help_lists_groups_and_hides_hidden_ones(self):
        _, out, _ = self.run_cli()
        self.assertIn("ws", out)
        self.assertIn("act on a workspace's container", out)
        self.assertNotIn("debug", out)

    def test_help_of_a_command(self):
        status, out, _ = self.run_cli("help", "ws", "start")
        self.assertEqual(status, 0)
        self.assertIn("--services", out)

    def test_a_group_alone_prints_its_help(self):
        status, out, _ = self.run_cli("ws")
        self.assertEqual(status, 0)
        self.assertIn("start", out)
        self.assertIn("stop", out)

    def test_a_mistyped_command_names_the_closest(self):
        status, _, err = self.run_cli("ws", "strat")
        self.assertEqual(status, 2)
        self.assertIn("did you mean 'start'", err)

    def test_a_mistyped_top_level_word_never_suggests_a_hidden_one(self):
        status, _, err = self.run_cli("debugg")
        self.assertEqual(status, 2)
        self.assertNotIn("debug'", err)

    def test_help_for_an_unknown_command_is_an_error(self):
        status, _, err = self.run_cli("help", "ws", "strat")
        self.assertEqual(status, 2)
        self.assertIn("did you mean 'start'", err)

    def test_a_mistyped_flag_names_the_closest(self):
        status, _, err = self.run_cli("ws", "start", "--sevices", "frontend")
        self.assertEqual(status, 2)
        self.assertIn("did you mean '--services'", err)

    def test_extra_arguments_are_refused(self):
        status, _, err = self.run_cli("ws", "stop", "now")
        self.assertEqual(status, 2)
        self.assertIn("unrecognized arguments: now", err)

    def test_hidden_commands_still_run(self):
        status, _, _ = self.run_cli("debug", "secret")
        self.assertEqual(status, 0)

    def test_without_the_launcher_there_is_no_checkout(self):
        del self.env["PDV_CHECKOUT"]
        status, _, err = self.run_cli("ws", "stop")
        self.assertEqual(status, 2)
        self.assertIn("launcher", err)

    def test_repo_reaching_pdv_means_the_launcher_was_skipped(self):
        status, _, err = self.run_cli("--repo", "/x", "ws", "stop")
        self.assertEqual(status, 2)
        self.assertIn("launcher", err)


class RealCommandsTest(unittest.TestCase):
    def test_every_module_declares_valid_commands(self):
        commands = cli.discover()
        self.assertTrue(commands)
        for cmd in commands:
            self.assertIsInstance(cmd, Command)
        cli.build_parser(commands)


if __name__ == "__main__":
    unittest.main()


class OldCheckoutTest(unittest.TestCase):
    def test_a_defaults_env_older_than_pdv_is_one_line(self):
        from .fake import Sandbox
        from .test_more_commands import running
        box = Sandbox(self)
        env_file = box.checkout / "docker" / "devenv" / "defaults.env"
        env_file.write_text("".join(line + "\n" for line in env_file.read_text().splitlines()
                                    if not line.startswith("OPENCODE_SERVICE_EXTERNAL_PORT=")))
        status, _, err = box.run(running(), "ws", "stop", "--ws", "1")
        self.assertEqual(status, 1)
        self.assertIn("has no OPENCODE_SERVICE_EXTERNAL_PORT", err)
        self.assertIn("older than pdv", err)
        self.assertNotIn("Traceback", err)
