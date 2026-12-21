import unittest

from pdv import readiness
from pdv.runner import Result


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
