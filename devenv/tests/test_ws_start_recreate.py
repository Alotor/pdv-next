import json
import unittest

from pdv.runner import Result

from .fake import FakeRunner, Sandbox, compose_project, has, starts
from .test_ws_start import env_of, fresh_runner, session_starts

NETWORK = starts("docker", "network", "inspect")
ATTACHED = lambda argv: argv[:3] == ["docker", "inspect", "-f"] and "NetworkID" in " ".join(argv)  # noqa: E731
CONTAINER_IMAGE = starts("docker", "inspect", "-f", "{{.Image}}")
IMAGE_ID = starts("docker", "image", "inspect", "-f", "{{.Id}}")
REPO_DIGESTS = lambda argv: argv[:3] == ["docker", "image", "inspect"] and "RepoDigests" in " ".join(argv)  # noqa: E731
REGISTRY = has("imagetools", "inspect")


def downs_then_up(r, n=1):
    return ["down" if "down" in a else "up" for a in r.argvs()
            if compose_project(a) == f"penpotdev-ws{n}" and ("down" in a or "up" in a)]


def first(runner, *rules):
    """Puts rules ahead of the runner's own."""
    runner.rules[:0] = list(rules)
    return runner



def sent_lines(r):
    """Every line sent into a window with send-keys."""
    return [a for argv in r.argvs() if "send-keys" in argv for a in argv]

class RecreateTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def test_a_stopped_container_is_reused(self):
        r = first(fresh_runner(state="exited"), (NETWORK, Result(0, "net1\n")), (ATTACHED, Result(0, "net1\n")))
        status, out, err = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertEqual(downs_then_up(r), ["up"])

    def test_recreate_removes_the_container_first(self):
        r = first(fresh_runner(state="exited"), (NETWORK, Result(0, "net1\n")), (ATTACHED, Result(0, "net1\n")))
        status, out, _ = self.box.run(r, "ws", "start", "--ws", "1", "--recreate")
        self.assertEqual(downs_then_up(r), ["down", "up"])
        self.assertIn("recreating its container (--recreate)", out)

    def test_recreate_also_replaces_a_running_container(self):
        r = first(fresh_runner(state="running"), (NETWORK, Result(0, "net1\n")))
        status, out, _ = self.box.run(r, "ws", "start", "--ws", "1", "--recreate")
        self.assertEqual(downs_then_up(r), ["down", "up"])
        self.assertEqual(len(session_starts(r)), 1)

    def test_a_removed_network_recreates_the_container(self):
        answers = iter([Result(1), Result(1)])
        r = first(fresh_runner(state="exited"),
                  (NETWORK, lambda argv: next(answers, Result(0, "net2\n"))), (ATTACHED, Result(0, "net1\n")))
        status, out, _ = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(downs_then_up(r), ["down", "up"])
        self.assertIn("the network it was attached to is gone", out)
        self.assertTrue(r.find(starts("docker", "network", "create", "penpot_shared")))

    def test_a_network_recreated_since_recreates_the_container(self):
        r = first(fresh_runner(state="exited"), (NETWORK, Result(0, "net2\n")), (ATTACHED, Result(0, "net1\n")))
        self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(downs_then_up(r), ["down", "up"])

    def test_a_container_that_never_ran_is_reused(self):
        r = first(fresh_runner(state="created"), (NETWORK, Result(0, "net2\n")), (ATTACHED, Result(0, "\n")))
        self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(downs_then_up(r), ["up"])


class KeptOptionsTest(unittest.TestCase):
    """A container still there keeps the options it was started with."""

    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def start(self, *argv, state=None):
        r = first(fresh_runner(state=state), (NETWORK, Result(0, "net1\n")), (ATTACHED, Result(0, "net1\n")))
        status, out, err = self.box.run(r, "ws", "start", "--ws", "1", *argv)
        self.assertEqual(status, 0, err)
        return r, out

    def starting(self, out):
        return next(line for line in out.splitlines() if line.startswith("Starting ws1"))

    def test_recreate_keeps_the_services_and_the_flags(self):
        self.start("--services", "frontend,backend", "--agentic", "-e", "FOO=1")
        r, out = self.start("--recreate", state="running")
        self.assertIn("keeping the options it was started with: --services 'frontend,backend' --agentic -e FOO=1",
                      out)
        self.assertIn("frontend, backend", self.starting(out))
        self.assertIn("serena", self.starting(out))

    def test_no_services_is_kept(self):
        self.start("--no-services")
        _, out = self.start("--recreate", state="exited")
        self.assertEqual(self.starting(out), "Starting ws1 (no service)...")

    def test_an_exited_container_started_again_keeps_them(self):
        self.start("--services", "frontend")
        _, out = self.start(state="exited")
        self.assertEqual(self.starting(out), "Starting ws1 (frontend)...")

    def test_options_given_again_win(self):
        self.start("--services", "frontend")
        _, out = self.start("--recreate", "--services", "backend", state="running")
        self.assertEqual(self.starting(out), "Starting ws1 (backend)...")
        self.assertNotIn("keeping", out)

    def test_a_profile_is_kept_with_its_changes(self):
        self.start("--profile", "frontend", "--without", "storybook")
        _, out = self.start("--recreate", state="running")
        self.assertIn("keeping the options it was started with: --profile frontend --without storybook", out)

    def test_a_profile_given_again_drops_the_kept_list(self):
        self.start("--services", "backend")
        _, out = self.start("--recreate", "--profile", "frontend", state="running")
        self.assertNotIn("keeping", out)
        self.assertNotIn("Starting ws1 (backend)", out)

    def test_a_start_after_stop_begins_from_its_own_options(self):
        self.start("--services", "frontend")
        _, out = self.start()
        self.assertEqual(self.starting(out), "Starting ws1...")
        self.assertNotIn("keeping", out)


class KeptOptionsChangeTest(KeptOptionsTest):
    """Kept options can be left: a new selection drops a kept --backend-uri, --fresh drops them all."""

    def test_a_new_selection_drops_a_kept_backend_uri(self):
        from types import SimpleNamespace
        from pdv import last_start
        args = SimpleNamespace(**dict(last_start.KEPT), no_services=False)
        args.services, args.backend_uri = "frontend,backend:remote", "https://example.test"
        last_start.save(self.box.env, "penpot-devenv-ws1-main", args)
        _, out = self.start("--recreate", "--services", "frontend,backend", state="running")
        self.assertEqual(self.starting(out), "Starting ws1 (frontend, backend)...")

    def test_fresh_keeps_nothing(self):
        self.start("--services", "frontend", "--agentic")
        _, out = self.start("--recreate", "--fresh", state="running")
        self.assertNotIn("keeping", out)
        self.assertNotIn("serena", self.starting(out))

    def test_the_kept_line_names_fresh(self):
        self.start("--services", "frontend")
        _, out = self.start("--recreate", state="running")
        self.assertIn("(--fresh leaves them)", out)


class LastStartRecordTest(unittest.TestCase):
    def test_a_record_of_another_container_is_not_used(self):
        import shutil
        import tempfile
        from types import SimpleNamespace
        from pdv import last_start
        state = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, state)
        environ = {"XDG_STATE_HOME": state}
        args = SimpleNamespace(**{k: v for k, v in last_start.KEPT.items()}, no_services=False)
        args.services = "frontend"
        last_start.save(environ, "c", args, "id-1")
        self.assertEqual(last_start.load(environ, "c", "id-1")["services"], "frontend")
        self.assertEqual(last_start.load(environ, "c", "id-2"), {})
        last_start.forget(environ, "c")
        self.assertEqual(last_start.load(environ, "c", "id-1"), {})


class ImageNoticeTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def test_a_container_on_an_older_image_is_named(self):
        r = first(fresh_runner(state="running"),
                  (CONTAINER_IMAGE, Result(0, "sha256:old\n")), (IMAGE_ID, Result(0, "sha256:new\n")))
        status, out, _ = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0)
        self.assertIn("older image than the local penpotapp/devenv:latest; `pdv ws start --ws 1 --recreate`", out)

    def test_a_local_image_behind_the_registry_is_named_and_the_answer_cached(self):
        def runner():
            return first(fresh_runner(), (REPO_DIGESTS, Result(0, "penpotapp/devenv@sha256:aaa\n")),
                         (REGISTRY, Result(0, "sha256:bbb\n")))
        r = runner()
        status, out, _ = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0)
        self.assertIn("the registry has a newer penpotapp/devenv:latest; `pdv image pull` fetches it.", out)
        cache = self.box.root / "home" / ".cache" / "pdv" / "registry-latest.json"
        self.assertEqual(json.loads(cache.read_text())["digest"], "sha256:bbb")
        r2 = runner()
        _, out2, _ = self.box.run(r2, "ws", "start", "--ws", "1")
        self.assertIn("the registry has a newer", out2)
        self.assertFalse(r2.find(REGISTRY))

    def test_an_unreachable_registry_says_nothing(self):
        r = first(fresh_runner(), (REPO_DIGESTS, Result(0, "penpotapp/devenv@sha256:aaa\n")), (REGISTRY, Result(1)))
        status, out, _ = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0)
        self.assertNotIn("registry", out)

    def test_image_pull_forgets_the_cache_and_names_old_containers(self):
        cache = self.box.root / "home" / ".cache" / "pdv" / "registry-latest.json"
        cache.parent.mkdir(parents=True)
        cache.write_text("{}")
        r = (FakeRunner().on(starts("docker", "ps", "-a"), stdout="penpotdev-ws1\npenpotdev-ws2\n")
             .on(lambda a: CONTAINER_IMAGE(a) and a[-1] == "penpot-devenv-ws2-main", stdout="sha256:old\n")
             .on(CONTAINER_IMAGE, stdout="sha256:new\n").on(IMAGE_ID, stdout="sha256:new\n"))
        status, out, _ = self.box.run(r, "image", "pull")
        self.assertEqual(status, 0)
        self.assertIn(["docker", "pull", "penpotapp/devenv:latest"], r.argvs())
        self.assertFalse(cache.exists())
        self.assertEqual(out.strip(), "[ws2] its container keeps the older image until `pdv ws start --ws 2 --recreate`.")


class CleanTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def test_clean_and_no_clean_reach_the_start_script(self):
        for flag, value in (("--clean", "always"), ("--no-clean", "never")):
            with self.subTest(flag=flag):
                r = fresh_runner()
                self.box.run(r, "ws", "start", "--ws", "1", flag)
                self.assertEqual(env_of(session_starts(r)[0])["PENPOT_DEVENV_CLEAN_CACHE"], "auto")
                self.assertIn(f"export PENPOT_DEVENV_CLEAN_CACHE={value}", sent_lines(r))

    def test_clean_and_no_clean_together_are_refused(self):
        r = fresh_runner()
        status, _, _ = self.box.run(r, "ws", "start", "--ws", "1", "--clean", "--no-clean")
        self.assertEqual(status, 2)
        self.assertFalse([a for a in r.argvs() if compose_project(a)])


class InfraTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def infra_ups(self, r):
        return [a[a.index("up") + 1:] for a in r.argvs() if compose_project(a) == "penpotdev-infra" and "up" in a]

    def runner(self, mount):
        return first(fresh_runner(),
                     (lambda a: compose_project(a) == "penpotdev-infra" and "ps" in a and "-a" in a,
                      Result(0, "postgres\tc1\nvalkey\tc2\n")),
                     (lambda a: a[-1] == "c1" and "Mounts" in " ".join(a), Result(0, f"{mount}\n")))

    def test_running_infra_is_never_recreated(self):
        r = self.runner(self.box.checkout)
        self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(self.infra_ups(r), [["-d", "--wait", "--wait-timeout", "60", "--remove-orphans", "--no-recreate"]])

    def test_a_service_whose_mounts_are_gone_is_recreated(self):
        r = self.runner(self.box.root / "removed-checkout" / "postgresql.conf")
        status, out, _ = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0)
        ups = self.infra_ups(r)
        self.assertEqual(ups[0], ["-d", "--wait", "--wait-timeout", "60", "--force-recreate", "postgres"])
        self.assertEqual(ups[1][-1], "--no-recreate")
        self.assertIn("recreating postgres of the shared infra", out)

    def test_a_service_on_a_lost_network_is_recreated(self):
        r = first(self.runner(self.box.checkout), (NETWORK, Result(0, "net1\n")),
                  (lambda a: ATTACHED(a) and a[-1] == "c1", Result(0, "net1\n")),
                  (lambda a: ATTACHED(a) and a[-1] == "c2", Result(0, "net0\n")))
        status, out, _ = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0)
        ups = self.infra_ups(r)
        self.assertEqual(ups[0], ["-d", "--wait", "--wait-timeout", "60", "--force-recreate", "valkey"])
        self.assertIn("recreating valkey of the shared infra: the network it was attached to is gone", out)


if __name__ == "__main__":
    unittest.main()
