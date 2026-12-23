"""Phase 3's leftovers: stamps, memory per service, the deployed backend's row, exporter:run,
the builds on the frontend's server, and the infra that follows the local backends."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from pdv import memory, stamps
from pdv.runner import Result

from .fake import FakeRunner, Sandbox, compose_project
from .test_services import develop_recipe
from .test_svc_start_stop import KILL, NEW, SEND, SPLIT, base_runner, windows_text

NREPL = lambda a: a[:2] == ["docker", "exec"] and any(x.endswith("/nrepl-eval") for x in a)  # noqa: E731
CONFIG_ENV = lambda a: a[:2] == ["docker", "exec"] and a[-1].endswith("/.devenv/config.env")  # noqa: E731


def infra_ups(r):
    return [a for a in r.argvs() if compose_project(a) == "penpotdev-infra" and "up" in a]


class StampTest(unittest.TestCase):
    def setUp(self):
        self.tree = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tree)
        for rel in ("backend/deps.edn", "common/deps.edn", "backend/scripts/_env", "pnpm-lock.yaml",
                    "frontend/package.json", "backend/src/app/migrations/sql/0001-init.sql"):
            (self.tree / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.tree / rel).write_text("v1")

    def test_no_stamp_says_nothing(self):
        self.assertIsNone(stamps.stale(self.tree, "backend"))

    def test_a_changed_dependency_is_named_until_the_next_start(self):
        stamps.record(self.tree, "backend")
        self.assertEqual(stamps.stale(self.tree, "backend"), [])
        (self.tree / "backend/deps.edn").write_text("v2")
        self.assertEqual(stamps.stale(self.tree, "backend"), ["backend/deps.edn"])
        stamps.record(self.tree, "backend")
        self.assertEqual(stamps.stale(self.tree, "backend"), [])

    def test_a_new_migration_is_named(self):
        stamps.record(self.tree, "backend")
        (self.tree / "backend/src/app/migrations/sql/0002-more.sql").write_text("")
        self.assertEqual(stamps.stale(self.tree, "backend"), [stamps.MIGRATIONS_KEY])

    def test_source_files_are_not_in_any_stamp(self):
        stamps.record(self.tree, "frontend")
        (self.tree / "frontend/src").mkdir(parents=True)
        (self.tree / "frontend/src/app.cljs").write_text("changed")
        self.assertEqual(stamps.stale(self.tree, "frontend"), [])

    def test_a_lockfile_asks_for_an_install(self):
        self.assertTrue(stamps.needs_install(["pnpm-lock.yaml"]))
        self.assertFalse(stamps.needs_install(["backend/deps.edn"]))


class MemoryTest(unittest.TestCase):
    def test_sums_each_windows_process_trees(self):
        panes = "frontend watch\t10\nexporter\t20\nexporter\t30\nbackend\t40\n"
        ps = "10 1 1024\n11 10 2048\n12 11 1024\n20 1 512\n30 1 512\n31 30 1024\n40 1 0\n99 1 9999\n"
        self.assertEqual(memory.tree_rss(panes, ps), {"frontend watch": 4, "exporter": 2, "backend": 0})


class StatusTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.ws1 = self.box.copy(1)

    def test_a_deployed_backend_shows_its_address(self):
        r = base_runner(windows=windows_text((0, "frontend watch", 1)))
        r.on(CONFIG_ENV, stdout="PDV_BACKEND_URI=https://hourly.example\n")
        status, out, err = self.box.run(r, "svc", "status", "--ws", "1", "--json")
        backend = {row["name"]: row for row in json.loads(out)}["backend"]
        self.assertEqual(backend, {"name": "backend", "state": "ready", "mode": "remote",
                                   "uri": "https://hourly.example"})
        status, out, err = self.box.run(r, "svc", "status", "--ws", "1")
        self.assertRegex(out, r"backend\s+ready\s+mode remote\s+https://hourly.example")
        self.assertIn("browser profile", out)

    def test_a_running_service_shows_mode_memory_and_stale_files(self):
        wins = windows_text((0, "exporter run", 1), (1, "backend", 1))
        r = base_runner(windows=wins)
        r.on(lambda a: "list-panes" in a and "-s" in a, stdout="exporter run\t10\nbackend\t20\n")
        r.on(lambda a: a[-2:] == ["-o", "pid=,ppid=,rss="], stdout="10 1 204800\n20 1 1048576\n")
        (self.ws1 / "backend").mkdir()
        (self.ws1 / "backend" / "deps.edn").write_text("{}")
        stamps.record(self.ws1, "backend")
        (self.ws1 / "backend" / "deps.edn").write_text("{:changed true}")
        status, out, err = self.box.run(r, "svc", "status", "--ws", "1", "--json")
        rows = {row["name"]: row for row in json.loads(out)}
        self.assertEqual(rows["exporter"]["mode"], "run")
        self.assertEqual(rows["exporter"]["rss_mb"], 200)
        self.assertEqual(rows["backend"]["rss_mb"], 1024)
        self.assertEqual(rows["backend"]["stale"], ["backend/deps.edn"])
        status, out, err = self.box.run(r, "svc", "status", "--ws", "1")
        self.assertIn("changed since its start: backend/deps.edn (restart needed: pdv svc restart backend)", out)
        self.assertRegex(out, r"exporter\s+\w+\s+exporter run \(1 pane\)\s+mode run\s+200 MiB")


def live_runner(*names):
    """A session whose window list follows the windows pdv kills and opens."""
    live = list(names)
    r = base_runner(windows="")

    def listing(argv):
        return Result(0, windows_text(*((i, n, 1) for i, n in enumerate(live))))

    def kill(argv):
        target = argv[argv.index("-t") + 1].split(":", 1)[1]
        live.remove(target)
        return Result(0)

    def new(argv):
        live.append(argv[argv.index("-n") + 1])
        return Result(0)

    r.rules.insert(0, (lambda a: a[:2] == ["docker", "exec"] and "list-windows" in a, listing))
    r.rules.insert(0, (KILL, kill))
    r.rules.insert(0, (NEW, new))
    return r


def service_windows(r):
    return [w for w in (a[a.index("-n") + 1] for a in r.argvs() if NEW(a)) if w != "shell"]


class ExporterRunTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        develop_recipe(self.box.copy(1))

    def test_a_branch_whose_start_differs_is_refused(self):
        (self.box.workspaces / "ws1" / "exporter" / "scripts" / "wait-and-start.sh").write_text("other")
        r = base_runner(windows=windows_text((0, "shell", 1)))
        status, out, err = self.box.run(r, "svc", "start", "--ws", "1", "exporter:run")
        self.assertEqual(status, 1)
        self.assertIn("wait-and-start.sh", err)

    def test_run_mode_opens_one_pane_with_pdvs_script(self):
        r = base_runner(windows=windows_text((0, "shell", 1)))
        status, out, err = self.box.run(r, "svc", "start", "--ws", "1", "exporter:run")
        self.assertEqual(status, 0, err)
        self.assertEqual(service_windows(r), ["exporter run"])
        self.assertFalse([a for a in r.argvs() if SPLIT(a)])
        self.assertTrue(any("exporter-run" in a[-2] for a in r.argvs() if SEND(a)))

    def test_asking_for_the_watch_replaces_run_mode(self):
        r = live_runner("exporter run")
        status, out, err = self.box.run(r, "svc", "start", "--ws", "1", "exporter")
        self.assertEqual(status, 0, err)
        self.assertTrue([a for a in r.argvs() if KILL(a) and "penpot:exporter run" in a])
        self.assertEqual(service_windows(r), ["exporter"])
        self.assertTrue([a for a in r.argvs() if SPLIT(a)])

    def test_restart_keeps_run_mode(self):
        r = live_runner("exporter run")
        status, out, err = self.box.run(r, "svc", "restart", "--ws", "1", "exporter")
        self.assertEqual(status, 0, err)
        self.assertEqual(service_windows(r), ["exporter run"])


class RunModeRefusedFirstTest(unittest.TestCase):
    """A branch whose exporter start differs is refused before the running exporter is touched."""

    def setUp(self):
        self.box = Sandbox(self)
        develop_recipe(self.box.copy(1))
        (self.box.workspaces / "ws1" / "exporter" / "scripts" / "wait-and-start.sh").write_text("other")

    def test_the_watch_exporter_keeps_running(self):
        for command in ("start", "ensure", "restart"):
            r = live_runner("shell", "exporter")
            status, out, err = self.box.run(r, "svc", command, "--ws", "1", "exporter:run")
            self.assertEqual(status, 1, (command, err))
            self.assertIn("exporter:run copies develop's exporter start", err)
            self.assertFalse([a for a in r.argvs() if KILL(a)], command)
            self.assertEqual(service_windows(r), [], command)


class ServerBuildTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def test_stopping_storybook_takes_its_build_out_of_the_running_server(self):
        r = base_runner(windows=windows_text((0, "frontend watch", 1), (1, "frontend storybook", 1)))
        status, out, err = self.box.run(r, "svc", "stop", "--ws", "1", "storybook")
        self.assertEqual(status, 0, err)
        [call] = [a for a in r.argvs() if NREPL(a)]
        self.assertEqual(call[-2:], ["3447", "(shadow.cljs.devtools.api/stop-worker :storybook)"])

    def test_a_build_pdv_did_not_add_stays_on_the_server(self):
        # A branch whose recipe differs runs its own watch, whose server builds storybook from its start.
        r = base_runner(windows=windows_text((0, "frontend watch", 1), (1, "frontend storybook", 1)))
        r.on(lambda a: a[-3:-1] == ["test", "-e"] and a[-1].endswith("/.devenv/run/server-build-storybook"),
             returncode=1)
        status, out, err = self.box.run(r, "svc", "stop", "--ws", "1", "storybook")
        self.assertEqual(status, 0, err)
        self.assertFalse([a for a in r.argvs() if NREPL(a)])

    def test_stopping_the_frontend_clears_the_marks_of_its_builds(self):
        r = base_runner(windows=windows_text((0, "frontend watch", 1), (1, "frontend storybook", 1)))
        self.box.run(r, "svc", "stop", "--ws", "1", "frontend")
        self.assertTrue([a for a in r.argvs() if a[-1].startswith("rm -f ") and "server-build-" in a[-1]])

    def test_stopping_the_frontend_leaves_the_server_alone(self):
        r = base_runner(windows=windows_text((0, "frontend watch", 1), (1, "frontend-tests", 1)))
        self.box.run(r, "svc", "stop", "--ws", "1", "frontend")
        self.assertFalse([a for a in r.argvs() if NREPL(a)])

    def test_frontend_tests_run_pdvs_script(self):
        r = base_runner(windows=windows_text((0, "frontend watch", 1)))
        (self.box.workspaces / "ws1" / "frontend" / "scripts").mkdir(parents=True)
        status, out, err = self.box.run(r, "svc", "start", "--ws", "1", "frontend-tests")
        self.assertEqual(status, 0, err)


class InfraFollowsBackendsTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def test_starting_a_backend_without_the_infra_starts_it_first(self):
        r = base_runner(windows=windows_text((0, "frontend watch", 1)))
        r.infra_up = False
        r.on(lambda a: compose_project(a) == "penpotdev-infra" and a[-2:] == ["-q", "postgres"], stdout="pg\n")
        status, out, err = self.box.run(r, "svc", "start", "--ws", "1", "backend")
        self.assertEqual(status, 0, err)
        self.assertIn("starting the shared infra first", err)
        self.assertNotIn("starting the shared infra first", out)
        self.assertTrue(infra_ups(r))

    def test_a_running_infra_is_left_alone(self):
        r = base_runner(windows=windows_text((0, "frontend watch", 1)))
        self.box.run(r, "svc", "start", "--ws", "1", "backend")
        self.assertFalse(infra_ups(r))

    def test_a_frontend_needs_no_infra(self):
        r = base_runner(windows=windows_text((0, "shell", 1)))
        r.infra_up = False
        self.box.run(r, "svc", "start", "--ws", "1", "frontend")
        self.assertFalse(infra_ups(r))

    def test_a_running_infra_still_gets_the_workspaces_test_database(self):
        # Another workspace started the infra; this one was started without a backend.
        r = base_runner(windows=windows_text((0, "frontend watch", 1)))
        status, out, err = self.box.run(r, "svc", "start", "--ws", "1", "backend")
        self.assertEqual(status, 0, err)
        self.assertFalse(infra_ups(r))
        created = r.find(lambda a: any('CREATE DATABASE "penpot_test_ws1"' in x for x in a))
        self.assertTrue(created, r.argvs())
        self.assertTrue(all(c.capture for c in created), "psql's output would reach stdout")
        self.assertIn("creating test database", err)

    def test_an_existing_test_database_is_kept(self):
        r = base_runner(windows=windows_text((0, "frontend watch", 1)))
        r.on(lambda a: any("FROM pg_database" in x for x in a), stdout="1\n")
        status, out, err = self.box.run(r, "svc", "start", "--ws", "1", "backend")
        self.assertEqual(status, 0, err)
        self.assertFalse([a for a in r.argvs() if any("CREATE DATABASE" in x for x in a)])


    def failing_create(self):
        r = base_runner(windows=windows_text((0, "frontend watch", 1)))
        r.on(lambda a: any("CREATE DATABASE" in x for x in a), Result(1, "", "permission denied"))
        return r

    def test_a_test_database_that_cannot_be_made_only_warns_for_the_backend(self):
        status, out, err = self.box.run(self.failing_create(), "svc", "start", "--ws", "1", "backend")
        self.assertEqual(status, 0, err)
        self.assertIn("warning: [ws1] could not create the test database penpot_test_ws1: permission denied", err)

    def test_a_test_database_that_cannot_be_made_stops_the_test_jvm(self):
        status, out, err = self.box.run(self.failing_create(), "svc", "start", "--ws", "1", "testjvm")
        self.assertNotEqual(status, 0)
        self.assertIn("pdv: [ws1] could not create the test database penpot_test_ws1: permission denied\n", err)
        self.assertNotIn("[ws1] [ws1]", err)

class RemoteBackendTest(unittest.TestCase):
    """A workspace started with backend:remote keeps nginx on the deployed backend."""

    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def runner(self, *windows):
        r = base_runner(windows=windows_text(*windows))
        r.on(CONFIG_ENV, stdout="PDV_BACKEND_URI=https://hourly.example\n")
        return r

    def test_a_local_backend_is_refused(self):
        for command in ("start", "ensure", "restart"):
            r = self.runner((0, "frontend watch", 1))
            status, out, err = self.box.run(r, "svc", command, "--ws", "1", "backend")
            self.assertEqual(status, 2, (command, err))
            self.assertIn("takes its backend from https://hourly.example", err)
            self.assertIn("pdv ws start --ws 1 --recreate", err)
            self.assertFalse(infra_ups(r))
            self.assertFalse([a for a in r.argvs() if "new-window" in a])

    def test_other_services_still_start(self):
        r = self.runner((0, "frontend watch", 1))
        status, out, err = self.box.run(r, "svc", "start", "--ws", "1", "exporter")
        self.assertEqual(status, 0, err)


class InfraInContainerTest(unittest.TestCase):
    """Inside the container pdv cannot start the infra: it says how to from the host."""

    def setUp(self):
        self.box = Sandbox(self)
        self.env = {"PDV_IN_CONTAINER": "1"}
        (self.box.checkout / ".devenv").mkdir(exist_ok=True)
        (self.box.checkout / ".devenv" / "config.env").write_text("PDV_WORKSPACE=ws2\n")

    def runner(self, postgres: bool):
        from .test_svc_in_container import in_container_runner
        r = in_container_runner(windows=windows_text((0, "frontend watch", 1)))
        r.on(lambda a: a[:2] == ["timeout", "3"] and "/dev/tcp/postgres/5432" in a[-1],
             returncode=0 if postgres else 1)
        return r

    def test_no_postgres_names_the_host_command(self):
        r = self.runner(postgres=False)
        status, out, err = self.box.run(r, "svc", "start", "backend", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertIn("run `pdv svc start backend --ws 2` on the host", err)
        self.assertFalse(any(a[:1] == ["docker"] for a in r.argvs()))

    def test_a_running_postgres_says_nothing(self):
        status, out, err = self.box.run(self.runner(postgres=True), "svc", "start", "backend", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertNotIn("shared infra", err)

    def psql_says(self, r, stdout):
        r.on(lambda a: a[:1] == ["psql"] and "datname = 'penpot_test_ws2'" in a[-1], stdout=stdout)
        return r

    TEST_DB = {"PENPOT_TEST_DATABASE_URI": "postgresql://postgres/penpot_test_ws2"}

    def test_a_missing_test_database_is_named_for_the_test_jvm(self):
        r = self.psql_says(self.runner(postgres=True), "")
        status, out, err = self.box.run(r, "svc", "start", "testjvm", env={**self.env, **self.TEST_DB})
        self.assertEqual(status, 0, err)
        self.assertIn("the test database penpot_test_ws2 does not exist", err)
        self.assertIn("run `pdv svc start testjvm --ws 2` there", err)

    def test_an_existing_test_database_says_nothing(self):
        r = self.psql_says(self.runner(postgres=True), "1\n")
        status, out, err = self.box.run(r, "svc", "start", "testjvm", env={**self.env, **self.TEST_DB})
        self.assertEqual(status, 0, err)
        self.assertNotIn("test database", err)

    def test_the_backend_alone_does_not_check_the_test_database(self):
        r = self.psql_says(self.runner(postgres=True), "")
        self.box.run(r, "svc", "start", "backend", env={**self.env, **self.TEST_DB})
        self.assertFalse([a for a in r.argvs() if a[:1] == ["psql"]])

    def test_a_frontend_does_not_probe(self):
        r = self.runner(postgres=False)
        self.box.run(r, "svc", "start", "frontend", env=self.env)
        self.assertFalse([a for a in r.argvs() if a[:1] == ["timeout"]])


if __name__ == "__main__":
    unittest.main()


class WsStartRunModeTest(unittest.TestCase):
    """`ws start` refuses exporter:run before it touches the container, as the svc commands do."""

    def setUp(self):
        self.box = Sandbox(self)

    def start(self, *args):
        from .test_ws_start import fresh_runner
        r = fresh_runner()
        r.rules.insert(0, (lambda a: a[-2:] == ["cat", "/etc/nginx/nginx.conf"],
                           Result(0, "location /api { proxy_pass http://127.0.0.1:6060/api; }\n")))
        return r, self.box.run(r, "ws", "start", "--ws", "1", *args)

    def instance_ups(self, r):
        return [a for a in r.argvs() if compose_project(a) not in (None, "penpotdev-infra") and "up" in a]

    def test_a_differing_slot_is_refused_before_the_container_starts(self):
        develop_recipe(self.box.copy(1))
        (self.box.workspaces / "ws1" / "exporter" / "scripts" / "wait-and-start.sh").write_text("other")
        r, (status, out, err) = self.start("--services", "frontend,exporter:run")
        self.assertEqual(status, 2, err)
        self.assertIn("pdv: [ws1] exporter:run copies develop's exporter start", err)
        self.assertFalse(self.instance_ups(r))
        self.assertFalse(infra_ups(r))

    def test_a_matching_slot_starts(self):
        develop_recipe(self.box.copy(1))
        r, (status, out, err) = self.start("--services", "frontend,exporter:run")
        self.assertEqual(status, 0, err)
        self.assertTrue(self.instance_ups(r))

    def test_a_new_copy_is_judged_by_the_checkout_it_copies(self):
        # No ws1 yet: the start would copy the main checkout, whose exporter start differs.
        develop_recipe(self.box.checkout)
        (self.box.checkout / ".git").mkdir(exist_ok=True)
        (self.box.checkout / "exporter" / "scripts" / "wait-and-start.sh").write_text("other")
        r, (status, out, err) = self.start("--services", "frontend,exporter:run")
        self.assertEqual(status, 2, err)
        self.assertFalse((self.box.workspaces / "ws1").exists())


class WsStartInfraTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def start(self, *args):
        from .test_ws_start import fresh_runner
        r = fresh_runner()
        r.rules.insert(0, (lambda a: a[-2:] == ["cat", "/etc/nginx/nginx.conf"],
                           Result(0, "location /api { proxy_pass http://127.0.0.1:6060/api; }\n")))
        status, out, err = self.box.run(r, "ws", "start", "--ws", "1", *args)
        self.assertEqual(status, 0, err)
        return r

    def test_a_start_without_a_local_backend_starts_no_infra(self):
        self.assertFalse(infra_ups(self.start("--services", "frontend")))
        self.assertFalse(infra_ups(self.start("--services", "frontend,backend:remote",
                                              "--backend-uri", "https://hourly.example")))

    def test_a_backend_or_a_test_jvm_starts_the_infra(self):
        self.assertTrue(infra_ups(self.start("--services", "frontend,backend")))
        self.assertTrue(infra_ups(self.start("--services", "testjvm")))
        self.assertTrue(infra_ups(self.start()))


class ServiceMenuTest(unittest.TestCase):
    """The tmux service menu, run with stand-ins for tmux and pdv."""

    def setUp(self):
        import os
        import subprocess
        self.subprocess = subprocess
        self.dir = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.dir)
        self.calls = self.dir / "calls"
        for name, body in (("tmux", 'printf "%s\\0" "$@" >> "$CALLS"; printf "\\n" >> "$CALLS"\n'),
                           ("pdv", 'echo \'[{"name": "frontend", "state": "ready", "mode": "watch"},'
                                   ' {"name": "backend", "state": "stopped"}]\'\n')):
            (self.dir / name).write_text("#!/usr/bin/env bash\n" + body)
            (self.dir / name).chmod(0o755)
        self.env = {**os.environ, "PATH": f"{self.dir}:{os.environ['PATH']}", "CALLS": str(self.calls)}
        self.script = Path(__file__).resolve().parent.parent / "pdv" / "scripts" / "service-menu"

    def menu(self, *args):
        r = self.subprocess.run([str(self.script), *args], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        [line] = [l for l in self.calls.read_text().split("\n") if l]
        return line.split("\0")[:-1]

    def test_lists_each_service_with_its_state(self):
        argv = self.menu("/dev/pts/3")
        self.assertEqual(argv[:4], ["display-menu", "-c", "/dev/pts/3", "-T"])
        self.assertIn("frontend         ready (watch)", argv)
        self.assertIn("backend          stopped", argv)
        self.assertIn(f"run-shell -b '{self.script} /dev/pts/3 backend'", argv)

    def test_a_service_offers_its_actions(self):
        argv = self.menu("/dev/pts/3", "backend")
        labels = argv[5::3]
        self.assertEqual([l.split()[0] for l in labels], ["start", "stop", "restart", "ensure", "logs"])
        self.assertTrue(any(a.startswith("run-shell -b 'pdv svc restart backend") for a in argv))
