"""`pdv db`: status, reset, drop and verify, against a stand-in Postgres (4C, D5, D78)."""

import argparse
import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from pdv import config_env, databases
from pdv.command import PdvError
from pdv.commands import db
from pdv.runner import Result


class FakeServer:
    def __init__(self, dbs, metas=None, connections=None):
        self.dbs, self.metas, self.conns = dbs, metas or {}, connections or {}
        self.queries = []

    def exists(self, name):
        return name in self.dbs

    def meta(self, name):
        return self.metas.get(name)

    def connections(self, name):
        return self.conns.get(name, 0)

    def query(self, sql, database="postgres"):
        self.queries.append(sql)
        return ""

    def databases(self):
        return [databases.Database(n, 1024 * 1024, self.metas.get(n)) for n in self.dbs]


def drop(name, server, users=None, yes=True):
    args = argparse.Namespace(name=name, yes=yes)
    ctx = SimpleNamespace(in_container=True, run=None, environ={})
    shell = mock.Mock()
    shell.exec.return_value = Result(0)
    with mock.patch.object(databases, "Server", return_value=server), \
            mock.patch.object(databases, "users", return_value=users or {}), \
            mock.patch.object(db, "_bucket_shell", return_value=shell), \
            redirect_stdout(io.StringIO()) as out:
        status = db.drop_run(ctx, args)
    return status, out.getvalue(), shell


class DropTest(unittest.TestCase):
    META = {"ws5_scratch": {"workspace": "devenv-ws5"}}

    def refused(self, name, server, users=None):
        with self.assertRaises(PdvError) as e:
            drop(name, server, users)
        self.assertEqual(server.queries, [], "nothing may be dropped")
        return str(e.exception)

    def test_drops_the_database_and_its_bucket(self):
        server = FakeServer(["ws5_scratch"], self.META)
        status, out, shell = drop("ws5_scratch", server)
        self.assertEqual(status, 0)
        self.assertEqual(server.queries, ["DROP DATABASE ws5_scratch"])
        self.assertIn("rb --force s3://ws5-scratch", shell.exec.call_args[0][2])
        self.assertIn("dropped ws5_scratch and its bucket ws5-scratch", out)

    def test_refuses_penpot_and_the_words(self):
        for name in ("penpot", "shared", "own"):
            self.assertIn("not", self.refused(name, FakeServer(["penpot"])))

    def test_refuses_one_a_workspace_records(self):
        message = self.refused("ws5_scratch", FakeServer(["ws5_scratch"], self.META),
                               users={"ws5_scratch": ["ws5"]})
        self.assertIn("recorded by ws5", message)

    def test_refuses_one_pdv_did_not_make(self):
        message = self.refused("penpot_ws3_lazy_tokens", FakeServer(["penpot_ws3_lazy_tokens"]))
        self.assertIn("pdv did not make it", message)

    def test_refuses_one_with_connections(self):
        message = self.refused("ws5_scratch", FakeServer(["ws5_scratch"], self.META, {"ws5_scratch": 2}))
        self.assertIn("2 open connections", message)

    def test_refuses_a_missing_one(self):
        self.assertIn("no database", self.refused("ws9_none", FakeServer([])))

    def test_asks_first(self):
        server = FakeServer(["ws5_scratch"], self.META)
        with self.assertRaises(PdvError) as e:
            drop("ws5_scratch", server, yes=False)
        self.assertIn("nothing was changed", str(e.exception))
        self.assertEqual(server.queries, [])


class ResetTest(unittest.TestCase):
    def setUp(self):
        import shutil
        import tempfile
        self.source = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.source)
        self.inst = SimpleNamespace(name="ws5", n=5, source_path=self.source, container="c")

    def reset(self, database, users=None):
        if database:
            config_env.write(self.source, [("PENPOT_DEVENV_DATABASE", database)])
        ctx = SimpleNamespace(require_svc=lambda ws: (self.inst, shell))
        shell = mock.Mock()
        shell.exec.return_value = Result(0)
        server = FakeServer([database] if database else [])
        with mock.patch.object(databases, "Server", return_value=server), \
                mock.patch.object(databases, "users", return_value=users or {}), \
                mock.patch.object(db.services, "windows_by_service", return_value={}), \
                redirect_stdout(io.StringIO()):
            status = db.reset_run(ctx, argparse.Namespace(ws="5", yes=True))
        return status, server

    def test_refuses_the_shared_database(self):
        with self.assertRaises(PdvError) as e:
            self.reset(None)
        self.assertIn("shared database", str(e.exception))

    def test_refuses_one_another_workspace_records(self):
        with self.assertRaises(PdvError) as e:
            self.reset("ws_both", users={"ws_both": ["ws5", "ws2"]})
        self.assertIn("also recorded by ws2", str(e.exception))

    def test_drops_it_and_removes_agent_json(self):
        (self.source / ".devenv").mkdir(exist_ok=True)
        (self.source / ".devenv" / "agent.json").write_text("{}")
        status, server = self.reset("penpot_ws5", users={"penpot_ws5": ["ws5"]})
        self.assertEqual(status, 0)
        self.assertEqual(server.queries, ["DROP DATABASE IF EXISTS penpot_ws5 WITH (FORCE)"])
        self.assertFalse((self.source / ".devenv" / "agent.json").exists())


class VerifyTest(unittest.TestCase):
    OUTPUT = ("pdv-verify\tid-1\tpassed\tDrafts\tgood\t\n"
              "pdv-verify\tid-2\tfailed\tDrafts\tbad\t:data-validation: [:name] 42\n"
              "{:files 2, :failed 1}\n")

    def verify(self, result):
        inst = SimpleNamespace(name="ws5", n=5, source_path=Path("/nonexistent"))
        shell = mock.Mock()
        shell.exec.return_value = result
        ctx = SimpleNamespace(require_svc=lambda ws: (inst, shell))
        with redirect_stdout(io.StringIO()) as out:
            status = db.verify_run(ctx, argparse.Namespace(ws="5", json=False))
        return status, out.getvalue()

    def test_parse(self):
        rows = db.parse_verify(self.OUTPUT)
        self.assertEqual([r["verdict"] for r in rows], ["passed", "failed"])
        self.assertEqual(rows[1]["error"], ":data-validation: [:name] 42")
        self.assertIsNone(rows[0]["error"])

    def test_a_failed_file_exits_3_and_is_named(self):
        status, out = self.verify(Result(0, self.OUTPUT))
        self.assertEqual(status, 3)
        self.assertIn("failed  Drafts / bad", out)
        self.assertIn("2 files of penpot", out)

    def test_all_passed_exits_0(self):
        status, _ = self.verify(Result(0, "pdv-verify\tid-1\tpassed\tDrafts\tgood\t\n"))
        self.assertEqual(status, 0)

    def test_no_nrepl_names_the_backend(self):
        with self.assertRaises(PdvError) as e:
            self.verify(Result(2, "", "no nREPL server"))
        self.assertIn("pdv svc ensure --ws 5 backend", str(e.exception))


class StatusTest(unittest.TestCase):
    def test_rows_and_the_unused(self):
        rows = [databases.Database("penpot", 37 * 1024 * 1024, None, ["ws0", "ws1"]),
                databases.Database("penpot_ws3_lazy_tokens", 1024, None, []),
                databases.Database("penpot_ws5", 1024, {"workspace": "devenv-ws5",
                                                         "created_at": "2026-12-22 14:46:23"}, ["ws5"]),
                databases.Database("ws5_scratch", 1024, {"workspace": "devenv-ws5"}, [])]
        text = db.status_text(rows)
        self.assertIn("(shared)", text)
        self.assertIn("(not pdv's)", text)
        self.assertRegex(text, r"penpot_ws5 +1\.0 kB +ws5 +devenv-ws5 +2026-12-22 14:46")
        self.assertTrue(text.endswith("unused: ws5_scratch; `pdv db drop NAME` removes one with its bucket"))

    def test_the_hand_made_one_is_not_offered_for_dropping(self):
        rows = [databases.Database("penpot_ws3_lazy_tokens", 1024, None, [])]
        self.assertNotIn("unused:", db.status_text(rows))


if __name__ == "__main__":
    unittest.main()
