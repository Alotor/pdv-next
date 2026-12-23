"""The browser service's scripts (item 4E.2, D75): browser-start with a stand-in Chrome, Caddy
and sudo; browser-forward with a real socket."""

import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

from pdv import recipes

CHROME = """#!/usr/bin/env bash
if [ "$1" = --version ]; then echo "Chrome for Testing 151"; exit 0; fi
printf '%s\\n' "$@" > "$CALLS/chrome"
"""
LOG = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$CALLS/$(basename "$0")"
"""
SUDO = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$CALLS/sudo"
if [ "$2" = caddy ]; then cp "$5" "$CALLS/Caddyfile.loaded"; fi
"""
CADDYFILE = "{\n\tauto_https off\n}\n\nlocalhost:3449 {\n\treverse_proxy localhost:4449\n}\n"


@unittest.skipUnless(shutil.which("bash") and shutil.which("openssl"), "needs bash and openssl")
class BrowserStartTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="pdv-browser-"))
        self.addCleanup(shutil.rmtree, self.root)
        recipes.install(self.root)
        self.calls = self.root / "calls"
        self.calls.mkdir()
        stubs = self.root / "stubs"
        stubs.mkdir()
        for name, text in (("sudo", SUDO), ("pgrep", "#!/bin/sh\nexit 1\n")):
            (stubs / name).write_text(text)
            (stubs / name).chmod(0o755)
        self.stubs = stubs
        self.cache = self.root / "cache"
        for build in ("chromium-1200", "chromium-1234"):
            exe = self.cache / build / "chrome-linux64" / "chrome"
            exe.parent.mkdir(parents=True)
            exe.write_text(CHROME)
            exe.chmod(0o755)
        self.cert = self.root / "cert.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=localhost",
                        "-keyout", str(self.root / "key.pem"), "-out", str(self.cert), "-days", "1"],
                       check=True, capture_output=True)
        self.caddyfile = self.root / "Caddyfile"
        self.caddyfile.write_text(CADDYFILE)
        self.profile = self.root / "profile"

    def start(self, **env):
        base = {k: v for k, v in os.environ.items() if not k.startswith(("PDV_", "PENPOT_"))}
        base.update({"PATH": f"{self.stubs}:{os.environ['PATH']}", "CALLS": str(self.calls), "HOME": str(self.root),
                     "PDV_BROWSER_CACHE": str(self.cache), "PDV_BROWSER_CERT": str(self.cert),
                     "PDV_BROWSER_CADDYFILE": str(self.caddyfile), "PDV_BROWSER_PROFILE": str(self.profile)})
        base.update(env)
        r = subprocess.run([str(self.root / ".devenv" / "bin" / "browser-start")], env=base,
                           capture_output=True, text=True, timeout=30)
        return r, (self.calls / "chrome").read_text().splitlines() if (self.calls / "chrome").exists() else None

    def test_the_newest_chrome_starts_headless_with_the_spikes_flags(self):
        r, argv = self.start()
        self.assertEqual(r.returncode, 0, r.stderr)
        for flag in ("--headless=new", "--remote-debugging-port=9222", f"--user-data-dir={self.profile}",
                     "--disable-dev-shm-usage", "--window-size=1440,900", "--no-first-run"):
            self.assertIn(flag, argv)
        self.assertEqual(argv[-1], "about:blank")
        self.assertIn("Chrome for Testing 151", r.stdout)

    def test_it_trusts_the_certificates_key_and_only_that(self):
        key = subprocess.run(f"openssl x509 -in {self.cert} -pubkey -noout | openssl pkey -pubin -outform der"
                             " | openssl dgst -sha256 -binary | base64", shell=True, capture_output=True,
                             text=True).stdout.strip()
        _, argv = self.start()
        self.assertIn(f"--ignore-certificate-errors-spki-list={key}", argv)
        self.assertNotIn("--ignore-certificate-errors", argv)

    def test_a_certificate_it_cannot_read_leaves_the_flag_out_and_says_so(self):
        r, argv = self.start(PDV_BROWSER_CERT=str(self.root / "missing.pem"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse([a for a in argv if "spki" in a])
        self.assertIn("certificate warning", r.stderr)

    def test_caddy_also_serves_the_public_port_of_a_wsN(self):
        r, _ = self.start(PENPOT_PUBLIC_URI="https://localhost:53449")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("localhost:3449, localhost:53449 {", (self.calls / "Caddyfile.loaded").read_text())
        self.assertIn("-n caddy reload --config", (self.calls / "sudo").read_text())
        self.assertEqual(self.caddyfile.read_text(), CADDYFILE)

    def test_ws0_leaves_caddy_alone(self):
        self.start(PENPOT_PUBLIC_URI="https://localhost:3449")
        self.assertFalse((self.calls / "sudo").exists())

    def test_a_stale_lock_from_another_container_is_removed(self):
        self.profile.mkdir()
        (self.profile / "SingletonLock").symlink_to("other-host-123")
        self.start()
        self.assertFalse(os.path.lexists(self.profile / "SingletonLock"))

    def test_no_chrome_is_an_error_that_names_the_folder(self):
        shutil.rmtree(self.cache)
        r, argv = self.start()
        self.assertEqual(r.returncode, 1)
        self.assertIsNone(argv)
        self.assertIn("no Chrome for Testing", r.stderr)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class BrowserForwardTest(unittest.TestCase):
    def test_it_carries_bytes_both_ways(self):
        target = socket.socket()
        target.bind(("127.0.0.1", 0))
        target.listen()
        self.addCleanup(target.close)

        def echo():
            conn, _ = target.accept()
            with conn:
                conn.sendall(conn.recv(1024).upper())
        threading.Thread(target=echo, daemon=True).start()

        listen = free_port()
        script = recipes.SCRIPTS / "browser-forward"
        proc = subprocess.Popen(["python3", str(script), str(listen), str(target.getsockname()[1])])
        self.addCleanup(proc.wait)
        self.addCleanup(proc.terminate)
        for _ in range(50):
            try:
                client = socket.create_connection(("127.0.0.1", listen), timeout=2)
                break
            except OSError:
                time.sleep(0.1)
        with client:
            client.sendall(b"get /json/version")
            self.assertEqual(client.recv(1024), b"GET /JSON/VERSION")

    def test_bad_arguments_are_refused(self):
        r = subprocess.run(["python3", str(recipes.SCRIPTS / "browser-forward"), "x"], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("usage", r.stderr)


if __name__ == "__main__":
    unittest.main()


class ScreenshotCommandTest(unittest.TestCase):
    def setUp(self):
        from .fake import Sandbox
        self.box = Sandbox(self)
        self.ws1 = self.box.copy(1)

    def runner(self, windows):
        from .test_svc_start_stop import base_runner, windows_text
        r = base_runner(windows=windows_text(*windows))
        return r.on(lambda a: any("browser-screenshot" in part for part in a),
                    stdout='{"path": "x", "url": "https://localhost:13449/", "title": "Penpot"}\n')

    def shots(self, r):
        return [a for a in r.argvs() if any("browser-screenshot" in part for part in a)]

    def test_with_the_service_down_it_names_the_command_that_starts_it(self):
        r = self.runner([(0, "backend", 1)])
        status, _, err = self.box.run(r, "svc", "browser", "screenshot", "--ws", "1")
        self.assertEqual(status, 1)
        self.assertIn("the browser service is stopped; `pdv svc ensure browser --ws 1` starts it", err)
        self.assertEqual(self.shots(r), [])

    def test_a_path_opens_on_the_public_uri_and_the_png_lands_in_the_checkout(self):
        r = self.runner([(0, "browser", 1)])
        status, out, err = self.box.run(r, "svc", "browser", "screenshot", "--ws", "1", "/#/dashboard", "--full-page")
        self.assertEqual(status, 0, err)
        [shot] = self.shots(r)
        script = shot.index("/home/penpot/penpot/.devenv/bin/browser-screenshot")
        inside, url, full = shot[script + 1:]
        self.assertRegex(inside, r"^/home/penpot/penpot/\.devenv/screenshots/\d{8}-\d{6}\.png$")
        self.assertEqual(url, "https://localhost:13449/#/dashboard")
        self.assertEqual(full, "--full-page")
        self.assertIn("-u", shot)
        first = out.splitlines()[0]
        self.assertEqual(first, str(self.ws1 / ".devenv/screenshots" / Path(inside).name))
        self.assertIn("(Penpot)", out)

    def test_without_a_url_it_takes_the_first_tab(self):
        r = self.runner([(0, "browser", 1)])
        status, _, err = self.box.run(r, "svc", "browser", "screenshot", "--ws", "1", "--json")
        self.assertEqual(status, 0, err)
        [shot] = self.shots(r)
        self.assertTrue(shot[-1].endswith(".png"))
