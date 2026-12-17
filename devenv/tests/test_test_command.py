"""`pdv test`: the in-container run-tests script with stand-ins, and the command around it."""

import json
import os
import shutil
import subprocess
import tempfile
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from pdv import recipes, services
from pdv.command import PdvError
from pdv.commands import test as test_cmd
from pdv.runner import Result

# Logs "name|args|PENPOT_FLAGS|JDK_JAVA_OPTIONS|cwd"; fails with FAIL_CODE when its call contains FAIL_ON;
# a shadow-cljs compile of :test writes target/tests/test.js.
STUB = """#!/usr/bin/env bash
call="$(basename "$0") $*"
printf '%s|%s|%s|%s|%s\\n' "$(basename "$0")" "$*" "${PENPOT_FLAGS:-}" "${JDK_JAVA_OPTIONS:-}" "$PWD" >> "$CALLS"
if [ -n "${FAIL_ON:-}" ] && [[ "$call" == *"$FAIL_ON"* ]]; then exit "${FAIL_CODE:-1}"; fi
if [[ "$call" == *"shadow-cljs compile test"* ]]; then mkdir -p target/tests && touch target/tests/test.js; fi
exit 0
"""

FRONTEND_WASM = ("resources/public/js/render-wasm.js", "resources/public/js/render-wasm.wasm",
                 "src/app/render_wasm/api/shared.js")


@unittest.skipUnless(shutil.which("bash") and shutil.which("flock"), "needs bash and flock")
class RunTestsScriptTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="pdv-test-"))
        self.addCleanup(shutil.rmtree, self.home)
        self.root = self.home / "penpot"
        recipes.install(self.root)
        self.stubs = self.home / "stubs"
        self.stubs.mkdir()
        for name in ("pnpm", "clojure", "node"):
            self.stub(self.stubs / name)
        for module in ("frontend", "exporter", "backend", "common"):
            (self.root / module / "node_modules").mkdir(parents=True)
        self.stub(self.root / "backend" / "scripts" / "test-repl")
        self.stub(self.root / "scripts" / "run-isolated")
        for f in FRONTEND_WASM:
            (self.root / "frontend" / f).parent.mkdir(parents=True, exist_ok=True)
            (self.root / "frontend" / f).touch()
        self.calls = self.home / "calls"
        self.slots = self.home / "slots"

    def stub(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(STUB)
        path.chmod(0o755)

    def run_tests(self, module, *args, status=0, **env):
        base = {k: v for k, v in os.environ.items()
                if not k.startswith(("PENPOT_DEVENV_", "PDV_TEST_")) and k not in ("PENPOT_FLAGS", "JDK_JAVA_OPTIONS")}
        base.update(PATH=f"{self.stubs}:{os.environ['PATH']}", CALLS=str(self.calls), HOME=str(self.home),
                    PDV_TEST_SLOTS=str(self.slots), **env)
        self.calls.write_text("")
        r = subprocess.run([str(self.root / ".devenv" / "bin" / "run-tests"), str(self.root), module, *args],
                           env=base, capture_output=True, text=True)
        self.assertEqual(r.returncode, status, r.stderr)
        self.stderr = r.stderr
        return [line.split("|") for line in self.calls.read_text().splitlines()]

    def test_frontend_without_its_server_compiles_in_a_jvm_then_runs_each_focus(self):
        calls = self.run_tests("frontend", "--focus", "a-test", "--focus", "b-test/one",
                               PENPOT_DEVENV_TEST_HEAP="1536m")
        self.assertEqual([c[:2] for c in calls], [
            ["clojure", "-M:dev:shadow-cljs compile test"],
            ["node", "target/tests/test.js --focus a-test"],
            ["node", "target/tests/test.js --focus b-test/one"],
        ])
        self.assertEqual(calls[0][3], "-Xmx1536m")
        self.assertEqual(calls[0][4], str(self.root / "frontend"))

    def test_a_missing_renderer_is_built_first(self):
        (self.root / "frontend" / FRONTEND_WASM[2]).unlink()
        calls = self.run_tests("frontend")
        self.assertEqual([c[:2] for c in calls][0], ["pnpm", "run build:wasm"])

    def test_a_failing_test_exits_1_and_a_failed_build_2(self):
        self.run_tests("frontend", status=1, FAIL_ON="node target/tests/test.js")
        calls = self.run_tests("frontend", status=2, FAIL_ON="compile test")
        self.assertNotIn("node", [c[0] for c in calls])

    def test_the_backend_focus_reloads_then_runs_in_the_warm_jvm(self):
        calls = self.run_tests("backend", "--focus", "backend-tests.rpc-test")
        self.assertEqual([c[0] for c in calls], ["test-repl", "test-repl"])
        self.assertTrue(calls[0][1].startswith("eval (let [r (clojure.tools.namespace.repl/refresh)]"))
        self.assertEqual(calls[1][1], "test backend-tests.rpc-test")
        self.assertEqual(calls[1][2], "enable-backend-asserts")

    def test_a_reload_that_fails_exits_2_and_runs_nothing(self):
        calls = self.run_tests("backend", "--focus", "backend-tests.rpc-test", status=2, FAIL_ON="refresh")
        self.assertEqual(len(calls), 1)
        self.assertIn("the reload failed", self.stderr)

    def test_the_whole_backend_suite_runs_isolated(self):
        calls = self.run_tests("backend", PENPOT_FLAGS="enable-x")
        self.assertEqual([c[:2] for c in calls], [["run-isolated", "run --version 18 -- clojure -M:dev:test"]])
        self.assertEqual(calls[0][2], "enable-x enable-backend-asserts")

    def test_an_isolated_focus_passes_it_to_kaocha(self):
        calls = self.run_tests("backend", "--focus", "backend-tests.rpc-test", PDV_TEST_MODE="isolated",
                               PDV_TEST_PG_VERSION="16")
        self.assertEqual(calls[0][1], "run --version 16 -- clojure -M:dev:test --focus backend-tests.rpc-test")

    def test_common_runs_kaocha_then_its_clojurescript_tests(self):
        calls = self.run_tests("common", "--focus", "common-tests.x-test", status=1, FAIL_ON="-M:dev:test --focus")
        self.assertEqual([c[:2] for c in calls], [
            ["clojure", "-M:dev:test --focus common-tests.x-test"],
            ["clojure", "-M:dev:shadow-cljs compile test"],
            ["node", "target/tests/test.js --focus common-tests.x-test"],
        ])

    def test_a_kaocha_focus_that_matches_nothing_fails(self):
        (self.stubs / "clojure").write_text(STUB.replace(
            "exit 0\n", 'echo "WARNING: All 2191 tests were skipped."\nexit 0\n'))
        self.run_tests("common", "--focus", "common-tests.nope", status=1)
        self.assertIn("no test matched --focus common-tests.nope", self.stderr)
        (self.root / "scripts" / "run-isolated").write_text((self.stubs / "clojure").read_text())
        self.run_tests("backend", "--focus", "backend-tests.nope", status=1, PDV_TEST_MODE="isolated")

    def test_a_second_run_in_the_checkout_is_busy(self):
        lock = self.root / ".devenv" / "locks" / "test.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        (self.root / ".devenv" / "locks" / "test.holder").write_text(f"{os.getpid()} 0 frontend\n")
        holder = subprocess.Popen(["flock", str(lock), "sleep", "30"])
        self.addCleanup(lambda: (holder.kill(), holder.wait()))
        self._wait_locked(lock)
        calls = self.run_tests("frontend", status=3)
        self.assertEqual(calls, [])
        self.assertIn("busy: pdv test frontend", self.stderr)
        self.assertIn("--wait", self.stderr)

    def test_no_free_slot_is_busy(self):
        self.slots.mkdir()
        holder = subprocess.Popen(["flock", str(self.slots / "1"), "sleep", "30"])
        self.addCleanup(lambda: (holder.kill(), holder.wait()))
        self._wait_locked(self.slots / "1")
        self.run_tests("frontend", status=3, PENPOT_DEVENV_TEST_MAX_PARALLEL="1")
        self.assertIn("1 test JVMs already run", self.stderr)
        # A second slot lets it through.
        self.run_tests("frontend", PENPOT_DEVENV_TEST_MAX_PARALLEL="2")

    def test_a_focus_that_is_not_an_id_is_refused(self):
        self.assertEqual(self.run_tests("frontend", "--focus", "x; rm -rf /", status=64), [])

    def _wait_locked(self, path):
        for _ in range(100):
            if subprocess.run(["flock", "-n", str(path), "true"]).returncode != 0:
                return
            subprocess.run(["sleep", "0.05"])
        self.fail(f"{path} was never locked")


class CountsTest(unittest.TestCase):
    def test_clojure_test_summaries_add_up(self):
        out = ("Ran 3 tests containing 6 assertions.\n1 failures, 0 errors.\n"
               "Ran 2 tests containing 2 assertions.\n0 failures, 1 errors.\n")
        self.assertEqual(test_cmd.counts(out), {"tests": 5, "assertions": 8, "fail": 1, "error": 1})

    def test_kaocha_summary(self):
        self.assertEqual(test_cmd.counts("12 tests, 40 assertions, 2 errors, 3 failures."),
                         {"tests": 12, "assertions": 40, "fail": 3, "error": 2})
        self.assertEqual(test_cmd.counts("12 tests, 40 assertions, 0 failures."),
                         {"tests": 12, "assertions": 40, "fail": 0, "error": 0})

    def test_the_warm_jvm_result(self):
        self.assertEqual(test_cmd.counts("=> {:test 2, :pass 5, :fail 0, :error 0} (ns: user)"),
                         {"tests": 2, "assertions": 5, "fail": 0, "error": 0})
        self.assertEqual(test_cmd.counts("ExceptionInfo 1 failures, 0 errors in 3 tests"),
                         {"tests": 3, "fail": 1, "error": 0})

    def test_no_summary_gives_no_counts(self):
        self.assertEqual(test_cmd.counts("the :test build failed"), {})


class CommandTest(unittest.TestCase):
    """What `pdv test` sends into the container."""

    def run_test(self, *words, windows=None, watched=None, worktree=None, result=Result(0), status=0):
        inst = types.SimpleNamespace(name="ws5", n=5, source_path=Path("/tmp/none"))
        shell = mock.Mock()
        shell.exec.return_value = result
        checkout = Path("/home/u/penpot-ws1")
        ctx = types.SimpleNamespace(environ={"PENPOT_DEVENV_TEST_HEAP": "2g"}, checkout=checkout,
                                    worktree=checkout / ".worktrees" / worktree if worktree else None,
                                    require_svc=lambda ws: (inst, shell))
        import argparse
        parser = argparse.ArgumentParser()
        test_cmd.arguments(parser)
        args = parser.parse_args(list(words))
        patches = [
            mock.patch.object(services, "windows_by_service", return_value=windows or {}),
            mock.patch.object(services, "recorded_watch", return_value=None),
            mock.patch.object(services, "watched_checkout", return_value=watched),
            mock.patch("pdv.devenv_dir.ensure_layout"),
            mock.patch("pdv.recipes.install"),
            mock.patch("pdv.commands.ws_exec.config_pairs", return_value=[("PENPOT_DEVENV_TEST_MAX_PARALLEL", "3")]),
        ]
        for p in patches:
            p.start()
        out, err = StringIO(), StringIO()
        try:
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(test_cmd.run(ctx, args), status)
        finally:
            for p in patches:
                p.stop()
        self.out = out.getvalue()
        argv = list(shell.exec.call_args.args)
        env = dict(shell.exec.call_args.kwargs["env"])
        return argv[argv.index(test_cmd.SCRIPT):], env

    def test_the_frontend_reuses_its_running_server(self):
        argv, env = self.run_test("frontend", "--focus", "a-test",
                                  windows={"frontend": [1]}, watched="/home/penpot/penpot")
        self.assertEqual(argv, [test_cmd.SCRIPT, "/home/penpot/penpot", "frontend", "--focus", "a-test"])
        self.assertEqual(env["PDV_TEST_SERVER"], "1")
        self.assertEqual(env["PENPOT_DEVENV_TEST_HEAP"], "2g")
        self.assertEqual(env["PENPOT_DEVENV_TEST_MAX_PARALLEL"], "3")

    def test_without_the_watcher_the_frontend_compiles_in_a_jvm(self):
        _, env = self.run_test("frontend")
        self.assertEqual(env["PDV_TEST_SERVER"], "0")

    def test_a_worktree_tests_itself_and_not_on_the_main_server(self):
        argv, env = self.run_test("frontend", worktree="fix-x", windows={"frontend": [1]},
                                  watched="/home/penpot/penpot")
        self.assertEqual(argv[1], "/home/penpot/penpot/.worktrees/fix-x")
        self.assertEqual(env["PDV_TEST_SERVER"], "0")

    def test_a_worktree_the_watch_moved_to_uses_the_server(self):
        _, env = self.run_test("frontend", worktree="fix-x", windows={"frontend": [1]},
                               watched="/home/penpot/penpot/.worktrees/fix-x")
        self.assertEqual(env["PDV_TEST_SERVER"], "1")

    def test_the_exporter_server_serves_only_the_workspace_checkout(self):
        _, env = self.run_test("exporter", windows={"exporter": [1]})
        self.assertEqual(env["PDV_TEST_SERVER"], "1")
        _, env = self.run_test("exporter", worktree="fix-x", windows={"exporter": [1]})
        self.assertEqual(env["PDV_TEST_SERVER"], "0")

    def test_backend_modes(self):
        self.assertEqual(self.run_test("backend")[1]["PDV_TEST_MODE"], "default")
        _, env = self.run_test("backend", "--isolated", "--postgres-version", "16")
        self.assertEqual((env["PDV_TEST_MODE"], env["PDV_TEST_PG_VERSION"]), ("isolated", "16"))
        self.assertEqual(self.run_test("backend", "--warm", "--wait")[1]["PDV_TEST_WAIT"], "1")

    def test_backend_flags_on_another_module_are_refused(self):
        with self.assertRaises(PdvError) as e:
            self.run_test("frontend", "--isolated")
        self.assertEqual(e.exception.status, 64)

    def test_json_reports_the_result(self):
        result = Result(1, stdout="Ran 4 tests containing 9 assertions.\n1 failures, 0 errors.\n")
        self.run_test("common", "--json", result=result, status=1)
        report = json.loads(self.out)
        self.assertEqual({k: report[k] for k in ("module", "status", "exit", "tests", "fail", "compiler")},
                         {"module": "common", "status": "failed", "exit": 1, "tests": 4, "fail": 1,
                          "compiler": "jvm"})


if __name__ == "__main__":
    unittest.main()
