import unittest

from pdv import selfcopy

from pdv import settings
from pdv.runner import Result
from pdv import services

from .fake import FakeRunner, Sandbox, compose_project, has, starts

STATE = starts("docker", "inspect", "-f", "{{.State.Status}}")


def fresh_runner(state=None):
    """Docker as it answers for a workspace with no container and the infra up.

    The container has no tmux session until pdv creates one.
    """
    r = FakeRunner()

    def has_session(argv):
        return Result(0 if any("new-session" in a for a in r.argvs()) else 1)

    return (r
            .on(STATE, Result(0, f"{state}\n") if state else Result(1))
            .on(starts("git"), stdout="Dev\n")
            .on(lambda a: compose_project(a) == "penpotdev-infra" and "ps" in a, stdout="pg123\n")
            .on(has("pg123", "psql"), stdout="1\n")
            # A window pdv opens shows a live pane at once.
            .on(lambda a: "list-panes" in a and "#{pane_dead}" in a, stdout="0\n")
            .on(lambda a: "list-panes" in a, stdout="4242\n")
            .on(lambda a: "has-session" in a, has_session))


def no_session(r):
    """The runner, answering that the container has no tmux session yet (fresh_runner's default)."""
    return r.on(lambda a: "has-session" in a, returncode=1)


def session_starts(r):
    """pdv's tmux new-session calls."""
    return [a for a in r.argvs() if "new-session" in a]


def opened(r):
    """The service windows pdv opened, in order: a renamed first window, then the new ones."""
    return [w for w in (a[-1] if "rename-window" in a else a[a.index("-n") + 1]
                        for a in r.argvs() if "rename-window" in a or "new-window" in a) if w != "status"]


def status_window_opened(r):
    return any("new-window" in a and a[a.index("-n") + 1] == "status" for a in r.argvs())


def session_start(r):
    """The call that started the session: the image's start, or pdv's tmux new-session."""
    return next(a for a in r.argvs() if a[:3] == ["docker", "exec", "-d"] or "new-session" in a)


def detached_execs(r):
    return [c.argv for c in r.calls if c.argv[:3] == ["docker", "exec", "-d"]]


def env_of(argv):
    return {argv[i + 1].split("=", 1)[0]: argv[i + 1].split("=", 1)[1]
            for i, a in enumerate(argv) if a == "-e"}


class WsStartTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def test_starts_infra_then_the_instance_then_the_session(self):
        r = fresh_runner()
        status, out, err = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0, err)
        order = [compose_project(a) + ":" + a[-1] for a in r.argvs()
                 if compose_project(a) and "up" in a]
        self.assertEqual(order, ["penpotdev-infra:--no-recreate", "penpotdev-ws1:main"])
        up = r.find(lambda a: compose_project(a) == "penpotdev-ws1")[0]
        self.assertEqual(up.env["PENPOT_SOURCE_PATH"], str(self.box.workspaces / "ws1"))
        self.assertEqual(detached_execs(r), [])
        [start] = session_starts(r)
        self.assertEqual(env_of(start), {"PENPOT_DEVENV_FRONTEND_HEAP": "1152m",
                                         "PENPOT_DEVENV_EXPORTER_HEAP": "1152m",
                                         "PENPOT_DEVENV_BACKEND_HEAP": "2g",
                                         "PENPOT_DEVENV_TEST_HEAP": "1536m",
                                         "PENPOT_DEVENV_EXPORTER_JVM_OPTS": settings.EXPORTER_GC,
                                         "PENPOT_DEVENV_WATCH_INSTALL": "false",
                                         "PENPOT_DEVENV_CLEAN_CACHE": "auto"})
        self.assertIn("https://localhost:13449", out)

    def test_the_test_database_is_created_when_missing(self):
        r = fresh_runner().on(has("pg123", "psql"), stdout="")
        r.rules.insert(0, r.rules.pop())
        self.box.run(r, "ws", "start", "--ws", "1")
        self.assertTrue(r.find(has('CREATE DATABASE "penpot_test_ws1"')))

    def test_agentic_adds_mcp_and_serena(self):
        (self.box.workspaces / "ws1" / "frontend/resources/public/js").mkdir(parents=True)
        (self.box.workspaces / "ws1" / "frontend/resources/public/js/config.js").write_text("")
        r = fresh_runner()
        self.box.run(r, "ws", "start", "--ws", "1", "--agentic", env={"PENPOT_FLAGS": "enable-x"})
        env = env_of(session_start(r))
        # mcp from the service, then session PENPOT_FLAGS (env last).
        self.assertEqual(env["PENPOT_FLAGS"], "enable-mcp enable-x")
        self.assertEqual((env["SERENA_ENABLED"], env["SERENA_CONTEXT"]), ("true", "desktop-app"))
        self.assertEqual(opened(r), ["frontend watch", "frontend storybook", "exporter", "backend",
                                     "mcp", "serena"])

    def test_a_missing_config_js_is_written_from_penpot_flags(self):
        r = fresh_runner()
        self.box.run(r, "ws", "start", "--ws", "1", "--agentic", env={"PENPOT_FLAGS": "enable-x"})
        config = self.box.workspaces / "ws1" / "frontend/resources/public/js/config.js"
        # No config.toml key asks pdv to manage the file, so it is written as a plain one.
        self.assertEqual(config.read_text(), 'var penpotFlags = "enable-mcp enable-x";\n')

    def test_a_plain_start_writes_config_js_without_mcp(self):
        r = fresh_runner()
        self.box.run(r, "ws", "start", "--ws", "1")
        config = self.box.workspaces / "ws1" / "frontend/resources/public/js/config.js"
        self.assertEqual(config.read_text(), 'var penpotFlags = "";\n')

    def test_an_existing_config_js_is_left_alone_without_configured_flags(self):
        config = self.box.workspaces / "ws1" / "frontend/resources/public/js/config.js"
        config.parent.mkdir(parents=True)
        config.write_text("// mine\n")
        self.box.run(fresh_runner(), "ws", "start", "--ws", "1")
        self.assertEqual(config.read_text(), "// mine\n")

    def test_agentic_adds_enable_mcp_to_a_hand_written_config_js(self):
        config = self.box.workspaces / "ws1" / "frontend/resources/public/js/config.js"
        config.parent.mkdir(parents=True)
        config.write_text('var penpotFlags = "enable-old";\n')
        status, out, err = self.box.run(fresh_runner(), "ws", "start", "--ws", "1", "--agentic")
        self.assertEqual(status, 0, err)
        self.assertEqual(config.read_text(), 'var penpotFlags = "enable-old enable-mcp";\n')
        self.assertFalse((config.parent / "config.js.bak").exists())
        self.assertIn("added enable-mcp", out)

    def test_heap_and_cache_settings_reach_the_session(self):
        r = fresh_runner()
        self.box.run(r, "ws", "start", "--ws", "1", "-e", "FOO=bar",
                     env={"JAVA_OPTS": "-Xmx2g", "PENPOT_DEVENV_CLEAN_CACHE": "auto", "UNRELATED": "x"})
        env = env_of(session_start(r))
        # bashrc replaces JAVA_OPTS in every window, so it is not passed.
        self.assertNotIn("JAVA_OPTS", env)
        self.assertEqual(env["PENPOT_DEVENV_CLEAN_CACHE"], "auto")
        self.assertEqual(env["FOO"], "bar")
        self.assertNotIn("UNRELATED", env)

    def test_a_running_workspace_is_left_as_it_is(self):
        r = fresh_runner(state="running")
        status, out, _ = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0)
        self.assertIn("already running", out)
        self.assertFalse([a for a in r.argvs() if compose_project(a) and "up" in a])

    def test_a_running_workspace_without_the_relay_port_is_told_to_recreate(self):
        r = fresh_runner(state="running")
        status, out, _ = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(status, 0)
        self.assertIn("does not publish browse's relay port or the browser service's debugging port", out)
        self.assertIn("pdv ws start --ws 1 --recreate", out)
        self.assertIn("127.0.0.1:19991", out)
        self.assertIn("127.0.0.1:19223", out)

    def test_a_running_workspace_without_only_the_browsers_port_names_that_one(self):
        r = fresh_runner(state="running").on(
            lambda a: a == ["docker", "port", "penpot-devenv-ws1-main", "19991/tcp"], stdout="127.0.0.1:19991\n")
        _, out, _ = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertIn("does not publish the browser service's debugging port yet", out)
        self.assertNotIn("relay port yet", out)

    def test_a_running_workspace_with_the_relay_port_says_nothing_of_it(self):
        r = fresh_runner(state="running").on(starts("docker", "port"), stdout="127.0.0.1:19991\n")
        _, out, _ = self.box.run(r, "ws", "start", "--ws", "1")
        self.assertNotIn("does not publish", out)
        self.assertTrue(r.find(lambda a: a == ["docker", "port", "penpot-devenv-ws1-main", "19991/tcp"]))
        self.assertTrue(r.find(lambda a: a == ["docker", "port", "penpot-devenv-ws1-main", "19223/tcp"]))

    def test_from_a_copy_the_default_is_that_copy(self):
        copy = self.box.workspaces / "ws1"
        r = fresh_runner()
        status, _, err = self.box.run(r, "ws", "start", env={"PDV_CHECKOUT": str(copy)})
        self.assertEqual(status, 0, err)
        self.assertTrue([a for a in r.argvs() if compose_project(a) == "penpotdev-ws1" and "up" in a])

    def test_ws0_from_a_copy_is_refused(self):
        copy = self.box.copy(2)
        r = fresh_runner()
        status, _, err = self.box.run(r, "ws", "start", "--ws", "0", env={"PDV_CHECKOUT": str(copy)})
        self.assertEqual(status, 2)
        self.assertIn("main checkout", err)
        self.assertFalse([a for a in r.argvs() if compose_project(a)])

    def test_a_bad_env_pair_is_a_usage_error(self):
        r = fresh_runner()
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1", "-e", "NOVALUE")
        self.assertEqual(status, 2)
        self.assertFalse([a for a in r.argvs() if compose_project(a)])

    def test_the_image_is_pulled_only_when_missing(self):
        r = fresh_runner().on(starts("docker", "image", "inspect"), returncode=1)
        r.rules.insert(0, r.rules.pop())
        self.box.run(r, "ws", "start", "--ws", "1")
        self.assertIn(["docker", "pull", "penpotapp/devenv:latest"], r.argvs())
        r2 = fresh_runner()
        self.box.run(r2, "ws", "start", "--ws", "1")
        self.assertFalse(r2.find(starts("docker", "pull")))

    def test_git_identity_reaches_the_container(self):
        r = fresh_runner()
        self.box.run(r, "ws", "start", "--ws", "1", "--git-user-email", "dev@example.com")
        git = [c.argv[-2:] for c in r.calls if has("git", "config", "--global")(c.argv)]
        self.assertEqual(git, [["user.name", "Dev"], ["user.email", "dev@example.com"]])

    def test_services_opens_the_windows_with_the_session_variables(self):
        r = no_session(fresh_runner())
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1",
                                      "--services", "frontend,backend")
        self.assertEqual(status, 0, err)
        self.assertEqual(detached_execs(r), [])
        start = session_start(r)
        self.assertIn("new-session", start)
        self.assertEqual(env_of(start)["PENPOT_DEVENV_SERVICES"], "frontend,backend")
        self.assertEqual(env_of(start)["PENPOT_DEVENV_FRONTEND_HEAP"], "1152m")
        windows = [a[a.index("-n") + 1] for a in r.argvs() if "new-window" in a]
        # The status window comes after the services', and the first service stays selected.
        self.assertEqual(windows, ["frontend watch", "backend", "status"])
        self.assertTrue([a for a in r.argvs() if "select-window" in a and "penpot:frontend watch" in a])
        # The session's keys: prefix S the status window, prefix A the service menu.
        binds = [a for a in r.argvs() if "bind-key" in a]
        self.assertEqual(sorted(a[a.index("bind-key") + 1] for a in binds), ["A", "S"])
        [pipe, *_] = [a for a in r.argvs() if "pipe-pane" in a]
        # tmux runs the command through strftime: only a doubled % reaches the shell as %.
        self.assertIn("date +%%Y-%%m-%%dT%%H:%%M:%%S%%z", pipe[-1])
        self.assertNotIn("[%s]", pipe[-1])

    def test_empty_services_is_set_not_unset(self):
        r = no_session(fresh_runner())
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1", "--services", "")
        self.assertEqual(status, 0, err)
        env = env_of(session_start(r))
        self.assertEqual(env["PENPOT_DEVENV_SERVICES"], "")
        # A shell with no service gets no status window either.
        self.assertFalse(status_window_opened(r))

    def test_plain_start_opens_the_image_starts_windows_itself(self):
        r = fresh_runner()
        self.box.run(r, "ws", "start", "--ws", "1")
        self.assertEqual(detached_execs(r), [])
        [start] = session_starts(r)
        self.assertNotIn("PENPOT_DEVENV_SERVICES", env_of(start))
        # The first service takes the session's first window, as in the image's start.
        self.assertTrue([a for a in r.argvs() if a[-2:] == ["penpot:shell", "frontend watch"]])
        self.assertEqual(opened(r), ["frontend watch", "frontend storybook", "exporter", "backend"])
        # The recorded windows, no more: no status window on a plain start (the parity harness).
        self.assertFalse(status_window_opened(r))
        self.assertFalse([a for a in r.argvs() if a[:2] == ["docker", "cp"]])
        # pdv goes on the container's PATH, from the checkout's copy.
        self.assertTrue([a for a in r.argvs() if a[-2:] == [selfcopy.CONTAINER_WRAPPER, selfcopy.CONTAINER_LINK]])

    def test_the_mcp_flag_adds_mcp_to_a_plain_start(self):
        r = fresh_runner()
        self.box.run(r, "ws", "start", "--ws", "1", env={"PENPOT_FLAGS": "enable-mcp"})
        self.assertEqual(opened(r), ["frontend watch", "frontend storybook", "exporter", "backend", "mcp"])

    def test_a_new_session_loads_the_personal_tmux_settings(self):
        r = fresh_runner()
        self.box.run(r, "ws", "start", "--ws", "1")
        self.assertTrue(r.find(has("source-file", "-q", "/home/penpot/.tmux.conf.local")))

    def test_unknown_service_creates_nothing(self):
        r = fresh_runner()
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1",
                                      "--services", "frontend,nope")
        self.assertEqual(status, 2)
        self.assertIn("nope", err)
        self.assertFalse([a for a in r.argvs() if compose_project(a)])

    def test_agentic_with_services_adds_mcp_and_serena(self):
        r = no_session(fresh_runner())
        self.box.run(r, "ws", "start", "--ws", "1",
                     "--services", "frontend", "--agentic")
        env = env_of(session_start(r))
        self.assertEqual(env["PENPOT_DEVENV_SERVICES"], "frontend,mcp,serena")
        self.assertIn("enable-mcp", env["PENPOT_FLAGS"])
        self.assertEqual(env["SERENA_ENABLED"], "true")

    def test_backend_uri_skips_infra_and_rewrites_nginx(self):
        nginx = ("location /api { proxy_pass http://127.0.0.1:6060/api; }\n"
                 "location /api/export { proxy_pass http://127.0.0.1:6061; }\n")
        r = (no_session(fresh_runner())
             .on(lambda a: a[:2] == ["docker", "exec"] and "cat" in a and any("nginx.conf" in x for x in a),
                 stdout=nginx))
        status, out, err = self.box.run(
            r, "ws", "start", "--ws", "1",
            "--services", "frontend,backend:remote",
            "--backend-uri", "https://hourly.penpot.dev/")
        self.assertEqual(status, 0, err)
        self.assertFalse([a for a in r.argvs()
                          if compose_project(a) == "penpotdev-infra" and "up" in a])
        self.assertTrue([a for a in r.argvs() if a[:2] == ["docker", "cp"]
                         and a[-1].endswith(":/tmp/pdv-nginx-remote.conf")])
        self.assertTrue([a for a in r.argvs() if "nginx" in a and "-t" in a])
        self.assertTrue([a for a in r.argvs() if "nginx" in a and "reload" in a])
        self.assertEqual(env_of(session_start(r))["PENPOT_DEVENV_SERVICES"], "frontend")
        self.assertIn("https://hourly.penpot.dev (remote)", out)

    def test_backend_uri_without_services_is_refused(self):
        status, _, err = self.box.run(fresh_runner(), "ws", "start", "--ws", "1",
                                      "--backend-uri", "https://hourly.penpot.dev")
        self.assertEqual(status, 2)
        self.assertIn("--services", err)

    def test_backend_uri_with_local_backend_is_refused(self):
        status, _, err = self.box.run(
            fresh_runner(), "ws", "start", "--ws", "1",
            "--services", "frontend,backend",
            "--backend-uri", "https://hourly.penpot.dev")
        self.assertEqual(status, 2)
        self.assertIn("local backend", err)

    def test_backend_remote_without_uri_is_refused(self):
        status, _, err = self.box.run(
            fresh_runner(), "ws", "start", "--ws", "1",
            "--services", "frontend,backend:remote")
        self.assertEqual(status, 2)
        self.assertIn("--backend-uri", err)


if __name__ == "__main__":
    unittest.main()
