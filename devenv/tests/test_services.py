import unittest

from pdv import services
from pdv.command import PdvError
from pdv.runner import Result

from .fake import Sandbox, has
from .test_ws_start import detached_execs, env_of, fresh_runner

LABEL = has('{{index .Config.Labels "penpot.devenv.start-version"}}')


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
        with self.assertRaises(PdvError) as cm:
            services.parse("frontend:static")
        self.assertIn("frontend:static", str(cm.exception))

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
    """The call that started the session: the image's start, or pdv's tmux new-session."""
    return next(a for a in r.argvs() if a[:3] == ["docker", "exec", "-d"] or "new-session" in a)


def pdv_opened(r):
    """The windows pdv opened itself, in order."""
    return [a[a.index("-n") + 1] for a in r.argvs() if "new-window" in a]


class SelectionTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
        self.ws1 = self.box.copy(1)

    def branch(self, version=1):
        path = self.ws1 / services.BRANCH_START
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"#!/usr/bin/env bash\n# devenv-start-version: {version}\n")

    def runner(self, label="1", **kw):
        r = fresh_runner(**kw).on(LABEL, Result(0, f"{label}\n"))
        r.rules.insert(0, r.rules.pop())
        return r.on(lambda a: "has-session" in a, returncode=1)

    def start(self, r, *args, env=None):
        return self.box.run(r, "ws", "start", "--ws", "1", *args, env=env)

    def started_script(self, r):
        return session_start(r)[-1]

    def pdv_started(self, r):
        return any("new-session" in a for a in r.argvs()) and not detached_execs(r)

    def test_the_selection_reaches_the_start_script(self):
        self.branch()
        r = self.runner()
        status, out, err = self.start(r, "--services", "backend,frontend")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))["PENPOT_DEVENV_SERVICES"], "backend,frontend")
        self.assertIn("Starting ws1 (backend, frontend)", out)

    def test_a_branch_and_image_that_agree_run_the_branch_script(self):
        self.branch()
        r = self.runner()
        status, _, err = self.start(r, "--services", "frontend")
        self.assertEqual(status, 0, err)
        self.assertEqual(self.started_script(r), services.IMAGE_START)
        self.assertEqual(pdv_opened(r), [])

    def test_an_empty_selection_is_passed_empty_not_left_out(self):
        self.branch()
        r = self.runner()
        status, _, err = self.start(r, "--services", "")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))["PENPOT_DEVENV_SERVICES"], "")

    def test_no_selection_passes_no_variable_and_runs_the_image_start(self):
        r = self.runner(label="<no value>")
        status, _, err = self.start(r)
        self.assertEqual(status, 0, err)
        self.assertNotIn("PENPOT_DEVENV_SERVICES", env_of(session_start(r)))
        self.assertEqual(self.started_script(r), services.IMAGE_START)

    def test_an_image_without_the_label_runs_pdvs_script(self):
        self.branch()
        r = self.runner(label="<no value>")
        status, _, err = self.start(r, "--services", "frontend,backend")
        self.assertEqual(status, 0, err)
        self.assertTrue(self.pdv_started(r))
        self.assertEqual(pdv_opened(r), ["frontend watch", "backend"])

    def test_a_branch_without_the_start_script_runs_pdvs_script(self):
        r = self.runner()
        status, _, err = self.start(r, "--services", "frontend")
        self.assertEqual(status, 0, err)
        self.assertTrue(self.pdv_started(r))

    def test_versions_that_differ_run_pdvs_script(self):
        self.branch(version=2)
        r = self.runner(label="1")
        status, _, err = self.start(r, "--services", "frontend")
        self.assertEqual(status, 0, err)
        self.assertTrue(self.pdv_started(r))

    def test_a_service_the_branch_script_does_not_know_runs_pdvs_script(self):
        self.branch()
        r = self.runner()
        status, _, err = self.start(r, "--services", "frontend,plugins")
        self.assertEqual(status, 0, err)
        self.assertTrue(self.pdv_started(r))

    def test_an_unknown_service_stops_before_anything_exists(self):
        self.branch()
        r = self.runner()
        status, _, err = self.start(r, "--services", "frontend,nope")
        self.assertEqual(status, 2)
        self.assertIn("nope", err)
        self.assertEqual(detached_execs(r), [])

    def test_the_callers_variable_is_a_selection(self):
        self.branch()
        r = self.runner()
        status, _, err = self.start(r, env={"PENPOT_DEVENV_SERVICES": "frontend"})
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))["PENPOT_DEVENV_SERVICES"], "frontend")

    def test_services_wins_over_the_callers_variable(self):
        self.branch()
        r = self.runner()
        self.start(r, "--services", "backend", env={"PENPOT_DEVENV_SERVICES": "frontend"})
        execs = session_start(r)
        values = [execs[i + 1] for i, a in enumerate(execs) if a == "-e" and execs[i + 1].startswith(
            "PENPOT_DEVENV_SERVICES=")]
        self.assertEqual(values, ["PENPOT_DEVENV_SERVICES=backend"])

    def test_storybook_brings_the_frontend_that_compiles_it(self):
        self.branch()
        r = self.runner()
        status, _, err = self.start(r, "--services", "storybook,backend")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))["PENPOT_DEVENV_SERVICES"], "frontend,storybook,backend")

    def test_pdv_runs_each_folders_setup_before_its_start_line(self):
        r = self.runner()
        status, _, err = self.start(r, "--services", "storybook,exporter")
        self.assertEqual(status, 0, err)
        typed = [a[-2] for a in r.argvs() if "send-keys" in a]
        self.assertIn("flock /tmp/pdv-setup-frontend ./scripts/setup && ./scripts/watch app", typed)
        self.assertIn("flock /tmp/pdv-setup-frontend ./scripts/setup && ./scripts/watch storybook", typed)
        self.assertIn("flock /tmp/pdv-setup-exporter ./scripts/setup && ./scripts/watch", typed)
        self.assertIn("./scripts/wait-and-start.sh", typed)

    def test_the_mcp_flag_brings_the_mcp_service(self):
        r = self.runner()
        status, _, err = self.start(r, "--services", "backend", env={"PENPOT_FLAGS": "enable-mcp"})
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))["PENPOT_DEVENV_SERVICES"], "backend,mcp")

    def test_no_services_starts_none(self):
        self.branch()
        r = self.runner()
        status, _, err = self.start(r, "--no-services")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))["PENPOT_DEVENV_SERVICES"], "")

    def test_no_services_and_services_together_is_a_usage_error(self):
        status, _, err = self.start(self.runner(), "--no-services", "--services", "frontend")
        self.assertEqual(status, 2)
        self.assertIn("cannot be used together", err)

    def test_no_clean_on_a_branch_without_the_cache_script_says_it_has_no_effect(self):
        r = self.runner()
        status, out, err = self.start(r, "--no-clean")
        self.assertEqual(status, 0, err)
        self.assertIn("--no-clean has no effect", out)
        (self.ws1 / "scripts").mkdir(exist_ok=True)
        (self.ws1 / "scripts" / "watch-cache").write_text("")
        status, out, err = self.start(self.runner(), "--no-clean")
        self.assertNotIn("--no-clean has no effect", out)

    def test_a_running_workspace_says_the_selection_waits_for_the_next_start(self):
        r = fresh_runner(state="running")
        status, out, _ = self.start(r, "--services", "frontend")
        self.assertEqual(status, 0)
        self.assertIn("applies when the session starts", out)


if __name__ == "__main__":
    unittest.main()
