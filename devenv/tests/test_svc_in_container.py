"""`pdv svc` from inside the container: local exec, no Docker, refuse ws/image."""

import json
import unittest

from pdv.runner import Result

from .fake import FakeRunner, Sandbox, starts
from .test_svc_start_stop import base_runner, windows_text


def local_has(argv):
    return "tmux" in argv and "has-session" in argv


def local_list(argv):
    return "tmux" in argv and "list-windows" in argv


def local_new(argv):
    return "tmux" in argv and "new-window" in argv


def local_send(argv):
    return "tmux" in argv and "send-keys" in argv


def local_pipe(argv):
    return "tmux" in argv and "pipe-pane" in argv


def local_log_prep(argv):
    return "bash" in argv and ".devenv/logs" in " ".join(argv)


def local_busy(argv):
    return "pane-busy" in argv


def local_panes_dead(argv):
    return "list-panes" in argv and "#{pane_dead}" in argv


def local_panes_pid(argv):
    return "list-panes" in argv and "#{pane_pid}" in argv


def in_container_runner(windows=None):
    """FakeRunner answers for LocalShell (no `docker exec` prefix)."""
    r = FakeRunner()
    if windows is None:
        r.on(local_has, returncode=1)
    else:
        r.on(local_has, returncode=0).on(local_list, stdout=windows)
    r.on(local_log_prep, Result(0)).on(local_pipe, Result(0))
    r.on(local_panes_dead, stdout="0\n").on(local_panes_pid, stdout="4242\n")
    r.on(local_busy, Result(0))
    return r


class InContainerRefuseTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.env = {"PDV_IN_CONTAINER": "1"}

    def test_refuses_ws_list(self):
        status, _, err = self.box.run(FakeRunner(), "ws", "list", env=self.env)
        self.assertEqual(status, 1)
        self.assertIn("only runs on the host", err)
        self.assertIn("ws list", err)

    def test_refuses_ws_start(self):
        status, _, err = self.box.run(FakeRunner(), "ws", "start", env=self.env)
        self.assertEqual(status, 1)
        self.assertIn("only runs on the host", err)

    def test_refuses_image_pull(self):
        status, _, err = self.box.run(FakeRunner(), "image", "pull", env=self.env)
        self.assertEqual(status, 1)
        self.assertIn("only runs on the host", err)
        self.assertIn("image pull", err)

    def test_does_not_call_docker_for_refused_commands(self):
        r = FakeRunner()
        self.box.run(r, "ws", "list", env=self.env)
        self.assertFalse(any(a and a[0] == "docker" for a in r.argvs()))


class InContainerMoreTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.env = {"PDV_IN_CONTAINER": "1"}

    def test_refuses_agent(self):
        status, _, err = self.box.run(FakeRunner(), "agent", "claude", env=self.env)
        self.assertEqual(status, 1)
        self.assertIn("only runs on the host", err)

    def test_the_workspace_is_named_from_config_env_and_ws_is_noted(self):
        (self.box.checkout / ".devenv").mkdir(exist_ok=True)
        (self.box.checkout / ".devenv" / "config.env").write_text("# v\nPDV_WORKSPACE=ws5\n")
        r = in_container_runner(windows=windows_text((0, "backend", 1)))
        status, out, err = self.box.run(r, "svc", "start", "--ws", "2", "frontend", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertIn("[ws5]", out)
        self.assertIn("--ws is ignored inside the container", err)


class InContainerSvcTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.env = {"PDV_IN_CONTAINER": "1"}

    def test_status_uses_local_tmux_not_docker(self):
        wins = windows_text((0, "backend", 1))
        r = in_container_runner(windows=wins)
        # Busy pane + readyz for backend.
        r.on(lambda a: a[:1] == ["curl"] and "readyz" in " ".join(a), Result(0))
        status, out, err = self.box.run(r, "svc", "status", "--json", env=self.env)
        self.assertEqual(status, 0, err)
        rows = json.loads(out)
        backend = next(row for row in rows if row["name"] == "backend")
        self.assertEqual(backend["state"], "ready")
        self.assertFalse(any(a[:2] == ["docker", "exec"] for a in r.argvs()))
        self.assertFalse(any(a[:2] == ["docker", "inspect"] for a in r.argvs()))
        self.assertTrue(any(local_has(a) for a in r.argvs()))

    def test_start_runs_tmux_locally(self):
        wins = windows_text((0, "backend", 1))
        r = in_container_runner(windows=wins)
        status, out, err = self.box.run(r, "svc", "start", "frontend", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertIn("started frontend", out)
        self.assertTrue(any(local_new(a) and "frontend watch" in a for a in r.argvs()))
        self.assertTrue(any(local_send(a) for a in r.argvs()))
        self.assertFalse(any(a[:1] == ["docker"] for a in r.argvs()))

    def test_ignores_ws_flag(self):
        wins = windows_text((0, "backend", 1))
        r = in_container_runner(windows=wins)
        r.on(lambda a: a[:1] == ["curl"] and "readyz" in " ".join(a), Result(0))
        # --ws 1 would normally target a copy; inside it is ignored.
        status, out, err = self.box.run(
            r, "svc", "status", "--ws", "1", "--json", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertTrue(json.loads(out))

    def test_host_path_still_uses_docker_exec(self):
        """Without PDV_IN_CONTAINER, svc still goes through docker exec."""
        self.box.copy(1)
        wins = windows_text((0, "backend", 1))
        r = base_runner(windows=wins)
        r.on(lambda a: a[:2] == ["docker", "exec"] and "readyz" in " ".join(a), Result(0))
        status, _, err = self.box.run(r, "svc", "status", "--ws", "1", "--json")
        self.assertEqual(status, 0, err)
        self.assertTrue(any(a[:2] == ["docker", "exec"] for a in r.argvs()))
        self.assertTrue(any(starts("docker", "inspect")(a) for a in r.argvs()))


class InContainerDetectionTest(unittest.TestCase):
    def test_env_override_false(self):
        box = Sandbox(self)
        from pdv.context import from_environ
        ctx = from_environ({**box.env, "PDV_IN_CONTAINER": "0"}, box.root)
        self.assertFalse(ctx.in_container)

    def test_env_override_true(self):
        box = Sandbox(self)
        from pdv.context import from_environ
        ctx = from_environ({**box.env, "PDV_IN_CONTAINER": "1"}, box.root)
        self.assertTrue(ctx.in_container)


if __name__ == "__main__":
    unittest.main()
