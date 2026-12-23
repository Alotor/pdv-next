"""`pdv browser` and pdv/browse.py: browse in the container, the workspace's Chrome (D72, D73)."""

import unittest
from unittest import mock

from pdv import browse
from pdv.runner import Result

from .fake import FakeRunner, Sandbox, starts

STATE = starts("docker", "inspect", "-f", "{{.State.Status}}")
CONTAINER = "penpot-devenv-ws1-main"
KEY = "7eAn8ng/rlQHU19vmMcROSnVTXKZjJA2oyvwgRMT5dk="
CHROME = "/usr/bin/google-chrome"


def script(argv):
    """The bash script of a `docker exec -u penpot <container> bash -lc SCRIPT` call, or ''."""
    if argv[:2] == ["docker", "exec"] and argv[-3:-1] == ["bash", "-lc"]:
        return argv[-1]
    return ""


def in_script(*words):
    return lambda argv: all(w in script(argv) for w in words)


class Container:
    """A fake workspace container: browse's state and the answers docker gives about it."""

    def __init__(self, state="running", published=True, version=browse.VERSION, clients="",
                 paired=False, mount=None, key=KEY):
        self.version = version
        self.r = (FakeRunner()
                  .on(STATE, Result(0, f"{state}\n") if state else Result(1))
                  .on(starts("docker", "port"), stdout="127.0.0.1:19991\n" if published else "")
                  .on(lambda a: a[:3] == ["docker", "inspect", "-f"] and "Mounts" in a[3],
                      stdout=f"/home/penpot/.config/opencode\t{mount}\n" if mount else "")
                  .on(in_script("curl", browse.INSTALL_URL), self.install)
                  .on(in_script("--version"), lambda a: Result(0, f"{self.version}\n") if self.version
                      else Result(127))
                  .on(in_script("command -v"), stdout=clients)
                  .on(in_script("pair --list"),
                      stdout="chrome-dusk  Chrome on dusk\n" if paired
                      else "No paired browsers. Run `browse pair` for a code.\n")
                  .on(in_script("openssl"), stdout=f"{key}\n" if key else "", returncode=0 if key else 1))

    def install(self, argv):
        self.version = browse.VERSION
        return Result(0, "installed\n")

    def scripts(self):
        return [script(a) for a in self.r.argvs() if script(a)]


class FakePair:
    """`browse pair`'s process: prints a code, then whether the browser paired."""

    def __init__(self, paired=True):
        self.lines = ["Pairing code: AB12-CD34\n", "Open the Extensions menu...\n",
                      "Waiting up to 120s for that browser.\n"]
        if paired:
            self.lines.append("✓ Paired Chrome on dusk.\n")
        self.returncode = 0 if paired else 1
        self.stdout = iter(self.lines)
        self.argv = None

    def __call__(self, argv):
        self.argv = argv
        return self

    def wait(self):
        return self.returncode

    def poll(self):
        return self.returncode

    def kill(self):
        pass


class BrowserTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)
        self.folder = browse.folder(self.box.workspaces, "ws1")
        self.launched = []
        self.pair = FakePair()
        patches = [
            mock.patch.object(browse, "launch", self.launched.append),
            mock.patch.object(browse, "find_chrome", lambda explicit=None: explicit or CHROME),
            mock.patch.object(browse, "start_process", self.pair),
            mock.patch.object(browse, "wait_for_extension", self.add_extension),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.extension_added = True

    def add_extension(self, path, *args, **kwargs):
        if self.extension_added:
            (path / "Default" / "Extensions" / browse.EXTENSION_ID).mkdir(parents=True)
        return self.extension_added

    def run_browser(self, container, *argv):
        return self.box.run(container.r, "browser", "--ws", "1", *argv, env={"PDV_IN_CONTAINER": "0"})

    def urls(self):
        return [argv[-1] for argv in self.launched]

    def test_a_workspace_that_is_down_is_refused(self):
        status, _, err = self.run_browser(Container(state="exited"))
        self.assertEqual(status, 1)
        self.assertIn("pdv ws start --ws 1", err)
        self.assertFalse(self.launched)

    def test_a_container_without_the_relay_port_is_told_to_recreate(self):
        status, _, err = self.run_browser(Container(published=False))
        self.assertEqual(status, 1)
        self.assertIn("19991", err)
        self.assertIn("--recreate", err)
        self.assertFalse(self.launched)

    def test_inside_the_container_it_is_refused(self):
        status, _, err = self.box.run(Container().r, "browser", env={"PDV_IN_CONTAINER": "1"})
        self.assertEqual(status, 2)
        self.assertIn("on the host", err)

    def test_the_first_run_installs_adds_the_extension_pairs_and_opens_penpot(self):
        c = Container(version=None)
        status, out, err = self.run_browser(c)
        self.assertEqual(status, 0, err)
        install = [s for s in c.scripts() if "curl" in s]
        self.assertEqual(len(install), 1)
        self.assertIn(f"--version {browse.VERSION} --no-setup --no-modify-path", install[0])
        self.assertTrue(any("set hostname 0.0.0.0" in s for s in c.scripts()))
        self.assertTrue(any("update --mode off" in s for s in c.scripts()))
        self.assertEqual(self.urls(), [
            browse.STORE_URL,
            f"chrome-extension://{browse.EXTENSION_ID}/welcome.html#code=AB12-CD34&port=19991",
            "https://localhost:13449"])
        for argv in self.launched:
            self.assertEqual(argv[0], CHROME)
            self.assertIn(f"--user-data-dir={self.folder}", argv)
            self.assertIn(f"--ignore-certificate-errors-spki-list={KEY}", argv)
        self.assertEqual(self.pair.argv, ["docker", "exec", "-u", "penpot", CONTAINER, browse.BIN, "pair",
                                          "--wait-seconds", str(browse.PAIR_WAIT)])
        self.assertIn("Add to Chrome", out)
        self.assertIn("paired", out)

    def test_a_later_run_only_opens_penpot(self):
        (self.folder / "Default" / "Extensions" / browse.EXTENSION_ID).mkdir(parents=True)
        c = Container(paired=True)
        status, _, err = self.run_browser(c)
        self.assertEqual(status, 0, err)
        self.assertEqual(self.urls(), ["https://localhost:13449"])
        self.assertFalse([s for s in c.scripts() if "curl" in s])
        self.assertIsNone(self.pair.argv)

    def test_another_version_is_replaced(self):
        c = Container(version="0.4.0", paired=True)
        (self.folder / "Default" / "Extensions" / browse.EXTENSION_ID).mkdir(parents=True)
        status, out, err = self.run_browser(c)
        self.assertEqual(status, 0, err)
        self.assertIn("it has 0.4.0", out)
        self.assertEqual(len([s for s in c.scripts() if "curl" in s]), 1)

    def test_an_extension_never_added_stops_after_the_store_page(self):
        self.extension_added = False
        status, _, err = self.run_browser(Container())
        self.assertEqual(status, 1)
        self.assertIn("pdv browser --ws 1", err)
        self.assertEqual(self.urls(), [browse.STORE_URL])

    def test_a_pairing_that_does_not_happen_fails(self):
        self.pair = FakePair(paired=False)
        with mock.patch.object(browse, "start_process", self.pair):
            status, _, err = self.run_browser(Container())
        self.assertEqual(status, 1)
        self.assertIn("did not pair", err)
        self.assertNotIn("https://localhost:13449", self.urls())

    def test_without_the_certificate_key_the_flag_is_left_out(self):
        (self.folder / "Default" / "Extensions" / browse.EXTENSION_ID).mkdir(parents=True)
        status, out, err = self.run_browser(Container(paired=True, key=None))
        self.assertEqual(status, 0, err)
        self.assertFalse([a for argv in self.launched for a in argv if "spki" in a])
        self.assertIn("certificate warning", out)

    def test_the_agents_in_the_container_get_browse(self):
        (self.folder / "Default" / "Extensions" / browse.EXTENSION_ID).mkdir(parents=True)
        c = Container(paired=True, clients="claude\ncodex\n")
        status, out, err = self.run_browser(c)
        self.assertEqual(status, 0, err)
        [add] = [s for s in c.scripts() if " install -a " in s]
        self.assertIn("install -a claude codex --no-open --no-wait --no-modify-path", add)
        self.assertIn("claude, codex", out)

    def test_an_opencode_folder_from_the_host_is_left_alone(self):
        (self.folder / "Default" / "Extensions" / browse.EXTENSION_ID).mkdir(parents=True)
        c = Container(paired=True, clients="opencode\nclaude\n", mount="/home/dev/.config/opencode")
        status, out, err = self.run_browser(c)
        self.assertEqual(status, 0, err)
        [add] = [s for s in c.scripts() if " install -a " in s]
        self.assertIn("install -a claude ", add)
        self.assertNotIn("opencode", add)
        self.assertIn("/home/dev/.config/opencode", out)
        self.assertIn('"browse"', out)

    def test_no_agent_in_the_container_is_said(self):
        (self.folder / "Default" / "Extensions" / browse.EXTENSION_ID).mkdir(parents=True)
        c = Container(paired=True)
        _, out, _ = self.run_browser(c)
        self.assertFalse([s for s in c.scripts() if " install -a " in s])
        self.assertIn("no agent installed in the container", out)


class WsStatusTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def state(self, container):
        from pdv.context import from_environ
        from pathlib import Path
        ctx = from_environ({**self.box.env, "PDV_IN_CONTAINER": "0"}, Path("."))
        ctx.run = container.r
        ws = browse.Workspace("ws1", CONTAINER, 19991, "https://localhost:13449")
        return browse.relay_state(ctx, ws)

    def test_the_relay_states(self):
        self.assertEqual(self.state(Container(published=False)), "unpublished")
        self.assertEqual(self.state(Container(paired=True)), "paired")
        self.assertEqual(self.state(Container()), "not paired")
        missing = Container()
        missing.r.rules.insert(0, (in_script("NOT-INSTALLED"), Result(0, "NOT-INSTALLED\n")))
        self.assertEqual(self.state(missing), "not installed")

    def test_the_address_and_the_relay_follow_the_memory_line(self):
        from pdv.commands import ws_status
        text = "[ws2]  running  main\n  memory  100 MiB\n  frontend  ready\n"
        out = ws_status.with_access(text, {"url": "https://localhost:23449",
                                           "browse": {"port": 19992, "state": "not paired"}})
        self.assertEqual(out.splitlines()[2:4], [
            "  penpot   https://localhost:23449",
            "  browser  relay 127.0.0.1:19992, no browser paired; `pdv browser --ws 2` pairs one"])
        self.assertEqual(out.splitlines()[4], "  frontend  ready")
        self.assertEqual(ws_status.with_access(text, None), text)


class PiecesTest(unittest.TestCase):
    def test_the_pairing_link_is_the_one_browse_install_opens(self):
        self.assertEqual(browse.pairing_link("AB12-CD34", 19993),
                         f"chrome-extension://{browse.EXTENSION_ID}/welcome.html#code=AB12-CD34&port=19993")

    def test_a_list_with_no_browser(self):
        self.assertFalse(browse._lists_a_browser("No paired browsers. Run `browse pair` for a code.\n"))
        self.assertFalse(browse._lists_a_browser(""))
        self.assertTrue(browse._lists_a_browser("chrome-dusk  Chrome on dusk\n"))

    def test_chrome_runs_with_its_own_folder(self):
        from pathlib import Path
        argv = browse.chrome_argv(CHROME, Path("/f"), "https://x", KEY)
        self.assertEqual(argv, [CHROME, "--user-data-dir=/f", "--no-first-run", "--no-default-browser-check",
                                f"--ignore-certificate-errors-spki-list={KEY}", "https://x"])

    def test_the_folder_is_beside_the_workspaces(self):
        from pathlib import Path
        self.assertEqual(browse.folder(Path("/d/penpot-devenv/workspaces"), "ws2"),
                         Path("/d/penpot-devenv/browser/ws2"))

    def test_a_named_chrome_that_does_not_exist(self):
        from pdv.command import PdvError
        with self.assertRaises(PdvError):
            browse.find_chrome("/no/such/chrome")


if __name__ == "__main__":
    unittest.main()
