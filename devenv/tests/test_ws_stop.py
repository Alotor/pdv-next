import unittest

from .fake import FakeRunner, Sandbox, compose_project, has, starts

PS_ALL = starts("docker", "ps", "-a")
PS_RUNNING = lambda argv: argv[:2] == ["docker", "ps"] and "-a" not in argv  # noqa: E731


LIST_WINDOWS = lambda argv: argv[:2] == ["docker", "exec"] and "list-windows" in argv  # noqa: E731


def runner(all_=(), running=(), windows="frontend watch\nbackend\n"):
    """`windows` are the session's windows in every running workspace."""
    return (FakeRunner()
            .on(PS_ALL, stdout="".join(f"penpotdev-{p}\n" for p in all_))
            .on(PS_RUNNING, stdout="".join(f"penpotdev-{p}\n" for p in running))
            .on(LIST_WINDOWS, stdout=windows))


def downs(r):
    return [compose_project(a) for a in r.argvs() if compose_project(a) and "down" in a]


class WsStopTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)

    def test_all_stops_highest_first_then_ws0_then_infra(self):
        r = runner(all_=["infra", "ws0", "ws2", "ws1"], running=["infra", "ws0", "ws1"])
        status, _, _ = self.box.run(r, "ws", "stop", "--all")
        self.assertEqual(status, 0)
        self.assertEqual(downs(r), ["penpotdev-ws2", "penpotdev-ws1", "penpotdev-ws0", "penpotdev-infra"])

    def test_a_stopped_container_is_removed_too(self):
        r = runner(all_=["infra", "ws2"], running=["infra"])
        self.box.run(r, "ws", "stop", "--ws", "2")
        # ws2 was the last workspace: the infra goes with it.
        self.assertEqual(downs(r), ["penpotdev-ws2", "penpotdev-infra"])

    def test_the_infra_stays_while_another_workspace_runs(self):
        r = runner(all_=["infra", "ws1", "ws2"], running=["infra", "ws1"])
        self.box.run(r, "ws", "stop", "--ws", "2")
        self.assertEqual(downs(r), ["penpotdev-ws2"])

    def test_the_infra_goes_when_no_running_workspace_has_a_local_backend(self):
        # ws1 runs a frontend against a deployed backend: it needs no infra.
        r = runner(all_=["infra", "ws1", "ws2"], running=["infra", "ws1"], windows="frontend watch\nstatus\n")
        self.box.run(r, "ws", "stop", "--ws", "2")
        self.assertEqual(downs(r), ["penpotdev-ws2", "penpotdev-infra"])

    def test_a_test_jvm_keeps_the_infra(self):
        r = runner(all_=["infra", "ws1", "ws2"], running=["infra", "ws1"], windows="shell\ntestjvm\n")
        self.box.run(r, "ws", "stop", "--ws", "2")
        self.assertEqual(downs(r), ["penpotdev-ws2"])

    def test_a_session_that_cannot_be_read_keeps_the_infra(self):
        r = runner(all_=["infra", "ws1", "ws2"], running=["infra", "ws1"]).on(LIST_WINDOWS, returncode=1)
        r.rules.insert(0, r.rules.pop())
        self.box.run(r, "ws", "stop", "--ws", "2")
        self.assertEqual(downs(r), ["penpotdev-ws2"])

    def test_compose_reaches_the_daemon_the_caller_chose(self):
        r = runner(all_=["infra", "ws2"])
        self.box.run(r, "ws", "stop", "--all",
                     env={"DOCKER_HOST": "unix:///run/user/1000/docker.sock", "DOCKER_CONTEXT": "",
                          "LANG": "C"})
        for call in r.find(has("down")):
            self.assertEqual(call.env["DOCKER_HOST"], "unix:///run/user/1000/docker.sock")
            self.assertNotIn("DOCKER_CONTEXT", call.env)
            self.assertNotIn("LANG", call.env)

    def test_down_keeps_the_volumes(self):
        r = runner(all_=["ws2"])
        self.box.run(r, "ws", "stop", "--ws", "2")
        down = r.find(has("down"))[0].argv
        self.assertNotIn("-v", down)
        self.assertNotIn("--volumes", down)

    def test_ws0_leaves_the_infra_up_while_another_workspace_runs(self):
        r = runner(all_=["infra", "ws0", "ws1"], running=["infra", "ws1"])
        self.box.run(r, "ws", "stop")
        self.assertEqual(downs(r), ["penpotdev-ws0"])

    def test_ws0_stops_the_infra_when_nothing_else_runs(self):
        r = runner(all_=["infra", "ws0"], running=["infra"])
        self.box.run(r, "ws", "stop")
        self.assertEqual(downs(r), ["penpotdev-ws0", "penpotdev-infra"])

    def test_a_workspace_without_a_container_is_reported(self):
        r = runner(all_=["infra"], running=["infra"])
        status, out, _ = self.box.run(r, "ws", "stop", "--ws", "3")
        self.assertEqual(status, 0)
        self.assertIn("[ws3] has no container", out)
        self.assertEqual(downs(r), [])

    def test_all_with_nothing_running_stops_only_the_infra(self):
        r = runner()
        self.box.run(r, "ws", "stop", "--all")
        self.assertEqual(downs(r), ["penpotdev-infra"])

    def test_all_and_ws_together_are_refused(self):
        r = runner()
        status, _, err = self.box.run(r, "ws", "stop", "--all", "--ws", "1")
        self.assertEqual(status, 2)
        self.assertEqual(downs(r), [])

    def test_the_default_is_the_copy_pdv_runs_from(self):
        copy = self.box.copy(2)
        r = runner(all_=["ws2"], running=["ws2"])
        self.box.run(r, "ws", "stop", env={"PDV_CHECKOUT": str(copy), "PDV_FOUND_BY": "cwd"})
        self.assertEqual(downs(r), ["penpotdev-ws2"])


if __name__ == "__main__":
    unittest.main()
