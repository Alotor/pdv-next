import unittest

from pdv.command import PdvError
from pdv import services


class ParseTest(unittest.TestCase):
    def test_empty_list(self):
        self.assertEqual(services.parse(""), ([], False))

    def test_order_and_dedupe(self):
        self.assertEqual(services.parse("backend, frontend, backend"),
                         (["backend", "frontend"], False))

    def test_unknown_names(self):
        with self.assertRaises(PdvError) as cm:
            services.parse("frontend,nope")
        self.assertEqual(cm.exception.status, 2)
        self.assertIn("nope", str(cm.exception))
        self.assertIn("frontend", str(cm.exception))

    def test_backend_remote_flag(self):
        self.assertEqual(services.parse("frontend,backend:remote"),
                         (["frontend"], True))

    def test_unknown_mode(self):
        with self.assertRaises(PdvError) as cm:
            services.parse("frontend:static")
        self.assertIn("frontend:static", str(cm.exception))

    def test_agentic_appends_mcp_and_serena(self):
        self.assertEqual(services.with_agentic(["frontend"], True),
                         ["frontend", "mcp", "serena"])
        self.assertEqual(services.with_agentic(["mcp"], True), ["mcp", "serena"])
        self.assertEqual(services.with_agentic(["frontend"], False), ["frontend"])

    def test_extra_registry_names(self):
        names, remote = services.parse(
            "media-processor,wasm,plugins,frontend-tests")
        self.assertEqual(names,
                         ["media-processor", "wasm", "plugins", "frontend-tests"])
        self.assertFalse(remote)
        for name in names:
            self.assertIn(name, services.KNOWN)
            self.assertIn(name, services.SERVICE_TO_WINDOW)
            self.assertIn(name, services.START_LINES)

    def test_frontend_stop_includes_frontend_tests(self):
        self.assertEqual(services.DEPENDENTS["frontend"],
                         ("storybook", "frontend-tests"))

    def test_with_needs_puts_frontend_first(self):
        self.assertEqual(services.with_needs(["storybook"]),
                         ["frontend", "storybook"])
        self.assertEqual(services.with_needs(["frontend-tests", "storybook"]),
                         ["frontend", "frontend-tests", "storybook"])
        self.assertEqual(services.with_needs(["frontend", "storybook"]),
                         ["frontend", "storybook"])

    def test_bundled_start_script_exists(self):
        self.assertTrue(services.BUNDLED_START.is_file(), services.BUNDLED_START)


if __name__ == "__main__":
    unittest.main()
