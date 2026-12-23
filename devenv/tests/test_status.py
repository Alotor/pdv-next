import json
import unittest

from pdv.runner import Result

from .fake import FakeRunner, Sandbox, starts
from .test_ws_list import (BUSY, EXIT, HAS, LIST, LOGS, PANES_DEAD, PANES_PID, PS_ALL, READYZ, STATE,
                           ps_labels, with_memory)

INFRA_PS = lambda a: a[:3] == ["docker", "ps", "-a"] and "label=com.docker.compose.project=penpotdev-infra" in a  # noqa: E731
MOUNTS = lambda a: a[:3] == ["docker", "inspect", "-f"] and ".Destination" in a[3]  # noqa: E731

INFRA_UP = "".join(f"{s}\trunning\tUp 3 hours\n" for s in ("valkey", "postgres", "ldap", "mailer", "rustfs"))


class StatusTest(unittest.TestCase):
    """`pdv status` from a directory with no checkout, as the launcher hands it over."""

    def setUp(self):
        self.box = Sandbox(self)
        self.ws1 = self.box.copy(1)
        (self.box.workspaces / "ws2").symlink_to(self.box.checkout)
        self.env = {"PDV_CHECKOUT": "", "PDV_NO_CHECKOUT": "pdv: no Penpot checkout found."}

    def status(self, runner, *argv):
        return self.box.run(runner, "status", *argv, env=self.env)

    def running_ws1(self, runner):
        def state(argv):
            return Result(0, "running\n") if "ws1" in argv[-1] else Result(1)
        return with_memory(runner
                           .on(INFRA_PS, stdout=INFRA_UP)
                           .on(PS_ALL, stdout=ps_labels("ws1"))
                           .on(MOUNTS, stdout=f"/home/penpot/penpot\t{self.ws1}\n")
                           .on(STATE, state)
                           .on(HAS, returncode=0)
                           .on(LIST, stdout="0\tbackend\t1\n1\tfrontend watch\t1\n")
                           .on(PANES_DEAD, stdout="0\n")
                           .on(PANES_PID, stdout="4242\n")
                           .on(BUSY, Result(0))
                           .on(READYZ, Result(0)))

    def test_runs_with_no_checkout_and_shows_every_workspace(self):
        status, out, err = self.status(self.running_ws1(FakeRunner()))
        self.assertEqual(status, 0, err)
        self.assertIn("infra  up: ldap, mailer, postgres, rustfs, valkey", out)
        self.assertRegex(out, rf"ws1  running  +\S+  +{self.ws1}  +https://localhost:13449  2.0 GiB")
        self.assertRegex(out, r"\n +(starting|ready|running): .*backend")
        self.assertRegex(out, rf"ws2  stopped  +\S+  +{self.box.checkout}\n")
        self.assertIn("1 of 2 workspaces running", out)

    def test_json(self):
        status, out, err = self.status(self.running_ws1(FakeRunner()), "--json")
        self.assertEqual(status, 0, err)
        data = json.loads(out)
        self.assertEqual([i["service"] for i in data["infra"]], ["ldap", "mailer", "postgres", "rustfs", "valkey"])
        ws1, ws2 = data["workspaces"]
        self.assertEqual((ws1["name"], ws1["state"], ws1["uri"], ws1["checkout"]),
                         ("ws1", "running", "https://localhost:13449", str(self.ws1)))
        self.assertEqual({s["name"] for s in ws1["services"] if s["state"] != "stopped"}, {"backend", "frontend"})
        self.assertEqual((ws2["state"], ws2["checkout"]), ("stopped", str(self.box.checkout)))

    def test_a_workspace_that_exited_with_an_error_fails(self):
        r = (FakeRunner()
             .on(INFRA_PS, stdout=INFRA_UP)
             .on(PS_ALL, stdout=ps_labels("ws1"))
             .on(MOUNTS, stdout=f"/home/penpot/penpot\t{self.ws1}\n")
             .on(STATE, Result(0, "exited\n"))
             .on(EXIT, Result(0, "137\n"))
             .on(LOGS, Result(0, "killed\n")))
        status, out, err = self.status(r)
        self.assertEqual(status, 1, err)
        self.assertRegex(out, r"ws1  failed \(exit 137\)")
        self.assertIn("pdv ws start --ws 1 --recreate", out)
        self.assertNotIn("https://", out)

    def test_ws0_shows_the_checkout_its_container_mounts(self):
        def state(argv):
            return Result(0, "running\n") if "ws0" in argv[-1] else Result(1)
        r = (FakeRunner()
             .on(INFRA_PS, stdout=INFRA_UP)
             .on(PS_ALL, stdout=ps_labels("ws0"))
             .on(MOUNTS, stdout=f"/home/penpot/penpot\t{self.box.checkout}\n")
             .on(STATE, state)
             .on(HAS, returncode=1))
        status, out, err = self.status(r)
        self.assertEqual(status, 0, err)
        self.assertRegex(out, rf"ws0  running  +\S+  +{self.box.checkout}  +https://localhost:3449")
        self.assertIn("no tmux session yet", out)

    def test_the_infra_partly_up_or_down(self):
        r = (FakeRunner()
             .on(INFRA_PS, stdout="postgres\trunning\tUp 1 minute (unhealthy)\nvalkey\texited\tExited (1)\n")
             .on(PS_ALL, stdout=""))
        _, out, _ = self.status(r)
        self.assertIn("infra  postgres unhealthy, valkey exited", out)
        _, out, _ = self.status(FakeRunner().on(INFRA_PS, stdout="").on(PS_ALL, stdout=""))
        self.assertIn("infra  down", out)

    def test_docker_out_of_reach(self):
        status, _, err = self.status(FakeRunner().on(INFRA_PS, returncode=1))
        self.assertEqual(status, 1)
        self.assertIn("cannot ask Docker", err)

    def test_any_other_command_still_needs_a_checkout(self):
        status, out, err = self.box.run(FakeRunner(), "ws", "list", env=self.env)
        self.assertEqual(status, 1)
        self.assertEqual(err, "pdv: no Penpot checkout found.\n")
        self.assertEqual(out, "")

    def test_only_on_the_host(self):
        status, _, err = self.box.run(FakeRunner(), "status", env={"PDV_IN_CONTAINER": "1"})
        self.assertEqual(status, 1)
        self.assertIn("only runs on the host", err)


if __name__ == "__main__":
    unittest.main()
