import json
import unittest

from pdv.runner import Result

from .fake import FakeRunner, Sandbox, has, starts

STATE = starts("docker", "inspect", "-f", "{{.State.Status}}")
PSQL = has("pdv-jobs")
ROWS = {"database": "penpot", "tenant": "devenv-ws1", "jobs": [
    {"created_at": "2026-12-21T16:33:33.1+00:00", "name": "process-webhook-event", "queue": "default",
     "status": "failed", "retries": 3, "label": None, "error": {"hint": "x" * 100}},
    {"created_at": "2026-12-21T16:20:15+00:00", "name": "audit-log-gc", "queue": "cron",
     "status": "completed", "retries": 0, "label": "audit-log-gc", "error": None}]}


def running(state="running"):
    return FakeRunner().on(STATE, Result(0, f"{state}\n") if state else Result(1))


class JobsTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.ws1 = self.box.copy(1)

    def test_rows_for_the_workspaces_tenant_through_its_container(self):
        r = running().on(PSQL, stdout=json.dumps(ROWS, indent=1))
        status, out, err = self.box.run(r, "jobs", "--ws", "1", "5")
        self.assertEqual(status, 0, err)
        [call] = r.find(PSQL)
        self.assertEqual(call.argv[:4], ["docker", "exec", "penpot-devenv-ws1-main", "bash"])
        self.assertIn("LIMIT 5", call.argv[-1])
        self.assertIn("tenant = '__TENANT__'", call.argv[-1])
        self.assertIn("[ws1] jobs for devenv-ws1 in penpot, newest first (last 5)", out)
        self.assertIn("process-webhook-event  failed", out)
        self.assertIn("…", out)

    def test_json(self):
        r = running().on(PSQL, stdout=json.dumps(ROWS))
        status, out, _ = self.box.run(r, "jobs", "--ws", "1", "--json")
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(out)["jobs"][1]["name"], "audit-log-gc")
        self.assertIn("LIMIT 15", r.find(PSQL)[0].argv[-1])

    def test_a_down_workspace_is_named(self):
        status, _, err = self.box.run(running(state=None), "jobs", "--ws", "1")
        self.assertEqual(status, 1)
        self.assertIn("[ws1] is not running", err)

    def test_a_deployed_backend_has_no_local_jobs(self):
        (self.ws1 / ".devenv").mkdir()
        (self.ws1 / ".devenv/config.env").write_text("PDV_BACKEND_URI=https://hourly.penpot.dev\n")
        r = running()
        status, _, err = self.box.run(r, "jobs", "--ws", "1")
        self.assertEqual(status, 1)
        self.assertIn("deployed backend https://hourly.penpot.dev", err)
        self.assertFalse(r.find(PSQL))

    def test_a_database_of_its_own_is_the_one_read(self):
        (self.ws1 / ".devenv").mkdir()
        (self.ws1 / ".devenv/config.env").write_text("PENPOT_DEVENV_DATABASE=penpot_ws1\n")
        r = running().on(PSQL, stdout=json.dumps({**ROWS, "database": "penpot_ws1"}))
        status, out, err = self.box.run(r, "jobs", "--ws", "1")
        self.assertEqual(status, 0, err)
        self.assertEqual(r.find(PSQL)[0].argv[-1], "penpot_ws1")
        self.assertIn("in penpot_ws1", out)

    def test_a_branch_without_the_job_table(self):
        r = running().on(PSQL, Result(1, "", 'ERROR:  relation "job" does not exist'))
        status, _, err = self.box.run(r, "jobs", "--ws", "1")
        self.assertEqual(status, 1)
        self.assertIn("no job table", err)

    def test_inside_the_container_it_runs_locally(self):
        r = FakeRunner().on(PSQL, stdout=json.dumps(ROWS))
        status, _, err = self.box.run(r, "jobs", env={"PDV_IN_CONTAINER": "1"})
        self.assertEqual(status, 0, err)
        self.assertEqual(r.find(PSQL)[0].argv[0], "bash")


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)

    def test_a_running_workspace_fills_in_its_names(self):
        r = (running().on(has("--abbrev-ref"), stdout="feature-x\n")
             .on(has("--short"), stdout="abc1234\n"))
        status, out, _ = self.box.run(r, "report", "--ws", "2")
        self.assertEqual(status, 0)
        self.assertIn("ws2 (penpot-devenv-ws2-main), on\n     branch feature-x at abc1234", out)
        self.assertIn("pdv jobs --ws 2", out)
        self.assertIn("WHERE tenant='devenv-ws2'", out)
        self.assertIn("-d penpot ", out)

    def test_a_down_workspace_still_prints_with_placeholders(self):
        status, out, _ = self.box.run(running(state=None), "report", "--ws", "3")
        self.assertEqual(status, 0)
        self.assertIn("[ws3] is not running", out)
        self.assertIn("branch <branch> at <commit>", out)
        self.assertIn("8. SCOPE", out)

    def test_a_database_of_its_own_is_named(self):
        ws2 = self.box.copy(2)
        (ws2 / ".devenv").mkdir()
        (ws2 / ".devenv/config.env").write_text("PENPOT_DEVENV_DATABASE=penpot_ws2\n")
        status, out, _ = self.box.run(running(state=None), "report", "--ws", "2")
        self.assertEqual(status, 0)
        self.assertIn("-d penpot_ws2 ", out)

    def test_ws0_takes_no_flag(self):
        status, out, _ = self.box.run(running(state=None), "report")
        self.assertEqual(status, 0)
        self.assertIn("pdv jobs\n", out)


if __name__ == "__main__":
    unittest.main()
