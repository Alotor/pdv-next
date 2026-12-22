"""pdv's compose calls against the ones manage.sh makes, recorded by
record-manage-sh."""

import json
import unittest
from pathlib import Path

from pdv import compose
from pdv.defaults import parse_env_file
from pdv.instance import Instance, bases_from_defaults

FIXTURES = Path(__file__).parent / "fixtures" / "manage-sh"
BASES = bases_from_defaults(parse_env_file((FIXTURES / "defaults.env").read_text()))
CHECKOUT, HOME, PATH, UID = "/src/penpot", "/home/dev", "/usr/bin:/bin", 1000
HOST = compose.Host(home=HOME, path=PATH, uid=UID)


def recorded(name, project):
    """The fixture's call for `project`, with its placeholders filled in."""
    data = json.loads((FIXTURES / f"{name}.json").read_text())
    fill = {"{checkout}": CHECKOUT, "{home}": HOME, "{path}": PATH, "{uid}": str(UID)}

    def sub(v):
        for ph, real in fill.items():
            v = v.replace(ph, real)
        return v

    for call in data["calls"]:
        if call["argv"][3] == project:
            return ([sub(a) for a in call["argv"]], {k: sub(v) for k, v in call["env"].items()},
                    sub(call["cwd"]), Path(data["workspaces_dir"]))
    raise AssertionError(f"{name}.json has no call for {project}")


class ComposeTest(unittest.TestCase):
    def test_infra_matches_manage_sh(self):
        argv, env, cwd, _ = recorded("infra", "penpotdev-infra")
        call = compose.infra(Path(CHECKOUT), HOST, *argv[8:])
        self.assertEqual(list(call.argv), argv)
        self.assertEqual(call.env, env)
        self.assertEqual(str(call.cwd), cwd)

    def test_instances_match_manage_sh(self):
        for n in (0, 1, 5):
            with self.subTest(ws=n):
                argv, env, cwd, workspaces = recorded(f"ws{n}", f"penpotdev-ws{n}")
                inst = Instance(n, BASES, Path(CHECKOUT), workspaces)
                call = compose.instance(inst, HOST, *argv[8:])
                self.assertEqual(list(call.argv), argv)
                self.assertEqual(call.env, env)
                self.assertEqual(list(call.env), list(env), "same variables in the same order")
                self.assertEqual(str(call.cwd), cwd)

    def test_optional_files_come_after_main(self):
        inst = Instance(0, BASES, Path(CHECKOUT), Path("/w"))
        call = compose.instance(inst, HOST, "up", opencode_config=Path("/oc"), workdir=Path("/wd"), gpu=True)
        self.assertEqual(call.argv[6:14], (
            "-f", compose.MAIN_FILE, "-f", compose.OPENCODE_FILE,
            "-f", compose.WORKDIR_FILE, "-f", compose.GPU_FILE))
        self.assertEqual((call.env["PENPOT_OPENCODE_CONFIG_DIR"], call.env["PENPOT_WORKDIR"]), ("/oc", "/wd"))

    def test_browse_publishes_the_relay_port_from_pdvs_own_file(self):
        for n, port in ((0, "19990"), (5, "19995")):
            with self.subTest(ws=n):
                inst = Instance(n, BASES, Path(CHECKOUT), Path("/w"))
                call = compose.instance(inst, HOST, "up", browse=True)
                self.assertEqual(call.argv[-5:], ("-f", str(compose.BROWSE_FILE),
                                                  "-f", str(compose.BROWSER_FILE), "up"))
                self.assertEqual(call.env["PDV_BROWSE_PORT"], port)
        self.assertTrue(compose.BROWSE_FILE.is_file())
        text = compose.BROWSE_FILE.read_text()
        self.assertIn('"127.0.0.1:${PDV_BROWSE_PORT}:${PDV_BROWSE_PORT}"', text)
        self.assertIn("OPENCODE_BROWSER_PORT=${PDV_BROWSE_PORT}", text)
        self.assertIn("OPENCODE_BROWSER_AUTO_UPDATE=off", text)

    def test_the_browser_services_port_is_9223_plus_the_stride_on_both_sides(self):
        for n, port in ((0, "9223"), (5, "59223")):
            with self.subTest(ws=n):
                inst = Instance(n, BASES, Path(CHECKOUT), Path("/w"))
                self.assertEqual(compose.instance(inst, HOST, "up", browse=True).env["PDV_BROWSER_PORT"], port)
        text = compose.BROWSER_FILE.read_text()
        self.assertIn('"127.0.0.1:${PDV_BROWSER_PORT}:${PDV_BROWSER_PORT}"', text)
        self.assertIn("PDV_BROWSER_PORT=${PDV_BROWSER_PORT}", text)


if __name__ == "__main__":
    unittest.main()
