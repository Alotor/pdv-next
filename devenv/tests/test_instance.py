import unittest
from pathlib import Path

from pdv.defaults import parse_env_file
from pdv.instance import (Instance, InvalidWorkspace, Ports, bases_from_defaults, max_index,
                          parse_ws)

FIXTURES = Path(__file__).parent / "fixtures" / "manage-sh"
BASES = bases_from_defaults(parse_env_file((FIXTURES / "defaults.env").read_text()))


def instance(n):
    return Instance(n, BASES, Path("/src/penpot"), Path("/workspaces"))


class PortsTest(unittest.TestCase):
    def test_ws0_uses_the_bases(self):
        self.assertEqual(instance(0).ports, BASES)
        self.assertEqual(BASES.public_https, 3449)

    def test_each_workspace_is_offset_by_ten_thousand(self):
        p = instance(5).ports
        self.assertEqual((p.public_https, p.public_http, p.serena_dashboard), (53449, 53450, 64182))

    def test_highest_index_keeps_every_port_in_16_bits(self):
        self.assertEqual(max_index(BASES), 5)
        self.assertLessEqual(instance(5).ports.highest(), 65535)

    def test_overflow_rule_follows_the_highest_base(self):
        bases = Ports(**{**BASES.__dict__, "mdts": 25536})
        self.assertEqual(max_index(bases), 3)
        with self.assertRaises(InvalidWorkspace):
            Instance(4, bases, Path("/c"), Path("/w"))


class ParseWsTest(unittest.TestCase):
    def test_accepts_numbers_in_range(self):
        self.assertEqual(parse_ws("0", BASES), 0)
        self.assertEqual(parse_ws("5", BASES), 5)

    def test_refuses_anything_else(self):
        for raw in ("6", "-1", "ws1", "", "1.0"):
            with self.subTest(raw=raw), self.assertRaises(InvalidWorkspace):
                parse_ws(raw, BASES)


class NamesTest(unittest.TestCase):
    def test_names(self):
        i = instance(1)
        self.assertEqual(
            (i.name, i.project, i.container, i.user_data_volume, i.tenant),
            ("ws1", "penpotdev-ws1", "penpot-devenv-ws1-main", "penpotdev_ws1_user_data", "devenv-ws1"))

    def test_source_path(self):
        self.assertEqual(instance(0).source_path, Path("/src/penpot"))
        self.assertEqual(instance(2).source_path, Path("/workspaces/ws2"))


class DatabasesTest(unittest.TestCase):
    def test_ws0_keeps_the_historical_test_database(self):
        self.assertEqual(instance(0).test_db, "penpot_test")
        self.assertEqual(instance(3).test_db, "penpot_test_ws3")

    def test_valkey_databases_never_overlap(self):
        runtime = {instance(n).redis_db for n in range(6)}
        tests = {instance(n).test_redis_db for n in range(6)}
        self.assertEqual(runtime, set(range(6)))
        self.assertEqual(tests, set(range(6, 12)))


if __name__ == "__main__":
    unittest.main()
