"""A database of the workspace's own: the choice, its names and the session's variables (4C, D1, D78)."""

import argparse
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from pdv import config, last_start, settings
from pdv.command import PdvError
from pdv.commands import agent, ws_start

from .test_refresh import Base, runner


def load(test: unittest.TestCase, text: str) -> config.DeveloperConfig:
    root = Path(tempfile.mkdtemp())
    test.addCleanup(shutil.rmtree, root)
    (root / "pdv").mkdir()
    (root / "pdv" / "config.toml").write_text(text)
    return config.load({"XDG_CONFIG_HOME": str(root)})


def start_args(*words):
    parser = argparse.ArgumentParser()
    ws_start.arguments(parser)
    return parser.parse_args(list(words))


class NamesTest(unittest.TestCase):
    def test_names_pdv_makes(self):
        for name in ("shared", "own", "ws2_scratch", "abc", "a" * 40):
            self.assertIsNone(config.database_problem(name), name)

    def test_names_refused(self):
        for name in ("penpot", "postgres", "template1", "penpot_nexus", "penpot_test", "penpot_test_ws2",
                     "ab", "a" * 41, "Ws2", "2ws", "ws2_", "ws-2", "ws 2", ""):
            self.assertIsNotNone(config.database_problem(name), name)

    def test_own_is_the_workspaces_and_the_bucket_has_dashes(self):
        self.assertIsNone(config.database_name("shared", 2))
        self.assertEqual(config.database_name("own", 2), "penpot_ws2")
        self.assertEqual(config.database_name("ws2_scratch", 2), "ws2_scratch")
        self.assertEqual(config.bucket_name("penpot_ws2"), "penpot-ws2")


class LayersTest(unittest.TestCase):
    TEXT = ('[defaults]\ndatabase = "own"\n'
            '[profile.data]\nservices = ["backend"]\ndatabase = "data_db"\n'
            '[ws.3]\ndatabase = "ws3_db"\n')

    def test_the_flag_then_ws_then_the_profile_then_defaults(self):
        dev = load(self, self.TEXT)
        self.assertEqual(config.resolve_database(dev, 3, profile_name="data", flag="mine"),
                         config.Setting("mine", "flag"))
        self.assertEqual(config.resolve_database(dev, 3, profile_name="data"),
                         config.Setting("ws3_db", "config [ws.3]"))
        self.assertEqual(config.resolve_database(dev, 2, profile_name="data"),
                         config.Setting("data_db", "config [profile.data]"))
        self.assertEqual(config.resolve_database(dev, 2), config.Setting("own", "config [defaults]"))
        self.assertEqual(config.resolve_database(config.DeveloperConfig(), 2),
                         config.Setting("shared", "default"))

    def test_a_refused_name_in_the_file_names_the_file_and_the_key(self):
        with self.assertRaises(PdvError) as e:
            load(self, '[ws.2]\ndatabase = "penpot"\n')
        self.assertIn("[ws.2] database", str(e.exception))
        self.assertIn("config.toml", str(e.exception))

    def test_a_refused_flag_names_the_flag(self):
        with self.assertRaises(PdvError) as e:
            config.resolve_database(config.DeveloperConfig(), 2, flag="penpot_test_ws2")
        self.assertIn("--db penpot_test_ws2", str(e.exception))

    def test_database_alone_is_enough_for_a_workspace_table(self):
        self.assertEqual(load(self, '[ws.4]\ndatabase = "own"\n').workspaces[4].database, "own")

    def test_pdv_config_shows_it(self):
        resolved = config.resolve(load(self, self.TEXT), 2)
        self.assertEqual(resolved.as_dict()["database"], {"value": "own", "source": "config [defaults]"})


class SessionTest(unittest.TestCase):
    def plan(self, *words, dev=None, n=2):
        return ws_start.plan_session(dev or config.DeveloperConfig(), start_args(*words), n, {})

    def test_shared_sets_nothing(self):
        plan = self.plan("--services", "backend")
        keys = {k for k, _ in plan.session}
        self.assertFalse(keys & {config.DATABASE_KEY, *config.DATABASE_VARIABLES})
        self.assertIsNone(plan.database)
        self.assertEqual(self.plan("--services", "backend", "--db", "shared").session, plan.session)

    def test_own_sets_the_four_variables(self):
        session = dict(self.plan("--services", "backend", "--db", "own").session)
        self.assertEqual(session[config.DATABASE_KEY], "penpot_ws2")
        self.assertEqual(session["PENPOT_DATABASE_URI"], "postgresql://postgres/penpot_ws2")
        self.assertEqual(session["PENPOT_OBJECTS_STORAGE_S3_BUCKET"], "penpot-ws2")
        self.assertEqual(session["PENPOT_DB_NAME"], "penpot_ws2")

    def test_a_name_from_the_file(self):
        plan = self.plan("--services", "backend", dev=load(self, '[ws.2]\ndatabase = "ws2_scratch"\n'))
        self.assertEqual(plan.database, "ws2_scratch")
        self.assertEqual(dict(plan.session)["PENPOT_OBJECTS_STORAGE_S3_BUCKET"], "ws2-scratch")

    def test_dash_e_still_wins(self):
        session = self.plan("--services", "backend", "--db", "own",
                            "-e", "PENPOT_DATABASE_URI=postgresql://postgres/other").session
        self.assertEqual([v for k, v in session if k == "PENPOT_DATABASE_URI"],
                         ["postgresql://postgres/other"])

    def test_config_env_keeps_them(self):
        pairs = dict(ws_start.config_env_pairs(self.plan("--services", "backend", "--db", "own"), "ws2"))
        self.assertEqual(pairs["PENPOT_DATABASE_URI"], "postgresql://postgres/penpot_ws2")
        self.assertEqual(pairs[config.DATABASE_KEY], "penpot_ws2")

    def test_the_next_start_keeps_db(self):
        args = start_args("--db", "own")
        kept = {k: getattr(args, k) for k in last_start.KEPT if k != "services"}
        again = start_args()
        self.assertIn("--db own", last_start.fill(again, {}, kept))
        self.assertEqual(again.db, "own")

    def test_pdv_agent_passes_it_to_the_start(self):
        parser = argparse.ArgumentParser()
        agent.arguments(parser)
        start = agent.start_args(parser.parse_args(["--db", "own", "claude"]), 3)
        self.assertEqual(start.db, "own")


class RefreshTest(Base):
    OWN = [("PENPOT_DEVENV_SERVICES", "backend"), (config.DATABASE_KEY, "penpot_ws1"),
           ("PENPOT_DATABASE_URI", "postgresql://postgres/penpot_ws1"),
           ("PENPOT_OBJECTS_STORAGE_S3_BUCKET", "penpot-ws1"), ("PENPOT_DB_NAME", "penpot_ws1"),
           *settings.DEFAULTS.items()]

    def started_with(self, db, pairs):
        self.started(pairs=pairs)
        target = last_start.path({**self.box.env, **self.env}, "penpot-devenv-ws1-main")
        record = json.loads(target.read_text())
        record["db"] = db
        target.write_text(json.dumps(record))

    def test_a_backend_restart_follows_the_key(self):
        self.started()
        self.config('[ws.1]\ndatabase = "own"\n')
        r = runner()
        status, out, err = self.box.run(r, "svc", "restart", "--ws", "1", "backend", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertEqual(self.config_env()["PENPOT_DATABASE_URI"], "postgresql://postgres/penpot_ws1")
        self.assertIn(["set-environment", "-g", "PENPOT_DB_NAME", "penpot_ws1"], self.setenvs(r))
        self.assertIn("setting PENPOT_DEVENV_DATABASE: (unset) -> penpot_ws1", out)

    def test_back_to_shared_unsets_them(self):
        self.started(pairs=self.OWN)
        r = runner()
        status, out, err = self.box.run(r, "svc", "restart", "--ws", "1", "backend", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertNotIn("PENPOT_DATABASE_URI", self.config_env())
        self.assertIn(["set-environment", "-gu", "PENPOT_DATABASE_URI"], self.setenvs(r))

    def test_another_service_leaves_the_database_alone(self):
        self.started(pairs=self.OWN)
        r = runner(windows=("backend", "exporter"))
        status, out, err = self.box.run(r, "svc", "restart", "--ws", "1", "exporter", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertEqual(self.config_env()["PENPOT_DATABASE_URI"], "postgresql://postgres/penpot_ws1")
        self.assertNotIn("PENPOT_DATABASE_URI", " ".join(" ".join(a) for a in self.setenvs(r)))

    def test_the_recorded_db_holds_on_a_restart(self):
        self.started_with("own", self.OWN)
        status, out, err = self.box.run(runner(), "svc", "restart", "--ws", "1", "backend", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertEqual(self.config_env()[config.DATABASE_KEY], "penpot_ws1")
        self.assertNotIn("setting ", out)


if __name__ == "__main__":
    unittest.main()


class SwitchTest(Base):
    """`ws start --db` on a running workspace (D4)."""

    def test_db_on_a_running_workspace_moves_it_and_restarts_the_backend(self):
        self.started(pairs=[("PENPOT_DEVENV_SERVICES", "backend"), *settings.DEFAULTS.items(),
                            ("PDV_WORKSPACE", "ws1")])
        r = runner()
        status, out, err = self.box.run(r, "ws", "start", "--ws", "1", "--db", "own", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertIn("[ws1] database: shared -> penpot_ws1; restarting the backend", out)
        self.assertEqual(self.config_env()["PENPOT_DATABASE_URI"], "postgresql://postgres/penpot_ws1")
        self.assertIn(["set-environment", "-g", "PENPOT_DEVENV_DATABASE", "penpot_ws1"], self.setenvs(r))
        record = json.loads(last_start.path({**self.box.env, **self.env}, "penpot-devenv-ws1-main").read_text())
        self.assertEqual(record["db"], "own")
        argvs = r.argvs()
        last_set = max(i for i, a in enumerate(argvs) if "set-environment" in a)
        new_backend = [i for i, a in enumerate(argvs) if "new-window" in a and "backend" in a]
        self.assertTrue(new_backend, "the backend was not started again")
        self.assertLess(last_set, new_backend[-1])

    def test_the_same_database_changes_nothing(self):
        self.started(pairs=RefreshTest.OWN)
        record = last_start.path({**self.box.env, **self.env}, "penpot-devenv-ws1-main")
        data = json.loads(record.read_text())
        data["db"] = "own"
        record.write_text(json.dumps(data))
        r = runner()
        status, out, err = self.box.run(r, "ws", "start", "--ws", "1", "--db", "own", env=self.env)
        self.assertEqual(status, 0, err)
        self.assertNotIn("database:", out)
        self.assertEqual(self.setenvs(r), [])


class FollowTest(unittest.TestCase):
    """The tools that follow the workspace's database (D6)."""

    def test_svc_status_notes(self):
        from pdv import services, stamps
        from pdv.commands import svc_status
        row = services.StatusRow(name="backend", state="ready", window="backend", panes=1,
                                 stale=(stamps.MIGRATIONS_KEY,))
        shared = " ".join(svc_status.notes(row))
        self.assertIn("every workspace shares", shared)
        self.assertIn("--db own", shared)
        own = " ".join(svc_status.notes(row, "penpot_ws2"))
        self.assertIn("they apply to penpot_ws2", own)
        text = svc_status.format_text("ws2", [row], database="penpot_ws2")
        self.assertIn("database penpot_ws2: users of its own: open it with `pdv browser --ws 2`", text)
        self.assertNotIn("database", svc_status.format_text("ws2", [services.StatusRow(
            name="backend", state="ready", window="backend", panes=1)]))

    def test_ws_exec_carries_the_recorded_database(self):
        from types import SimpleNamespace
        from pdv import config_env
        from pdv.commands import ws_exec
        source = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, source)
        config_env.write(source, config.database_pairs("penpot_ws2"))
        ctx = SimpleNamespace(config=config.DeveloperConfig(), environ={},
                              instance=lambda n: SimpleNamespace(source_path=source))
        pairs = dict(ws_exec.config_pairs(ctx, 2))
        self.assertEqual(pairs["PENPOT_DB_NAME"], "penpot_ws2")
        self.assertEqual(pairs["PENPOT_DATABASE_URI"], "postgresql://postgres/penpot_ws2")
        env = dict(ws_exec.exec_env({}, ["scripts/psql"], list(pairs.items())))
        self.assertEqual(env["PENPOT_DB_NAME"], "penpot_ws2")
