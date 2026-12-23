"""Shipped profiles and `pdv profiles list` / `ws start --profile`."""

import json
import unittest

from pdv import profiles, services
from pdv.command import PdvError

from .fake import FakeRunner, Sandbox
from .test_ws_start import env_of, fresh_runner, no_session, session_start


class ShippedProfilesTest(unittest.TestCase):
    def test_every_shipped_service_is_known(self):
        profiles.assert_known_services()

    def test_the_four_names_match_the_plan(self):
        self.assertEqual(list(profiles.SHIPPED), ["full", "frontend", "backend", "agent"])
        self.assertEqual(profiles.get("full").services,
                         ("frontend", "storybook", "exporter", "backend"))
        self.assertEqual(profiles.get("frontend").services, ("frontend", "backend"))
        self.assertEqual(profiles.get("backend").services, ("frontend:static", "backend"))
        self.assertEqual(profiles.get("agent").services, ("frontend", "backend", "mcp"))

    def test_with_and_without_keep_a_mode(self):
        base = list(profiles.get("backend").services)
        self.assertEqual(profiles.apply_with_without(base, "mcp,frontend", None),
                         ["frontend:static", "backend", "mcp"])
        self.assertEqual(profiles.apply_with_without(base, None, "frontend"), ["backend"])

    def test_unknown_profile_suggests(self):
        with self.assertRaises(PdvError) as cm:
            profiles.get("frontnd")
        self.assertEqual(cm.exception.status, 2)
        self.assertIn("frontend", str(cm.exception))

    def test_with_and_without(self):
        base = list(profiles.get("frontend").services)
        self.assertEqual(
            profiles.apply_with_without(base, "storybook", "backend"),
            ["frontend", "storybook"],
        )
        self.assertEqual(
            profiles.apply_with_without(base, "mcp,serena", None),
            ["frontend", "backend", "mcp", "serena"],
        )


class ProfilesListTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)

    def test_lists_text(self):
        status, out, err = self.box.run(FakeRunner(), "profiles", "list")
        self.assertEqual(status, 0, err)
        self.assertIn("full", out)
        self.assertIn("frontend, storybook, exporter, backend", out)
        self.assertIn("agent", out)

    def test_lists_json(self):
        status, out, err = self.box.run(FakeRunner(), "profiles", "list", "--json")
        self.assertEqual(status, 0, err)
        rows = json.loads(out)
        self.assertEqual([r["name"] for r in rows], ["full", "frontend", "backend", "agent"])
        self.assertEqual(rows[0]["services"],
                         ["frontend", "storybook", "exporter", "backend"])


class WsStartProfileTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.box.copy(1)

    def test_profile_sets_penpot_devenv_services(self):
        r = no_session(fresh_runner())
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1", "--profile", "frontend")
        self.assertEqual(status, 0, err)
        env = env_of(session_start(r))
        self.assertEqual(env[services.VARIABLE], "frontend,backend")

    def test_with_and_without_adjust_the_list(self):
        r = no_session(fresh_runner())
        status, _, err = self.box.run(
            r, "ws", "start", "--ws", "1",
            "--profile", "frontend", "--with", "storybook", "--without", "backend")
        self.assertEqual(status, 0, err)
        # storybook needs frontend
        self.assertEqual(env_of(session_start(r))[services.VARIABLE], "frontend,storybook")

    def test_agent_profile_includes_mcp(self):
        r = no_session(fresh_runner())
        status, _, err = self.box.run(r, "ws", "start", "--ws", "1", "--profile", "agent")
        self.assertEqual(status, 0, err)
        self.assertEqual(env_of(session_start(r))[services.VARIABLE], "frontend,backend,mcp")

    def test_profile_and_services_conflict(self):
        status, _, err = self.box.run(
            fresh_runner(), "ws", "start", "--ws", "1",
            "--profile", "frontend", "--services", "backend")
        self.assertEqual(status, 2)
        self.assertIn("--profile", err)
        self.assertIn("--services", err)

    def test_with_needs_profile(self):
        status, _, err = self.box.run(
            fresh_runner(), "ws", "start", "--ws", "1", "--with", "mcp")
        self.assertEqual(status, 2)
        self.assertIn("--profile", err)

    def test_unknown_profile(self):
        status, _, err = self.box.run(
            fresh_runner(), "ws", "start", "--ws", "1", "--profile", "nope")
        self.assertEqual(status, 2)
        self.assertIn("nope", err)


if __name__ == "__main__":
    unittest.main()
