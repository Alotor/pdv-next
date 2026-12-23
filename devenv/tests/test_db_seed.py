"""db-seed: when the default seed runs and what agent.json holds (4C, D3, D78)."""

import importlib.machinery
import importlib.util
import json
import os
import stat
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pdv import recipes


def load_db_seed():
    path = recipes.SCRIPTS / "db-seed"
    loader = importlib.machinery.SourceFileLoader("db_seed", str(path))
    spec = importlib.util.spec_from_loader("db_seed", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


db_seed = load_db_seed()
OUTPUT = ("pdv-seed owner=owner@ws2.devenv\npdv-seed email=agent@ws2.devenv\n"
          "pdv-seed team=2f77-team\npdv-seed token=eyJ.secret\n:seeded\n")


class DecisionTest(unittest.TestCase):
    def setUp(self):
        directory = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, directory)
        self.path = directory / "agent.json"

    def test_labels(self):
        self.assertEqual(db_seed.label("penpot_ws2"), "ws2")
        self.assertEqual(db_seed.label("ws2_scratch"), "ws2-scratch")

    def test_seeded_when_the_file_is_missing_or_names_another_database(self):
        self.assertTrue(db_seed.needed("penpot_ws2", self.path))
        self.path.write_text(json.dumps({"database": "ws2_scratch", "token": "t"}))
        self.assertTrue(db_seed.needed("penpot_ws2", self.path))
        self.path.write_text("not json")
        self.assertTrue(db_seed.needed("penpot_ws2", self.path))

    def test_not_again_for_the_same_database(self):
        self.path.write_text(json.dumps({"database": "penpot_ws2", "token": "t"}))
        self.assertFalse(db_seed.needed("penpot_ws2", self.path))

    def test_parse_reads_the_seed_lines(self):
        self.assertEqual(db_seed.parse(OUTPUT)["token"], "eyJ.secret")
        self.assertEqual(db_seed.parse(OUTPUT)["email"], "agent@ws2.devenv")


class MainTest(unittest.TestCase):
    def setUp(self):
        directory = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, directory)
        self.path = directory / "agent.json"
        self.env = {"PENPOT_DEVENV_DATABASE": "penpot_ws2", "PENPOT_TENANT": "devenv-ws2",
                    "PENPOT_PUBLIC_URI": "https://localhost:23449"}

    def run_main(self, returncode=0, stdout=OUTPUT):
        result = mock.Mock(returncode=returncode, stdout=stdout, stderr="")
        with mock.patch.dict(os.environ, self.env, clear=False), \
                mock.patch.object(db_seed, "AGENT_JSON", self.path), \
                mock.patch.object(db_seed, "ready", return_value=True), \
                mock.patch.object(db_seed.subprocess, "run", return_value=result) as run, \
                mock.patch("builtins.print"):
            status = db_seed.main()
        return status, run

    def test_writes_agent_json_private(self):
        status, run = self.run_main()
        self.assertEqual(status, 0)
        found = json.loads(self.path.read_text())
        self.assertEqual(found, {"uri": "https://localhost:23449", "container_uri": "https://localhost:3449",
                                 "email": "agent@ws2.devenv", "password": "123123", "token": "eyJ.secret",
                                 "owner": "owner@ws2.devenv", "team": "2f77-team", "database": "penpot_ws2"})
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        code = run.call_args[0][0][2]
        self.assertIn('(pdv.seed/seed! "ws2" "devenv-ws2")', code)

    def test_a_second_start_does_nothing(self):
        self.run_main()
        status, run = self.run_main()
        self.assertEqual(status, 0)
        run.assert_not_called()

    def test_a_failed_seed_writes_nothing(self):
        status, _ = self.run_main(returncode=1, stdout="Execution error\n")
        self.assertEqual(status, 1)
        self.assertFalse(self.path.exists())

    def test_the_nrepl_that_opens_late_is_tried_again(self):
        late = mock.Mock(returncode=2, stdout="", stderr="no nREPL server")
        done = mock.Mock(returncode=0, stdout=OUTPUT, stderr="")
        with mock.patch.dict(os.environ, self.env, clear=False), \
                mock.patch.object(db_seed, "AGENT_JSON", self.path), \
                mock.patch.object(db_seed, "ready", return_value=True), \
                mock.patch.object(db_seed.time, "sleep"), \
                mock.patch.object(db_seed.subprocess, "run", side_effect=[late, late, done]) as run, \
                mock.patch("builtins.print"):
            self.assertEqual(db_seed.main(), 0)
        self.assertEqual(run.call_count, 3)
        self.assertTrue(self.path.exists())

    def test_nothing_without_a_database(self):
        self.env = {"PENPOT_DEVENV_DATABASE": ""}
        status, run = self.run_main()
        self.assertEqual(status, 0)
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
