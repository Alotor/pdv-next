import unittest

from pdv import settings

from .fake import Sandbox, has
from .test_more_commands import running
from .test_ws_start import env_of, fresh_runner, session_starts

FRONTEND, EXPORTER, BACKEND, TEST = ("PENPOT_DEVENV_FRONTEND_HEAP", "PENPOT_DEVENV_EXPORTER_HEAP",
                                     "PENPOT_DEVENV_BACKEND_HEAP", "PENPOT_DEVENV_TEST_HEAP")
EXPORTER_OPTS = "PENPOT_DEVENV_EXPORTER_JVM_OPTS"
INSTALL = "PENPOT_DEVENV_WATCH_INSTALL"
CLEAN = "PENPOT_DEVENV_CLEAN_CACHE"


def exec_env(argv):
    """The -e pairs of a docker exec argv."""
    return dict(argv[i + 1].split("=", 1) for i, a in enumerate(argv) if a == "-e")



def sent_lines(r):
    """Every line sent into a window with send-keys."""
    return [a for argv in r.argvs() if "send-keys" in argv for a in argv]

class DefaultsTest(unittest.TestCase):
    def test_every_jvm_gets_a_limit(self):
        self.assertEqual(dict(settings.defaults({})), {FRONTEND: "1152m", EXPORTER: "1152m", BACKEND: "2g",
                                                  TEST: "1536m",
                                                  EXPORTER_OPTS: settings.EXPORTER_GC, INSTALL: "false",
                                                  CLEAN: "auto"})

    def test_the_exporter_alone_gets_shenandoah(self):
        self.assertIn("-XX:+UseShenandoahGC", settings.EXPORTER_GC)
        self.assertNotIn("PENPOT_DEVENV_FRONTEND_JVM_OPTS", settings.DEFAULTS)

    def test_the_start_installs_so_the_watch_does_not(self):
        self.assertEqual(settings.DEFAULTS[INSTALL], "false")

    def test_a_variable_the_caller_set_is_left_alone_even_empty(self):
        self.assertEqual(settings.defaults({FRONTEND: "2g", EXPORTER: "", BACKEND: "", TEST: "2g",
                                            EXPORTER_OPTS: "", INSTALL: "true", CLEAN: "never"}), [])

    def test_a_given_key_is_left_alone(self):
        self.assertEqual(settings.defaults({}, {FRONTEND, EXPORTER_OPTS, INSTALL, CLEAN}),
                         [(EXPORTER, "1152m"), (BACKEND, "2g"), (TEST, "1536m")])


class WsStartHeapTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def start(self, *args, env=None):
        r = fresh_runner()
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1", *args, env=env)
        self.assertEqual(status, 0, err)
        return env_of(session_starts(r)[0])

    def test_a_plain_start_caps_every_jvm(self):
        env = self.start()
        self.assertEqual((env[FRONTEND], env[EXPORTER], env[BACKEND]), ("1152m", "1152m", "2g"))

    def test_the_callers_values_win_and_empty_means_no_limit(self):
        env = self.start(env={FRONTEND: "3g", EXPORTER: "", BACKEND: "2g"})
        self.assertEqual((env[FRONTEND], env[EXPORTER], env[BACKEND]), ("3g", "", "2g"))

    def test_a_plain_start_keeps_the_caches_unless_the_dependencies_changed(self):
        self.assertEqual(self.start()[CLEAN], "auto")

    def test_the_callers_cache_choice_wins(self):
        self.assertEqual(self.start(env={CLEAN: "always"})[CLEAN], "always")

    def test_the_clean_flags_replace_the_default(self):
        for flag, value in (("--clean", "always"), ("--no-clean", "never")):
            r = fresh_runner()
            self.box.run(r, "ws", "start", "--ws", "1", flag)
            [start] = session_starts(r)
            values = [start[i + 1] for i, a in enumerate(start) if a == "-e" and start[i + 1].startswith(CLEAN)]
            # The session keeps auto for later starts; the flag reaches this start's windows.
            self.assertEqual(values, [f"{CLEAN}=auto"])
            self.assertIn(f"export {CLEAN}={value}", sent_lines(r))

    def test_dash_e_wins_over_the_default(self):
        r = fresh_runner()
        self.box.run(r, "ws", "start", "--ws", "1", "-e", f"{FRONTEND}=2g")
        [start] = session_starts(r)
        values = [start[i + 1] for i, a in enumerate(start) if a == "-e" and start[i + 1].startswith(FRONTEND)]
        self.assertEqual(values, [f"{FRONTEND}=2g"])


class WsExecHeapTest(unittest.TestCase):
    def test_exec_gets_the_defaults_and_the_callers_values(self):
        box, r = Sandbox(self), running()
        box.run(r, "ws", "exec", "--ws", "1", "--", "true", env={BACKEND: "2g", FRONTEND: "3g"})
        env = exec_env(r.find(has("bash", "-c"))[0].argv)
        self.assertEqual(env, {BACKEND: "2g", FRONTEND: "3g", EXPORTER: "1152m", TEST: "1536m",
                               EXPORTER_OPTS: settings.EXPORTER_GC, INSTALL: "false", CLEAN: "auto"})

    def test_scripts_ci_gets_the_test_heap_in_jdk_java_options(self):
        for command in (["scripts/ci", "--test"], ["./scripts/ci"], ["/home/penpot/penpot/scripts/ci"]):
            box, r = Sandbox(self), running()
            box.run(r, "ws", "exec", "--ws", "1", "--", *command)
            self.assertEqual(exec_env(r.find(has("bash", "-c"))[0].argv)["JDK_JAVA_OPTIONS"], "-Xmx1536m")
        box, r = Sandbox(self), running()
        box.run(r, "ws", "exec", "--ws", "1", "--", "pnpm", "test")
        self.assertNotIn("JDK_JAVA_OPTIONS", exec_env(r.find(has("bash", "-c"))[0].argv))
        box, r = Sandbox(self), running()
        box.run(r, "ws", "exec", "--ws", "1", "--", "scripts/ci", env={TEST: ""})
        self.assertNotIn("JDK_JAVA_OPTIONS", exec_env(r.find(has("bash", "-c"))[0].argv))

    def test_config_toml_tests_heap_reaches_scripts_ci(self):
        box, r = Sandbox(self), running()
        cfg = box.root / "xdg" / "pdv"
        cfg.mkdir(parents=True)
        (cfg / "config.toml").write_text('[tests]\nheap = "3g"\n')
        box.env["XDG_CONFIG_HOME"] = str(box.root / "xdg")
        box.run(r, "ws", "exec", "--ws", "1", "--", "scripts/ci")
        env = exec_env(r.find(has("bash", "-c"))[0].argv)
        self.assertEqual(env[TEST], "3g")
        self.assertEqual(env["JDK_JAVA_OPTIONS"], "-Xmx3g")

    def test_exec_leaves_the_service_selection_out(self):
        box, r = Sandbox(self), running()
        box.run(r, "ws", "exec", "--ws", "1", "--", "true", env={"PENPOT_DEVENV_SERVICES": "backend"})
        self.assertNotIn("PENPOT_DEVENV_SERVICES", exec_env(r.find(has("bash", "-c"))[0].argv))


if __name__ == "__main__":
    unittest.main()
