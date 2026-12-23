import contextlib
import io
import json
import unittest
from pathlib import Path

from pdv import devenv_dir, recipes, services
from pdv.command import PdvError

from .fake import Sandbox
from .test_ws_start import detached_execs, env_of, fresh_runner, session_starts


class ParseTest(unittest.TestCase):
    def test_empty_list(self):
        self.assertEqual(services.parse(""), ([], False))

    def test_order_and_dedupe(self):
        self.assertEqual(services.parse("backend, frontend, backend"),
                         (["backend", "frontend"], False))

    def test_aliases_name_the_frontend_and_the_backend(self):
        self.assertEqual(services.parse("front,back")[0], ["frontend", "backend"])
        self.assertEqual(services.require_known(["front", "frontend"]), ["frontend"])

    def test_unknown_names(self):
        with self.assertRaises(PdvError) as cm:
            services.parse("frontend,nope")
        self.assertEqual(cm.exception.status, 2)
        self.assertIn("nope", str(cm.exception))
        self.assertIn("frontend", str(cm.exception))

    def test_backend_remote_flag(self):
        self.assertEqual(services.parse("frontend,backend:remote"),
                         (["frontend"], True))

    def test_unknown_mode(self):
        for raw in ("frontend:fast", "exporter:static", "backend:static"):
            with self.assertRaises(PdvError) as cm:
                services.parse(raw)
            self.assertIn(raw, str(cm.exception))

    def test_exporter_run(self):
        self.assertEqual(services.modes("exporter:run,backend"), {"exporter": "run"})
        self.assertEqual(services.window_for("exporter", "run"), "exporter run")
        self.assertEqual(services.window_for("exporter"), "exporter")
        self.assertEqual(services.mode_of(services.tmux.Window(1, "exporter run", 1)), "run")
        self.assertEqual(services.mode_of(services.tmux.Window(1, "exporter", 2)), "watch")
        self.assertEqual(services.mode_of(services.tmux.Window(1, "backend", 1)), None)
        lines = services.start_lines("exporter", {}, mode="run")
        self.assertIn("exporter-run", lines[-1])
        self.assertIn("scripts/setup", lines[-1])

    def test_frontend_static(self):
        self.assertEqual(services.parse("frontend:static,backend"), (["frontend", "backend"], False))
        self.assertEqual(services.modes("frontend:static,backend"), {"frontend": "static"})
        self.assertEqual(services.modes("frontend:watch,backend"), {})
        self.assertEqual(services.encode(["frontend", "backend"], {"frontend": "static"}),
                         "frontend:static,backend")
        self.assertEqual(services.split(["frontend:watch", "backend"]),
                         (["frontend", "backend"], {"frontend": "watch"}))

    def test_agentic_appends_mcp_and_serena(self):
        self.assertEqual(services.with_agentic(["frontend"], True),
                         ["frontend", "mcp", "serena"])
        self.assertEqual(services.with_agentic(["mcp"], True), ["mcp", "serena"])
        self.assertEqual(services.with_agentic(["frontend"], False), ["frontend"])

    def test_extra_registry_names(self):
        names, remote = services.parse(
            "media-processor,wasm,plugins,frontend-tests")
        self.assertEqual(names,
                         ["media-processor", "wasm", "plugins", "frontend-tests"])
        self.assertFalse(remote)
        for name in names:
            self.assertIn(name, services.KNOWN)
            self.assertIn(name, services.SERVICE_TO_WINDOW)
            self.assertIn(name, services.START_LINES)

    def test_frontend_stop_includes_frontend_tests(self):
        self.assertEqual(services.DEPENDENTS["frontend"],
                         ("storybook", "frontend-tests"))

    def test_with_needs_puts_frontend_first(self):
        self.assertEqual(services.with_needs(["storybook"]),
                         ["frontend", "storybook"])
        self.assertEqual(services.with_needs(["frontend-tests", "storybook"]),
                         ["frontend", "frontend-tests", "storybook"])
        self.assertEqual(services.with_needs(["frontend", "storybook"]),
                         ["frontend", "storybook"])


def session_start(r):
    """The call that started the session: pdv's tmux new-session."""
    return next(a for a in r.argvs() if "new-session" in a)


def pdv_opened(r):
    """The service windows pdv opened with new-window, in order; the status window left out."""
    return [w for w in (a[a.index("-n") + 1] for a in r.argvs() if "new-window" in a) if w != "status"]


def typed(r):
    """The lines pdv typed into windows, in order."""
    return [a[-2] for a in r.argvs() if "send-keys" in a]


def develop_recipe(tree):
    """Give `tree` develop's frontend and exporter watch recipes, as pdv's scripts copy them."""
    for module, watch, steps, called in (
            ("frontend", recipes.FRONTEND_WATCH, recipes.FRONTEND_STEPS, recipes.FRONTEND_CALLED),
            ("exporter", recipes.EXPORTER_WATCH, recipes.EXPORTER_STEPS, recipes.EXPORTER_CALLED)):
        (tree / module / "scripts").mkdir(parents=True, exist_ok=True)
        (tree / module / "scripts" / "watch").write_text(watch)
        scripts = {name: "x" for name in called} | steps | (recipes.TESTS_STEPS if module == "frontend" else {})
        (tree / module / "package.json").write_text(json.dumps({"scripts": scripts}))
    (tree / "exporter" / "scripts" / "wait-and-start.sh").write_text(recipes.EXPORTER_START)
    (tree / "backend" / "scripts").mkdir(parents=True, exist_ok=True)
    (tree / "backend" / "scripts" / "start-dev").write_text(recipes.BACKEND_START)


class SelectionTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.ws1 = self.box.copy(1)
        recipes._noted.clear()

    def runner(self, **kw):
        return fresh_runner(**kw)

    def start(self, r, *args, env=None):
        return self.box.run(r, "ws", "start", "--ws", "1", *args, env=env)

    def test_the_selection_reaches_the_session(self):
        r = self.runner()
        status, out, err = self.start(r, "--services", "backend,frontend")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))["PENPOT_DEVENV_SERVICES"], "backend,frontend")
        self.assertEqual(pdv_opened(r), ["backend", "frontend watch"])
        self.assertIn("Starting ws1 (backend, frontend)", out)
        self.assertEqual(detached_execs(r), [])

    def test_an_empty_selection_is_passed_empty_not_left_out(self):
        r = self.runner()
        status, _, err = self.start(r, "--services", "")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))["PENPOT_DEVENV_SERVICES"], "")
        self.assertEqual(pdv_opened(r), [])

    def test_no_selection_passes_no_variable(self):
        r = self.runner()
        status, _, err = self.start(r)
        self.assertEqual(status, 0, err)
        self.assertNotIn("PENPOT_DEVENV_SERVICES", env_of(session_start(r)))

    def test_an_unknown_service_stops_before_anything_exists(self):
        r = self.runner()
        status, _, err = self.start(r, "--services", "frontend,nope")
        self.assertEqual(status, 2)
        self.assertIn("nope", err)
        self.assertEqual(session_starts(r), [])

    def test_the_callers_variable_is_a_selection(self):
        r = self.runner()
        status, _, err = self.start(r, env={"PENPOT_DEVENV_SERVICES": "frontend"})
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))["PENPOT_DEVENV_SERVICES"], "frontend")

    def test_services_wins_over_the_callers_variable(self):
        r = self.runner()
        self.start(r, "--services", "backend", env={"PENPOT_DEVENV_SERVICES": "frontend"})
        execs = session_start(r)
        values = [execs[i + 1] for i, a in enumerate(execs) if a == "-e" and execs[i + 1].startswith(
            "PENPOT_DEVENV_SERVICES=")]
        self.assertEqual(values, ["PENPOT_DEVENV_SERVICES=backend"])

    def test_storybook_brings_the_frontend_that_compiles_it(self):
        r = self.runner()
        status, _, err = self.start(r, "--services", "storybook,backend")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))["PENPOT_DEVENV_SERVICES"], "frontend,storybook,backend")

    def test_a_branch_whose_recipe_differs_runs_its_own_watch_scripts(self):
        r = self.runner()
        status, _, err = self.start(r, "--services", "storybook,exporter")
        self.assertEqual(status, 0, err)
        lines = typed(r)
        self.assertIn("flock /tmp/pdv-setup-frontend ./scripts/setup && ./scripts/watch app", lines)
        self.assertIn("flock /tmp/pdv-setup-frontend ./scripts/setup && ./scripts/watch storybook", lines)
        self.assertIn("flock /tmp/pdv-setup-exporter ./scripts/setup && ./scripts/watch", lines)
        self.assertIn("./scripts/wait-and-start.sh", lines)
        self.assertIn("the frontend watch of", err)
        self.assertIn("the exporter watch of", err)
        self.assertEqual(err.count("the frontend watch of"), 1)

    def test_a_branch_with_develops_recipe_runs_pdvs_scripts(self):
        develop_recipe(self.ws1)
        r = self.runner()
        status, _, err = self.start(r, "--services", "storybook,exporter,backend")
        self.assertEqual(status, 0, err)
        bin_dir = recipes.CONTAINER_BIN
        lines = typed(r)
        self.assertIn(f"flock /tmp/pdv-setup-frontend ./scripts/setup && {bin_dir}/frontend-watch app", lines)
        self.assertIn(f"flock /tmp/pdv-setup-frontend ./scripts/setup && {bin_dir}/frontend-watch storybook",
                      lines)
        self.assertIn(f"flock /tmp/pdv-setup-exporter ./scripts/setup && {bin_dir}/exporter-watch", lines)
        self.assertIn(f"{bin_dir}/backend-start", lines)
        self.assertNotIn("differs from develop", err)
        for name in recipes.INSTALLED:
            path = self.ws1 / ".devenv" / "bin" / name
            self.assertEqual(path.read_bytes(), (recipes.SCRIPTS / name).read_bytes())
            self.assertTrue(path.stat().st_mode & 0o111)
        self.assertIn("bin/", (self.ws1 / ".devenv" / ".gitignore").read_text().splitlines())

    def test_the_mcp_flag_brings_the_mcp_service(self):
        r = self.runner()
        status, _, err = self.start(r, "--services", "backend", env={"PENPOT_FLAGS": "enable-mcp"})
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))["PENPOT_DEVENV_SERVICES"], "backend,mcp")

    def test_no_services_starts_none(self):
        r = self.runner()
        status, _, err = self.start(r, "--no-services")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))["PENPOT_DEVENV_SERVICES"], "")

    def test_no_services_and_services_together_is_a_usage_error(self):
        status, _, err = self.start(self.runner(), "--no-services", "--services", "frontend")
        self.assertEqual(status, 2)
        self.assertIn("cannot be used together", err)

    def test_a_running_workspace_says_the_selection_waits_for_the_next_start(self):
        r = fresh_runner(state="running")
        status, out, _ = self.start(r, "--services", "frontend")
        self.assertEqual(status, 0)
        self.assertIn("applies when the session starts", out)


class RecipeTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.tree = self.box.copy(1)
        recipes._noted.clear()

    def test_develops_recipe_matches(self):
        develop_recipe(self.tree)
        self.assertEqual(recipes.differences(self.tree, "frontend"), [])
        self.assertEqual(recipes.differences(self.tree, "exporter"), [])

    def test_each_difference_is_named(self):
        develop_recipe(self.tree)
        package = self.tree / "frontend" / "package.json"
        scripts = json.loads(package.read_text())["scripts"]
        scripts["watch:app:main"] = "clojure -M:dev:shadow-cljs watch main"
        del scripts["clear:wasm"]
        package.write_text(json.dumps({"scripts": scripts}))
        (self.tree / "exporter" / "scripts" / "watch").write_text("#!/bin/sh\n")
        self.assertEqual(recipes.differences(self.tree, "frontend"),
                         ["frontend/package.json watch:app:main", "frontend/package.json clear:wasm (missing)"])
        self.assertEqual(recipes.differences(self.tree, "exporter"), ["exporter/scripts/watch"])

    def test_a_changed_test_watch_differs(self):
        # frontend-watch tests copies develop's watch:test.
        develop_recipe(self.tree)
        package = self.tree / "frontend" / "package.json"
        scripts = json.loads(package.read_text())["scripts"]
        scripts["watch:test"] = "vitest --watch"
        package.write_text(json.dumps({"scripts": scripts}))
        self.assertEqual(recipes.differences(self.tree, "frontend-tests"), ["frontend/package.json watch:test"])
        # The app's and storybook's watch keep pdv's script.
        self.assertEqual(recipes.differences(self.tree, "frontend"), [])

    def test_a_branch_whose_start_dev_differs_runs_it_through_backend_start(self):
        develop_recipe(self.tree)
        (self.tree / "backend" / "scripts" / "start-dev").write_text("#!/usr/bin/env bash\nexec other\n")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            lines = services.start_lines("backend", {}, self.tree)
        self.assertEqual(lines[-1], f"{recipes.CONTAINER_BIN}/backend-start --branch")
        self.assertIn("backend/scripts/start-dev", err.getvalue())

    def test_develops_start_dev_runs_pdvs_copy(self):
        develop_recipe(self.tree)
        self.assertEqual(services.start_lines("backend", {}, self.tree)[-1], f"{recipes.CONTAINER_BIN}/backend-start")

    def test_a_missing_package_json_differs(self):
        self.assertIn("frontend/package.json", recipes.differences(self.box.root, "frontend"))

    def test_the_copies_match_develop_in_the_penpot_submodule(self):
        """When ref/penpot moves to a develop whose recipe changed, pdv's copy follows it (D53)."""
        penpot = Path(__file__).resolve().parents[2] / "ref" / "penpot"
        if not (penpot / "frontend" / "package.json").is_file():
            self.skipTest("ref/penpot is not checked out")
        self.assertEqual(recipes.differences(penpot, "frontend-tests") + recipes.differences(penpot, "exporter"), [])
        # exporter:run copies the exporter's start too, and backend-start the backend's.
        self.assertEqual(recipes.run_differences(penpot), [])
        self.assertTrue(recipes.backend_matches(penpot))

    def test_install_rewrites_a_changed_copy(self):
        recipes.install(self.tree)
        path = self.tree / ".devenv" / "bin" / "watch-cache"
        path.write_text("old")
        recipes.install(self.tree)
        self.assertEqual(path.read_bytes(), (recipes.SCRIPTS / "watch-cache").read_bytes())

    def test_an_older_gitignore_gains_the_bin_line(self):
        ignore = self.tree / ".devenv" / ".gitignore"
        ignore.parent.mkdir(parents=True, exist_ok=True)
        ignore.write_text("logs/\nmine/\n")
        devenv_dir.ensure_layout(self.tree)
        lines = ignore.read_text().splitlines()
        self.assertEqual(lines[:2], ["logs/", "mine/"])
        self.assertIn("bin/", lines)
        self.assertEqual(len(lines), len(set(lines)))


if __name__ == "__main__":
    unittest.main()
