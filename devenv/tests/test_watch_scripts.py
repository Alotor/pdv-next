"""pdv's watch scripts, run with stand-ins for pnpm, clojure and start-dev that log their calls."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from pdv import readiness, recipes

STUB = """#!/usr/bin/env bash
printf '%s|%s|%s\\n' "$(basename "$0")" "$*" "${JAVA_OPTS:-}/${JDK_JAVA_OPTIONS:-}" >> "$CALLS"
"""


def nrepl_stub(lines, value=":ok"):
    """An nrepl-eval that logs its call, prints `lines` and the value and, with --follow, writes
    its result file (status 0, the value, then what it printed), as the real one does."""
    text = "".join(f"{line}\\n" for line in lines + [value])
    return ("#!/usr/bin/env bash\n"
            'result=""\n'
            'if [ "$1" = --follow ]; then result=$2; shift 2; fi\n'
            "printf '%s|%s|%s\\n' nrepl-eval \"$*\" / >> \"$CALLS\"\n"
            f"printf '{text}'\n"
            f'if [ -n "$result" ]; then printf \'0\\n{value}\\n{text}\' > "$result"; fi\n')


@unittest.skipUnless(shutil.which("bash") and shutil.which("sha256sum"), "needs bash and sha256sum")
class WatchScriptTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="pdv-watch-"))
        self.addCleanup(shutil.rmtree, self.root)
        recipes.install(self.root)
        stubs = self.root / "stubs"
        stubs.mkdir()
        for name in ("pnpm", "clojure", "curl", "nodemon"):
            (stubs / name).write_text(STUB)
            (stubs / name).chmod(0o755)
        (stubs / "nrepl-eval").write_text(nrepl_stub([]))
        (stubs / "nrepl-eval").chmod(0o755)
        for module in ("frontend", "exporter", "backend", "common", "render-wasm"):
            (self.root / module).mkdir()
        (self.root / "backend" / "scripts").mkdir()
        (self.root / "backend" / "scripts" / "start-dev").write_text(STUB)
        (self.root / "backend" / "scripts" / "start-dev").chmod(0o755)
        (self.root / "frontend" / "deps.edn").write_text("{}")
        self.calls = self.root / "calls"
        self.stubs = stubs

    def run_script(self, name, *args, cwd, **env):
        base = {k: v for k, v in os.environ.items()
                if not k.startswith("PENPOT_DEVENV_") and k not in ("JAVA_OPTS", "JDK_JAVA_OPTIONS")}
        base.update(PATH=f"{self.stubs}:{os.environ['PATH']}", CALLS=str(self.calls), **env)
        self.calls.write_text("")
        r = subprocess.run([str(self.root / ".devenv" / "bin" / name), *args], cwd=self.root / cwd,
                           env=base, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 0, r.stderr)
        return [line.split("|") for line in self.calls.read_text().splitlines()]

    def test_unset_the_frontend_watch_does_what_develops_does(self):
        calls = self.run_script("frontend-watch", "app", cwd="frontend")
        self.assertEqual([c[:2] for c in calls], [
            ["pnpm", "install"],
            ["pnpm", "run clear:shadow-cache"],
            ["pnpm", "run clear:wasm"],
            ["pnpm", "run build:wasm"],
            ["pnpm", "exec concurrently --kill-others-on-fail pnpm run watch:app:assets "
                     "clojure -M:dev:shadow-cljs watch main worker storybook pnpm run watch:app:libs"],
        ])
        self.assertFalse((self.root / ".devenv" / "run").exists())

    def test_pdvs_settings_shape_the_frontend_watch(self):
        settings = dict(PENPOT_DEVENV_SERVICES="frontend,backend", PENPOT_DEVENV_FRONTEND_HEAP="1152m",
                        PENPOT_DEVENV_FRONTEND_JVM_OPTS="-XX:+UseG1GC", PENPOT_DEVENV_WATCH_INSTALL="false",
                        PENPOT_DEVENV_CLEAN_CACHE="auto", JAVA_OPTS="-Dmine=1")
        calls = self.run_script("frontend-watch", "app", cwd="frontend", **settings)
        self.assertEqual([c[1] for c in calls][:3], ["run clear:shadow-cache", "run clear:wasm", "run build:wasm"])
        self.assertIn("watch main worker pnpm", calls[-1][1])
        self.assertEqual(calls[-1][2], "-Xmx1152m -XX:+UseG1GC -Dmine=1/")
        # The second start finds the stamps and keeps both caches; the renderer is still built.
        calls = self.run_script("frontend-watch", "app", cwd="frontend", **settings)
        self.assertEqual([c[1] for c in calls][:1], ["run build:wasm"])
        # A changed dependency file clears that cache alone.
        (self.root / "frontend" / "deps.edn").write_text("{:changed true}")
        calls = self.run_script("frontend-watch", "app", cwd="frontend", **settings)
        self.assertEqual([c[1] for c in calls][:2], ["run clear:shadow-cache", "run build:wasm"])

    def test_the_tests_target_adds_its_build_to_the_server(self):
        calls = self.run_script("frontend-watch", "tests", cwd="frontend", PENPOT_DEVENV_WATCH_INSTALL="false",
                                PDV_NREPL_EVAL=str(self.stubs / "nrepl-eval"))
        self.assertEqual([c[:2] for c in calls], [
            ["curl", "-s -o /dev/null http://127.0.0.1:3448"],
            ["nrepl-eval", "3447 (do (shadow.cljs.devtools.api/watch :test) "
                           "(shadow.cljs.devtools.api/watch-compile! :test))"],
            ["nodemon", "-C -d 2 -w target/tests --exec node target/tests/test.js"]])

    def eval_stub(self, value):
        """An nrepl-eval that prints what watch-compile! printed and returned, and exits 0."""
        path = self.stubs / f"nrepl-eval-{value.strip(':')}"
        lines = ["[:storybook] Compiling ..."]
        if value == ":error":
            lines += ["[:storybook] Build failure:", "------ ERROR ------",
                      " File: /home/penpot/penpot/frontend/src/app/main/ui/ds/helpers.cljs:20:1"]
        else:
            lines += ["[:storybook] Build completed. (585 files, 5 compiled, 0 warnings, 12.26s)"]
        path.write_text(nrepl_stub(lines, value))
        path.chmod(0o755)
        return str(path)

    def storybook_output(self, value):
        env = {k: v for k, v in os.environ.items() if not k.startswith("PENPOT_DEVENV_")}
        env.update(PATH=f"{self.stubs}:{os.environ['PATH']}", CALLS=str(self.calls),
                   PENPOT_DEVENV_WATCH_INSTALL="false", PDV_NREPL_EVAL=self.eval_stub(value),
                   PENPOT_DEVENV_SERVICES="frontend,storybook")
        # One stream, in order, as the window's pane and log have it.
        r = subprocess.run([str(self.root / ".devenv" / "bin" / "frontend-watch"), "storybook"],
                           cwd=self.root / "frontend", env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        return r.stdout

    def test_a_server_that_never_answers_does_not_end_the_window(self):
        # A cold first start can keep the server down past the wait: storybook goes on, as develop's.
        quick = self.root / "quick"
        quick.mkdir()
        for name, body in (("seq", 'echo 1'), ("sleep", 'true'), ("curl", 'exit 7')):
            (quick / name).write_text(f"#!/usr/bin/env bash\n{body}\n")
            (quick / name).chmod(0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith("PENPOT_DEVENV_")}
        env.update(PATH=f"{quick}:{self.stubs}:{os.environ['PATH']}", CALLS=str(self.calls),
                   PENPOT_DEVENV_WATCH_INSTALL="false")
        self.calls.write_text("")
        r = subprocess.run([str(self.root / ".devenv" / "bin" / "frontend-watch"), "storybook"],
                           cwd=self.root / "frontend", env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("after ten minutes; going on", r.stdout)
        self.assertIn("storybook dev -p 3451", self.calls.read_text())

    def test_a_plain_start_leaves_storybook_to_the_server(self):
        # Unset, the app's server builds :storybook from its start, as develop's does.
        calls = self.run_script("frontend-watch", "storybook", cwd="frontend", PENPOT_DEVENV_WATCH_INSTALL="false",
                                PDV_NREPL_EVAL=str(self.stubs / "nrepl-eval"))
        self.assertEqual([c[0] for c in calls], ["curl", "pnpm", "pnpm"])
        self.assertFalse((self.root / ".devenv" / "run" / "server-build-storybook").exists())

    def test_output_after_the_value_does_not_turn_ok_into_a_failure(self):
        # The result file names the value on its own line: what is printed after it does not matter.
        stub = self.stubs / "nrepl-eval-late"
        stub.write_text(nrepl_stub(["[:storybook] Build completed. (1 files)"]).replace(
            "> \"$result\"; fi", "> \"$result\"; printf 'late output\\n' >> \"$result\"; fi"))
        stub.chmod(0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith("PENPOT_DEVENV_")}
        env.update(PATH=f"{self.stubs}:{os.environ['PATH']}", CALLS=str(self.calls),
                   PENPOT_DEVENV_WATCH_INSTALL="false", PDV_NREPL_EVAL=str(stub),
                   PENPOT_DEVENV_SERVICES="frontend,storybook")
        r = subprocess.run([str(self.root / ".devenv" / "bin" / "frontend-watch"), "storybook"],
                           cwd=self.root / "frontend", env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True)
        self.assertEqual(readiness.last_shadow_builds(r.stdout)["storybook"].status, "ok", r.stdout)

    def test_the_wait_for_a_long_compile_is_not_traced(self):
        # A cold compile takes minutes; its wait must not fill the window with trace lines.
        stub = self.stubs / "nrepl-eval-slow"
        stub.write_text(nrepl_stub([]).replace('result=""\n', 'result=""\nsleep 3\n', 1))
        stub.chmod(0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith("PENPOT_DEVENV_")}
        env.update(PATH=f"{self.stubs}:{os.environ['PATH']}", CALLS=str(self.calls),
                   PENPOT_DEVENV_WATCH_INSTALL="false", PDV_NREPL_EVAL=str(stub),
                   PENPOT_DEVENV_SERVICES="frontend,storybook")
        r = subprocess.run([str(self.root / ".devenv" / "bin" / "frontend-watch"), "storybook"],
                           cwd=self.root / "frontend", env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("kill -0", r.stdout)
        self.assertNotIn("+ sleep 1", r.stdout)

    def test_a_compile_that_returns_ok_is_completed(self):
        builds = readiness.last_shadow_builds(self.storybook_output(":ok"))
        self.assertEqual(builds["storybook"].status, "ok")

    def test_a_compile_that_returns_error_ends_with_a_failure_and_storybook_starts(self):
        # watch-compile! returns :error and the evaluation succeeds (seen live on ws5, 2026-12-21).
        out = self.storybook_output(":error")
        build = readiness.last_shadow_builds(out)["storybook"]
        self.assertEqual(build.status, "failed")
        self.assertEqual(build.error, "File: /home/penpot/penpot/frontend/src/app/main/ui/ds/helpers.cljs:20:1")
        self.assertNotIn("Build completed. (on the app", out)
        self.assertIn("storybook dev -p 3451", self.calls.read_text())

    def test_an_added_build_is_marked_and_a_new_server_clears_the_marks(self):
        run = self.root / ".devenv" / "run"
        self.run_script("frontend-watch", "storybook", cwd="frontend", PENPOT_DEVENV_WATCH_INSTALL="false",
                        PDV_NREPL_EVAL=str(self.stubs / "nrepl-eval"), PENPOT_DEVENV_SERVICES="frontend,storybook")
        self.assertTrue((run / "server-build-storybook").exists())
        self.run_script("frontend-watch", "app", cwd="frontend", PENPOT_DEVENV_WATCH_INSTALL="false",
                        PENPOT_DEVENV_SERVICES="frontend,storybook")
        self.assertFalse((run / "server-build-storybook").exists())

    def test_a_selection_leaves_storybook_to_its_service(self):
        calls = self.run_script("frontend-watch", "app", cwd="frontend", PENPOT_DEVENV_WATCH_INSTALL="false",
                                PENPOT_DEVENV_SERVICES="frontend,storybook")
        self.assertIn("watch main worker pnpm", calls[-1][1])

    def test_wasm_build_false_keeps_the_renderer_output(self):
        calls = self.run_script("frontend-watch", "app", cwd="frontend", PENPOT_DEVENV_WASM_BUILD="false",
                                PENPOT_DEVENV_WATCH_INSTALL="false")
        self.assertNotIn("run clear:wasm", [c[1] for c in calls])
        self.assertNotIn("run build:wasm", [c[1] for c in calls])

    def test_the_storybook_target_runs_its_step(self):
        calls = self.run_script("frontend-watch", "storybook", cwd="frontend", PENPOT_DEVENV_WATCH_INSTALL="false",
                                PDV_NREPL_EVAL=str(self.stubs / "nrepl-eval"),
                                PENPOT_DEVENV_SERVICES="frontend,storybook")
        self.assertEqual([c[:2] for c in calls], [
            ["curl", "-s -o /dev/null http://127.0.0.1:3448"],
            ["nrepl-eval", "3447 (do (shadow.cljs.devtools.api/watch :storybook) "
                           "(shadow.cljs.devtools.api/watch-compile! :storybook))"],
            ["pnpm", "run build:storybook:assets"],
            ["pnpm", "exec concurrently --kill-others-on-fail storybook dev -p 3451 -h 0.0.0.0 --no-open "
                     "node ./scripts/watch-storybook.js"]])

    def test_wasm_build_auto_builds_only_a_missing_renderer(self):
        def builds():
            calls = self.run_script("frontend-watch", "app", cwd="frontend", PENPOT_DEVENV_WASM_BUILD="auto",
                                    PENPOT_DEVENV_WATCH_INSTALL="false", PENPOT_DEVENV_CLEAN_CACHE="never")
            return ["pnpm", "run build:wasm"] in [c[:2] for c in calls]
        self.assertTrue(builds())
        front = self.root / "frontend"
        for rel in ("resources/public/js/render-wasm.js", "resources/public/js/render-wasm.wasm",
                    "src/app/render_wasm/api/shared.js"):
            (front / rel).parent.mkdir(parents=True, exist_ok=True)
            (front / rel).write_text("x")
        self.assertFalse(builds())

    def test_the_exporter_watch(self):
        calls = self.run_script("exporter-watch", cwd="exporter")
        self.assertEqual([c[:2] for c in calls], [["pnpm", "run build:wasm"], ["pnpm", "run clear:shadow-cache"],
                                                  ["clojure", "-M:dev:shadow-cljs watch main"]])
        calls = self.run_script("exporter-watch", cwd="exporter", PENPOT_DEVENV_EXPORTER_HEAP="1152m",
                                PENPOT_DEVENV_EXPORTER_JVM_OPTS="-XX:+UseShenandoahGC",
                                PENPOT_DEVENV_CLEAN_CACHE="never")
        self.assertEqual([c[:2] for c in calls], [["pnpm", "run build:wasm"],
                                                  ["clojure", "-M:dev:shadow-cljs watch main"]])
        self.assertEqual(calls[-1][2], "-Xmx1152m -XX:+UseShenandoahGC/")

    def test_a_failed_cache_clear_names_fix_permissions(self):
        (self.stubs / "pnpm").write_text(STUB + '[ "$*" = "run clear:shadow-cache" ] && exit 1\nexit 0\n')
        for name, cwd in (("exporter-watch", "exporter"), ("frontend-watch", "frontend")):
            env = {**os.environ, "PATH": f"{self.stubs}:{os.environ['PATH']}", "CALLS": str(self.calls),
                   "PENPOT_DEVENV_WATCH_INSTALL": "false"}
            r = subprocess.run([str(self.root / ".devenv" / "bin" / name), "app"], cwd=self.root / cwd,
                               env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, name)
            self.assertIn("pdv svc fix-permissions", r.stderr)

    def test_the_backend_start_passes_its_jvm_settings_to_the_launcher(self):
        [call] = self.run_script("backend-start", cwd="backend")
        self.assertEqual(call[2], "/")
        [call] = self.run_script("backend-start", cwd="backend", PENPOT_DEVENV_BACKEND_HEAP="2g",
                                 PENPOT_DEVENV_BACKEND_JVM_OPTS="-XX:+UseZGC")
        self.assertEqual(call[2], "/-Xmx2g -XX:+UseZGC")
        [call] = self.run_script("backend-start", cwd="backend", PENPOT_DEVENV_BACKEND_JVM_OPTS="-XX:+UseZGC")
        self.assertEqual(call[2], "/-XX:+UseZGC")


    def flags_start(self, **env):
        """backend-start with an _env and a clojure that logs PENPOT_FLAGS."""
        scripts = self.root / "backend" / "scripts"
        (scripts / "_env").write_text('export PENPOT_FLAGS="$PENPOT_FLAGS base-a enable-backend-asserts"\n'
                                      "setup_s3_bucket() { echo bucket >> \"$CALLS\"; }\n")
        (self.stubs / "clojure").write_text('#!/usr/bin/env bash\n'
                                            'printf \'clojure|%s|%s\\n\' "$*" "$PENPOT_FLAGS" >> "$CALLS"\n')
        return self.run_script("backend-start", cwd="backend", **env)

    def test_the_backend_start_is_develops_with_nothing_set(self):
        calls = self.flags_start(PENPOT_FLAGS="enable-mcp")
        self.assertEqual(calls, [["bucket"],
                                 ["clojure", "-A:jmx-remote -A:dev -M -m app.main",
                                  "enable-mcp base-a enable-backend-asserts"]])

    def test_configured_flags_come_after_envs_and_before_env_local(self):
        calls = self.flags_start(PENPOT_FLAGS="disable-backend-asserts",
                                 PENPOT_DEVENV_FLAGS="disable-backend-asserts")
        # Each flag's last word alone: the backend reads them into a set, which keeps no order.
        self.assertEqual(calls[-1][2], "base-a disable-backend-asserts")
        (self.root / "backend" / "scripts" / "_env.local").write_text(
            'export PENPOT_FLAGS="$PENPOT_FLAGS enable-local"\n')
        calls = self.flags_start(PENPOT_DEVENV_FLAGS="disable-backend-asserts")
        self.assertEqual(calls[-1][2], "base-a disable-backend-asserts enable-local")

    def database_start(self, exists="", *args, **env):
        """backend-start with a psql that logs its calls and answers `exists` to the lookup."""
        (self.stubs / "psql").write_text(
            '#!/usr/bin/env bash\n'
            'printf \'psql|%s|%s\\n\' "$*" "$(cat 2>/dev/null | tr \'\\n\' \' \')" >> "$CALLS"\n'
            f'case "$*" in *pg_database*) printf \'{exists}\' ;; esac\n')
        (self.stubs / "psql").chmod(0o755)
        seed = self.root / ".devenv" / "bin" / "db-seed"
        seed.write_text('#!/usr/bin/env bash\necho "db-seed|$PENPOT_DEVENV_DATABASE|" >> "$CALLS"\n')
        return self.run_script("backend-start", *args, cwd="backend", **env)

    def test_no_database_runs_no_db_step(self):
        calls = self.database_start()
        self.assertNotIn("psql", [c[0] for c in calls])
        self.assertNotIn("db-seed", [c[0] for c in calls])

    def wait_for_seed(self):
        import time
        for _ in range(50):
            if "db-seed|" in self.calls.read_text():
                return
            time.sleep(0.05)

    def test_a_missing_database_is_made_before_the_backend(self):
        calls = self.database_start("", PENPOT_DEVENV_DATABASE="penpot_ws2", PENPOT_TENANT="devenv-ws2")
        self.wait_for_seed()
        calls = [line.split("|") for line in self.calls.read_text().splitlines()]
        psql = [c for c in calls if c[0] == "psql"]
        self.assertTrue(any("CREATE DATABASE penpot_ws2" in c[1] for c in psql))
        meta = next(c for c in psql if c[1].startswith("-XAtq -v ON_ERROR_STOP=1 -d penpot_ws2"))
        self.assertIn("CREATE TABLE devenv_meta", meta[2])
        self.assertIn("'workspace', 'devenv-ws2'", meta[2])
        names = [c[0] for c in calls]
        self.assertLess(max(i for i, c in enumerate(names) if c == "psql"), names.index("clojure"))
        self.assertIn(["db-seed", "penpot_ws2", ""], calls)

    def test_an_existing_database_is_used_as_it_is(self):
        self.database_start("1", PENPOT_DEVENV_DATABASE="ws2_scratch")
        calls = [line.split("|") for line in self.calls.read_text().splitlines()]
        self.assertFalse(any("CREATE" in c[1] or "CREATE" in c[2] for c in calls if c[0] == "psql"))

    def test_the_branchs_start_dev_gets_the_database_too(self):
        self.database_start("1", "--branch", PENPOT_DEVENV_DATABASE="ws2_scratch")
        names = [line.split("|")[0] for line in self.calls.read_text().splitlines()]
        self.assertIn("psql", names)
        self.assertEqual(names[-1] if names[-1] != "db-seed" else names[-2], "start-dev")

    def test_db_ensure_refuses_a_name_that_is_not_a_workspaces(self):
        for name in ("penpot", "penpot_test_ws2", "Bad-Name"):
            r = subprocess.run([str(self.root / ".devenv" / "bin" / "db-ensure")],
                               env={**os.environ, "PENPOT_DEVENV_DATABASE": name, "PATH": f"{self.stubs}:/usr/bin:/bin",
                                    "CALLS": str(self.calls)}, capture_output=True, text=True,
                               stdin=subprocess.DEVNULL, timeout=20)
            self.assertEqual(r.returncode, 2, name)

    def test_branch_runs_the_branchs_start_dev(self):
        [call] = self.run_script("backend-start", "--branch", cwd="backend", PENPOT_DEVENV_BACKEND_HEAP="2g")
        self.assertEqual(call[0], "start-dev")
        self.assertEqual(call[2], "/-Xmx2g")


if __name__ == "__main__":
    unittest.main()
