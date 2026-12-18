"""`pdv serve`: finding the checkout, the build, and when the frontend window moves."""

import types
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from pdv import recipes, serve, services
from pdv.command import PdvError
from pdv.commands import serve as serve_cmd
from pdv.runner import Result

MAIN = "/home/penpot/penpot"
WT = "/home/penpot/workdir/worktrees/feature-x"


class Shell:
    """Answers `test -e PATH`, `cat PATH` and anything else from tables; records each argv."""

    def __init__(self, exists=(), files=None, fail=()):
        self.exists = set(exists)
        self.files = files or {}
        self.fail = fail
        self.calls = []

    def exec(self, *command, env=(), capture=False, **_):
        self.calls.append((command, list(env)))
        if command[:2] == ("test", "-e"):
            return Result(0 if command[2] in self.exists else 1)
        if command[:2] == ("test", "-x"):
            return Result(0 if command[2] in self.exists else 1)
        if command[0] == "cat":
            text = self.files.get(command[1])
            return Result(0, text) if text is not None else Result(1)
        if any(word in command for word in self.fail):
            return Result(1, "", "it broke")
        return Result(0, "")


class ResolveTest(unittest.TestCase):
    def test_penpot_is_the_workspace_checkout(self):
        shell = Shell(exists={f"{MAIN}/.git"})
        self.assertEqual(serve.resolve(shell, "penpot"), MAIN)

    def test_a_workdir_checkout_comes_before_a_worktree_of_that_name(self):
        shell = Shell(exists={"/home/penpot/workdir/feature-x/.git", f"{WT}/.git"})
        self.assertEqual(serve.resolve(shell, "feature-x"), "/home/penpot/workdir/feature-x")

    def test_a_worktree(self):
        shell = Shell(exists={f"{WT}/.git"})
        self.assertEqual(serve.resolve(shell, "feature-x"), WT)

    def test_a_worktree_in_the_checkout_comes_last(self):
        inside = f"{MAIN}/.worktrees/feature-x"
        self.assertEqual(serve.resolve(Shell(exists={f"{inside}/.git"}), "feature-x"), inside)
        self.assertEqual(serve.resolve(Shell(exists={f"{inside}/.git", f"{WT}/.git"}), "feature-x"), WT)

    def test_no_checkout_names_the_places_looked(self):
        with self.assertRaises(PdvError) as raised:
            serve.resolve(Shell(), "feature-x")
        self.assertIn("/home/penpot/workdir/worktrees/feature-x", str(raised.exception))

    def test_a_name_with_a_slash_is_refused_before_looking(self):
        shell = Shell()
        with self.assertRaises(PdvError):
            serve.resolve(shell, "../etc")
        self.assertEqual(shell.calls, [])


class ServedTest(unittest.TestCase):
    def test_read_from_the_active_configuration(self):
        shell = Shell(files={serve.ACTIVE_CONF: f'set $penpot_checkout "{WT}";\n'})
        self.assertEqual(serve.served(shell), WT)

    def test_the_image_default_has_no_quotes(self):
        shell = Shell(files={serve.ACTIVE_CONF: f"set $penpot_checkout {MAIN};\n"})
        self.assertEqual(serve.served(shell), MAIN)

    def test_an_image_without_the_file_cannot_say(self):
        self.assertIsNone(serve.served(Shell()))

    def test_describe_names_a_watch_elsewhere(self):
        shell = Shell(files={serve.ACTIVE_CONF: f'set $penpot_checkout "{WT}";'})
        with mock.patch.object(services, "watched_checkout", return_value=WT):
            self.assertEqual(serve.describe(shell), f"served: {WT}; the frontend watch runs in {WT}")


class SelectTest(unittest.TestCase):
    """select-worktree, then a wait until nginx's workers are new ones."""

    def shell(self, generations, fail=False):
        shell = Shell(fail=("bash",) if fail else ())
        lists = iter(generations)
        last = [generations[-1]]

        def exec_(*command, env=(), capture=False, **_):
            shell.calls.append((command, list(env)))
            if command[0] == "ps":
                pids = next(lists, last[0])
                return Result(0, "".join(f"{p} nginx: worker process\n" for p in pids)
                              + "1 nginx: master process\n")
            if fail and "bash" in command:
                return Result(1, "", "No valid checkout found for 'x'.")
            return Result(0, "")
        shell.exec = exec_
        return shell

    def test_runs_pdvs_copy_as_penpot(self):
        shell = self.shell([["10"], ["20"]])
        serve.select(shell, "feature-x")
        command = next(c for c, _ in shell.calls if "bash" in c)
        self.assertEqual(command, ("sudo", "-EH", "-u", "penpot", "bash",
                                   f"{recipes.CONTAINER_BIN}/select-worktree", "feature-x"))

    def test_waits_for_the_old_workers_to_go(self):
        shell = self.shell([["10", "11"], ["10", "21"], ["20", "21"]])
        serve.select(shell, "feature-x")
        self.assertEqual(sum(1 for c, _ in shell.calls if c[0] == "ps"), 3)

    def test_gives_up_waiting_after_the_limit(self):
        shell = self.shell([["10"]])
        serve.select(shell, "feature-x", wait=0.3)

    def test_a_refused_checkout_raises(self):
        with self.assertRaises(PdvError) as raised:
            serve.select(self.shell([["10"]], fail=True), "x")
        self.assertIn("No valid checkout", str(raised.exception))

    def test_workers_shutting_down_are_left_out(self):
        shell = Shell()
        shell.exec = lambda *c, **k: Result(0, "10 nginx: worker process is shutting down\n"
                                               "11 nginx: worker process\n")
        self.assertEqual(serve.workers(shell), {"11"})


class RecipeTest(unittest.TestCase):
    def package(self, steps):
        return '{"scripts": ' + __import__("json").dumps(steps) + "}"

    def develop(self):
        steps = {**recipes.FRONTEND_STEPS, **{n: "x" for n in recipes.FRONTEND_CALLED + recipes.BUILD_CALLED}}
        return {f"{WT}/frontend/scripts/watch": recipes.FRONTEND_WATCH,
                f"{WT}/frontend/package.json": self.package(steps)}

    def test_develop_recipe_passes(self):
        serve.check_recipe(Shell(files=self.develop()), WT, watcher=False)

    def test_a_missing_build_step_refuses_the_build_but_not_the_watcher(self):
        files = self.develop()
        steps = {**recipes.FRONTEND_STEPS, **{n: "x" for n in recipes.FRONTEND_CALLED}}
        files[f"{WT}/frontend/package.json"] = self.package(steps)
        serve.check_recipe(Shell(files=files), WT, watcher=True)
        with self.assertRaises(PdvError) as raised:
            serve.check_recipe(Shell(files=files), WT, watcher=False)
        self.assertIn("build:app:assets (missing)", str(raised.exception))


class BuildTest(unittest.TestCase):
    def test_runs_the_installed_script_as_penpot_with_the_settings(self):
        shell = Shell()
        serve.build(shell, WT, [("PENPOT_DEVENV_FRONTEND_HEAP", "1g")])
        command, env = shell.calls[-1]
        self.assertEqual(command[:4], ("sudo", "-EH", "-u", "penpot"))
        self.assertEqual(command[-2:], (f"{recipes.CONTAINER_BIN}/frontend-build", WT))
        self.assertIn(("PENPOT_DEVENV_FRONTEND_HEAP", "1g"), env)

    def test_prepare_only(self):
        shell = Shell()
        serve.build(shell, WT, [], prepare_only=True)
        self.assertEqual(shell.calls[-1][0][-2:], ("--prepare", WT))

    def test_a_failed_build_raises(self):
        with self.assertRaises(PdvError):
            serve.build(Shell(fail=("bash",)), WT, [])


class StartLinesTest(unittest.TestCase):
    def test_another_checkout_watches_there_without_install_or_renderer(self):
        lines = services.start_lines("frontend", {}, None, WT)
        self.assertEqual(lines[0], f"cd {WT}/frontend")
        self.assertIn("PENPOT_DEVENV_WATCH_INSTALL=false", lines[1])
        self.assertIn("PENPOT_DEVENV_WASM_BUILD=false", lines[1])
        self.assertTrue(lines[1].endswith("frontend-watch app"))


class CommandTest(unittest.TestCase):
    """Which steps `pdv serve NAME` runs, from where the frontend window is."""

    def run_serve(self, name, *, watcher=False, watched=MAIN, resolved=WT):
        inst = types.SimpleNamespace(name="ws5", n=5, source_path=Path("/tmp/none"))
        ctx = types.SimpleNamespace(environ={"PENPOT_DEVENV_FRONTEND_HEAP": "1g"},
                                    require_svc=lambda ws: (inst, object()))
        args = types.SimpleNamespace(ws=None, name=name, watcher=watcher)
        steps = []
        patches = [
            mock.patch.object(serve, "available", return_value=True),
            mock.patch.object(serve, "resolve", return_value=resolved),
            mock.patch.object(serve, "check_recipe"),
            mock.patch.object(serve, "build", side_effect=lambda s, c, e, prepare_only=False:
                              steps.append(("prepare" if prepare_only else "build", c))),
            mock.patch.object(serve, "restart_frontend", side_effect=lambda s, e, src, c:
                              steps.append(("watch", c or MAIN))),
            mock.patch.object(serve, "select", side_effect=lambda s, n: steps.append(("select", n))),
            mock.patch.object(services, "watched_checkout", return_value=watched),
            mock.patch.object(services, "recorded_watch", return_value=None),
            mock.patch("pdv.devenv_dir.ensure_layout"),
            mock.patch("pdv.recipes.install"),
            mock.patch("pdv.commands.ws_exec.config_pairs", return_value=[]),
        ]
        for p in patches:
            p.start()
        try:
            with redirect_stdout(StringIO()):
                self.assertEqual(serve_cmd.run(ctx, args), 0)
        finally:
            for p in patches:
                p.stop()
        return steps

    def test_a_build_leaves_the_frontend_window_alone(self):
        self.assertEqual(self.run_serve("feature-x"), [("build", WT), ("select", "feature-x")])

    def test_a_watcher_moves_the_frontend_window(self):
        self.assertEqual(self.run_serve("feature-x", watcher=True),
                         [("prepare", WT), ("watch", WT), ("select", "feature-x")])

    def test_serving_penpot_brings_the_window_back(self):
        self.assertEqual(self.run_serve("penpot", watched=WT, resolved=MAIN),
                         [("watch", MAIN), ("select", "penpot")])

    def test_serving_penpot_when_home_only_selects(self):
        self.assertEqual(self.run_serve("penpot", resolved=MAIN), [("select", "penpot")])

    def test_a_build_of_another_checkout_brings_a_moved_window_back(self):
        other = "/home/penpot/workdir/worktrees/other"
        self.assertEqual(self.run_serve("other", watched=WT, resolved=other),
                         [("build", other), ("watch", MAIN), ("select", "other")])

    def test_the_watched_checkout_again_only_selects(self):
        self.assertEqual(self.run_serve("feature-x", watcher=True, watched=WT), [("select", "feature-x")])

    def test_a_watcher_that_fails_to_start_goes_back(self):
        calls = []

        def restart(shell, environ, source, checkout):
            calls.append(checkout)
            if checkout is not None:
                raise PdvError("frontend failed", 1)

        with mock.patch.object(serve, "restart_frontend", side_effect=restart), \
                mock.patch.object(serve, "select") as select:
            with self.assertRaises(PdvError):
                self.run_serve_raw("feature-x", watcher=True)
        self.assertEqual(calls, [WT, None])
        select.assert_not_called()

    def run_serve_raw(self, name, *, watcher=False, watched=MAIN, resolved=WT):
        inst = types.SimpleNamespace(name="ws5", n=5, source_path=Path("/tmp/none"))
        ctx = types.SimpleNamespace(environ={}, require_svc=lambda ws: (inst, object()))
        args = types.SimpleNamespace(ws=None, name=name, watcher=watcher)
        with mock.patch.object(serve, "available", return_value=True), \
                mock.patch.object(serve, "resolve", return_value=resolved), \
                mock.patch.object(serve, "check_recipe"), mock.patch.object(serve, "build"), \
                mock.patch.object(services, "watched_checkout", return_value=watched), \
                mock.patch.object(services, "recorded_watch", return_value=None), \
                mock.patch("pdv.devenv_dir.ensure_layout"), mock.patch("pdv.recipes.install"), \
                mock.patch("pdv.commands.ws_exec.config_pairs", return_value=[]), \
                redirect_stdout(StringIO()), mock.patch("sys.stderr", StringIO()):
            return serve_cmd.run(ctx, args)

    def test_the_settings_reach_the_build(self):
        env = serve_cmd.build_env({"PENPOT_DEVENV_FRONTEND_HEAP": "1g", "PENPOT_DEVENV_SERVICES": "x"})
        self.assertIn(("PENPOT_DEVENV_FRONTEND_HEAP", "1g"), env)
        self.assertNotIn("PENPOT_DEVENV_SERVICES", dict(env))

    def test_config_toml_reaches_the_build_and_the_caller_wins(self):
        env = dict(serve_cmd.build_env({"PENPOT_DEVENV_CLEAN_CACHE": "never"},
                                       [("PENPOT_DEVENV_FRONTEND_HEAP", "3g"), ("PENPOT_DEVENV_CLEAN_CACHE", "always")]))
        self.assertEqual(env["PENPOT_DEVENV_FRONTEND_HEAP"], "3g")
        self.assertEqual(env["PENPOT_DEVENV_CLEAN_CACHE"], "never")
        self.assertEqual(env["PENPOT_DEVENV_EXPORTER_HEAP"], "1152m")


if __name__ == "__main__":
    unittest.main()


class StorybookTest(unittest.TestCase):
    """Storybook stops with the frontend's server, and comes back with the watch."""

    def restart(self, checkout, *, storybook_window, marked=False):
        shell = Shell(exists={serve.STORYBOOK_MARK} if marked else set())
        started = []
        ready = lambda s, names, e, source: [types.SimpleNamespace(name=n, state="ready") for n in names]
        with mock.patch.object(serve, "has_window", return_value=storybook_window), \
                mock.patch.object(services, "stop"), \
                mock.patch.object(services, "start", side_effect=lambda s, names, e, source, frontend_checkout:
                                  started.append((names, frontend_checkout))), \
                mock.patch.object(services, "ensure", side_effect=ready), \
                redirect_stdout(StringIO()):
            serve.restart_frontend(shell, {}, Path("/tmp/none"), checkout)
        return started, [c for c, _ in shell.calls]

    def test_moving_away_marks_a_running_storybook(self):
        started, calls = self.restart(WT, storybook_window=True)
        self.assertEqual(started, [(["frontend"], WT)])
        self.assertIn(("sudo", "-EH", "-u", "penpot", "touch", serve.STORYBOOK_MARK), calls)

    def test_coming_home_starts_a_marked_storybook(self):
        started, calls = self.restart(None, storybook_window=False, marked=True)
        self.assertEqual(started, [(["frontend", "storybook"], None)])
        self.assertIn(("rm", "-f", serve.STORYBOOK_MARK), calls)

    def test_coming_home_without_storybook_starts_the_frontend_alone(self):
        started, _ = self.restart(None, storybook_window=False)
        self.assertEqual(started, [(["frontend"], None)])


class WatchRecordTest(unittest.TestCase):
    """While the watch is away, every frontend start goes there, and storybook waits."""

    def test_a_recorded_checkout_that_is_gone_counts_as_home(self):
        shell = Shell(files={services.WATCH_RECORD: WT + "\n"})
        self.assertIsNone(services.recorded_watch(shell))
        shell = Shell(exists={f"{WT}/.git"}, files={services.WATCH_RECORD: WT + "\n"})
        self.assertEqual(services.recorded_watch(shell), WT)

    def start(self, names, windows=()):
        started = []
        with mock.patch.object(services, "recorded_watch", return_value=WT), \
                mock.patch.object(services, "_windows_by_service", return_value={n: None for n in windows}), \
                mock.patch.object(services.tmux, "ensure_session"), \
                mock.patch.object(services, "start_lines", side_effect=lambda n, e, s, c, m=None: started.append((n, c)) or []), \
                mock.patch.object(services.tmux, "new_window", return_value=True), \
                mock.patch.object(services.logs, "rotate_and_pipe"), \
                mock.patch.object(services.tmux, "wait_pane_busy"):
            services.start(Shell(), names)
        return started

    def test_svc_start_frontend_follows_the_record(self):
        self.assertEqual(self.start(["frontend"]), [("frontend", WT)])

    def test_storybook_is_refused_while_the_watch_is_away(self):
        with self.assertRaises(PdvError) as raised:
            self.start(["storybook"], windows=["frontend"])
        self.assertIn("pdv serve penpot", str(raised.exception))


class ReconcileTest(unittest.TestCase):
    """At a start, what nginx serves and where the watch starts are made to agree."""

    def reconcile(self, served_path, record, exists=()):
        files = {serve.ACTIVE_CONF: f'set $penpot_checkout "{served_path}";'}
        if record:
            files[services.WATCH_RECORD] = record
        shell = Shell(exists=set(exists), files=files)
        with mock.patch.object(serve, "available", return_value=True), \
                mock.patch.object(serve, "select") as select:
            note = serve.reconcile(shell)
        removed = any(c[0][:2] == ("rm", "-f") for c in shell.calls)
        return note, removed, select

    def test_a_recreated_container_serves_home_and_the_record_goes(self):
        note, removed, select = self.reconcile(MAIN, WT, exists={f"{WT}/.git"})
        self.assertIsNone(note)
        self.assertTrue(removed)
        select.assert_not_called()

    def test_a_served_checkout_that_is_gone_goes_back_home(self):
        note, removed, select = self.reconcile(WT, WT)
        select.assert_called_once()
        self.assertIn("is gone", note)
        self.assertTrue(removed)

    def test_a_served_checkout_kept_with_its_watch_is_named(self):
        note, removed, select = self.reconcile(WT, WT, exists={f"{WT}/.git"})
        self.assertIn("the frontend watch runs there", note)
        self.assertFalse(removed)
        select.assert_not_called()


class SessionSettingsTest(unittest.TestCase):
    """Later service starts read the settings the workspace's start resolved, from config.env."""

    def start(self, names, files, environ=None):
        from pdv import config_env
        seen = {}
        with mock.patch.object(services, "_windows_by_service", return_value={}), \
                mock.patch.object(services, "recorded_watch", return_value=None), \
                mock.patch.object(services.tmux, "ensure_session", side_effect=lambda s, env=(): seen.update(env=list(env))), \
                mock.patch.object(services, "start_lines", side_effect=lambda n, e, s, c, m=None: seen.update(environ=e) or []), \
                mock.patch.object(services.tmux, "new_window", return_value=True), \
                mock.patch.object(services.logs, "rotate_and_pipe"), \
                mock.patch.object(services.tmux, "wait_pane_busy"):
            services.start(Shell(files=files), names, environ or {})
        return seen

    def test_serena_gets_the_sessions_context_not_the_callers(self):
        from pdv import config_env
        seen = self.start(["serena"], {config_env.CONTAINER_PATH: "# v\nSERENA_CONTEXT=ide-assistant\n"},
                          {"SERENA_CONTEXT": "desktop-app"})
        self.assertEqual(seen["environ"]["SERENA_CONTEXT"], "ide-assistant")

    def test_a_recreated_session_gets_the_saved_settings_or_the_defaults(self):
        from pdv import config_env
        seen = self.start(["backend"], {config_env.CONTAINER_PATH: "PENPOT_DEVENV_FRONTEND_HEAP=2g\n"})
        self.assertEqual(seen["env"], [("PENPOT_DEVENV_FRONTEND_HEAP", "2g")])
        seen = self.start(["backend"], {})
        self.assertIn(("PENPOT_DEVENV_CLEAN_CACHE", "auto"), seen["env"])
