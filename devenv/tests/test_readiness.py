import unittest

from pdv import readiness
from pdv.runner import Result


class StorybookBuildsTest(unittest.TestCase):
    """After its first compile, the frontend's server compiles :storybook and logs it in its window."""

    def setUp(self):
        import shutil
        import tempfile
        from pathlib import Path
        from pdv import devenv_dir
        self.source = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.source)
        devenv_dir.logs_dir(self.source).mkdir(parents=True)
        self.log = lambda name, text: devenv_dir.log_file(self.source, name).write_text(text)
        self.log("storybook", "[2026-12-21T10:30:00+0000] [:storybook] Build failure: File: /x.cljs:20:1\n"
                              "[2026-12-21T10:30:00+0000] \n")

    def build(self):
        return readiness._storybook_builds(None, "frontend storybook", self.source)["storybook"]

    def test_a_later_compile_on_the_server_clears_the_failure(self):
        self.log("frontend", "[2026-12-21T10:29:00+0000] [1] [:main] Build completed. (1 files)\n"
                             "[2026-12-21T10:31:00+0000] [1] [:storybook] Build completed. (585 files)\n")
        self.assertEqual(self.build().status, "ok")

    def test_an_earlier_compile_on_the_server_does_not(self):
        self.log("frontend", "[2026-12-21T10:29:00+0000] [1] [:storybook] Build completed. (585 files)\n")
        self.assertEqual(self.build().status, "failed")

    def test_a_later_failure_on_the_server_is_reported(self):
        self.log("storybook", "[2026-12-21T10:30:00+0000] [:storybook] Build completed. (on the app's server)\n")
        self.log("frontend", "[2026-12-21T10:31:00+0000] [1] [:storybook] Build failure:\n"
                             "[2026-12-21T10:31:00+0000] [1]  File: /x.cljs:3:1\n"
                             "[2026-12-21T10:31:00+0000] [1] Unexpected EOF\n")
        self.assertEqual(self.build().error, "File: /x.cljs:3:1 Unexpected EOF")


class LastShadowBuildsTest(unittest.TestCase):
    def test_lines_prefixed_by_concurrently(self):
        text = ("[1] [:main] Build completed. (1293 files, 5 compiled, 0 warnings, 24.01s)\r\n"
                "[1] [:worker] Build failure:\n"
                "[1] The required namespace does not exist\n"
                "[1] [:worker] Compiling ...\n")
        builds = readiness.last_shadow_builds(text)
        self.assertEqual(builds["main"].status, "ok")
        self.assertEqual(builds["worker"].status, "failed")
        self.assertIn("required namespace", builds["worker"].error)
        self.assertNotIn("Compiling", builds["worker"].error)

    def test_completed_main_and_worker(self):
        text = (
            "[:main] Build completed. (100 files, 1 compiled, 0 warnings, 1.2s)\n"
            "[:worker] Build completed. (90 files, 1 compiled, 0 warnings, 1.1s)\n"
        )
        builds = readiness.last_shadow_builds(text)
        self.assertEqual(builds["main"].status, "ok")
        self.assertEqual(builds["worker"].status, "ok")

    def test_failure_keeps_error_lines(self):
        text = (
            "[:main] Build completed. (100 files, 0 warnings, 1.0s)\n"
            "[:worker] Build completed. (90 files, 0 warnings, 1.0s)\n"
            "[:main] Build failure:\n"
            "app/main/ui/workspace.cljs:120 Unable to resolve symbol\n"
            "more detail\n"
        )
        builds = readiness.last_shadow_builds(text)
        self.assertEqual(builds["main"].status, "failed")
        self.assertIn("workspace.cljs:120", builds["main"].error or "")
        self.assertEqual(builds["worker"].status, "ok")

    def test_a_real_shadow_failure_as_it_logs_it(self):
        # As shadow-cljs printed it on ws5 (2026-12-21): a colon, then the error block.
        text = ("[1] [:main] Build failure:\n"
                "[1] ------ ERROR -------\n"
                "[1]  File: /home/penpot/penpot/frontend/src/app/main/constants.cljs:376:1\n")
        self.assertEqual(readiness.last_shadow_builds(text)["main"].status, "failed")

    def test_a_real_failure_keeps_the_file_and_the_message(self):
        # shadow-cljs's error block under concurrently: rulers and a source excerpt frame
        # the file and the message, and another process's line can fall in between.
        text = ("[1] [:main] Build failure:\n"
                "[1] ------ ERROR -------------------------------------------------------------------\n"
                "[1]  File: /home/penpot/penpot/frontend/src/app/main.cljs:3:1\n"
                "[0] [10:21:31] watch: assets (~)\n"
                "[1] --------------------------------------------------------------------------------\n"
                "[1]    1 | (ns app.main\n"
                "[1]    3 | (foo)\n"
                "[1] -------^------------------------------------------------------------------------\n"
                "[1] Use of undeclared Var app.main/foo\n"
                "[1] --------------------------------------------------------------------------------\n"
                "[1]\n"
                "[1] [:main] Compiling ...\n")
        self.assertEqual(readiness.last_shadow_builds(text)["main"].error,
                         "File: /home/penpot/penpot/frontend/src/app/main.cljs:3:1 "
                         "Use of undeclared Var app.main/foo")

    def test_the_old_period_form_still_counts(self):
        self.assertEqual(readiness.last_shadow_builds("[:main] Build failure.\nboom\n")["main"].status, "failed")

    def test_later_completed_clears_failure(self):
        text = (
            "[:main] Build failure:\n"
            "boom\n"
            "[:main] Build completed. (1 files, 0 warnings, 0.1s)\n"
        )
        builds = readiness.last_shadow_builds(text)
        self.assertEqual(builds["main"].status, "ok")
        self.assertIsNone(builds["main"].error)


if __name__ == "__main__":
    unittest.main()


class ProbedUrlTest(unittest.TestCase):
    """The probes run inside the container, so they ask for its own ports, whatever the slot."""

    def curled(self, name):
        urls = []

        class Shell:
            def exec(self, *command, env=(), capture=False):
                urls.append(command[-1])
                return Result(7)

        readiness.probe(name, Shell(), "window")
        return urls

    def test_storybook_and_mcp_are_probed_on_the_containers_ports(self):
        self.assertEqual(self.curled("storybook"), ["http://127.0.0.1:3451"])
        self.assertEqual(self.curled("mcp"), ["http://127.0.0.1:4401/mcp"])

    def test_the_browser_is_probed_on_chromes_own_port_whatever_the_slot(self):
        self.assertEqual(self.curled("browser"), ["http://127.0.0.1:9222/json/version"])
