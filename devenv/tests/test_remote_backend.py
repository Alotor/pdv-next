import unittest

from pdv.command import PdvError
from pdv import remote_backend

SAMPLE = """
        location /assets {
            proxy_pass http://127.0.0.1:6060/assets;
        }
        location /api/export {
            proxy_pass http://127.0.0.1:6061;
        }
        location /api {
            proxy_pass http://127.0.0.1:6060/api;
        }
        location /mcp/stream {
            proxy_pass http://127.0.0.1:4401/mcp;
        }
        location /ws/notifications {
            proxy_pass http://127.0.0.1:6060/ws/notifications;
        }
"""


class NormalizeUriTest(unittest.TestCase):
    def test_strips_slash(self):
        self.assertEqual(remote_backend.normalize_uri("https://hourly.penpot.dev/"),
                         "https://hourly.penpot.dev")

    def test_rejects_path(self):
        with self.assertRaises(PdvError):
            remote_backend.normalize_uri("https://hourly.penpot.dev/api")


class RewriteNginxTest(unittest.TestCase):
    def test_rewrites_backend_and_export_keeps_local_mcp(self):
        out = remote_backend.rewrite_nginx(SAMPLE, "https://hourly.penpot.dev")
        self.assertIn("proxy_pass https://hourly.penpot.dev/assets;", out)
        self.assertIn("proxy_pass https://hourly.penpot.dev/api;", out)
        self.assertIn("proxy_pass https://hourly.penpot.dev;", out)
        self.assertIn("proxy_pass https://hourly.penpot.dev/ws/notifications;", out)
        self.assertIn("proxy_set_header Host hourly.penpot.dev;", out)
        self.assertIn("proxy_ssl_server_name on;", out)
        self.assertIn("proxy_pass http://127.0.0.1:4401/mcp;", out)
        self.assertNotIn("127.0.0.1:6060", out)
        self.assertNotIn("127.0.0.1:6061", out)

    def test_no_targets(self):
        with self.assertRaises(PdvError):
            remote_backend.rewrite_nginx("location / { root /x; }\n", "https://hourly.penpot.dev")


if __name__ == "__main__":
    unittest.main()
