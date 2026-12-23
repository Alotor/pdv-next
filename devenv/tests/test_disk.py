import json
import shutil
import tempfile
import unittest
from pathlib import Path

from pdv import disk, store
from pdv.runner import Result

from .fake import FakeRunner, Sandbox, starts

DF = """Images space usage:

REPOSITORY   TAG   IMAGE ID   CREATED   SIZE   SHARED SIZE   UNIQUE SIZE   CONTAINERS

Local Volumes space usage:

VOLUME NAME                    LINKS     SIZE
penpotdev_ws5_user_data        0         4GB
penpotdev_postgres_data_pg18   1         186.9MB
penpotdev_ws9_user_data        0         1.5GB
other_volume                   0         127kB

Build cache usage: 0B
"""


def tree(root: Path, paths: list[str]) -> None:
    for rel in paths:
        (root / rel).mkdir(parents=True, exist_ok=True)


class MeasureTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.root)
        self.main, self.copy = self.root / "main", self.root / "ws5"
        tree(self.main, [".pnpm-store/v11/files", "frontend/node_modules", "render-wasm/target", ".git", "tmp"])
        tree(self.copy, [".pnpm-store/v11/files", "frontend/node_modules", "frontend/.shadow-cljs",
                         ".devenv/logs", ".git"])

    def du(self, sizes):
        def answer(argv):
            self.operands = argv[2:]
            return Result(0, "".join(f"{sizes.get(p, 1)}\t{p}\n" for p in argv[2:]))
        r = FakeRunner()
        r.on(starts("du", "-sk"), answer)
        return r

    def test_the_main_store_first_and_each_root_last(self):
        r = self.du({})
        disk.measure(r, [("ws0", self.main, False), ("ws5", self.copy, False)], self.main / store.STORE)
        self.assertEqual(self.operands[0], str(self.main / store.STORE))
        self.assertEqual(self.operands[-2:], [str(self.main), str(self.copy)])
        self.assertEqual(len(self.operands), len(set(self.operands)), "each path once")

    def test_each_path_counts_in_its_category(self):
        sizes = {str(self.copy / ".pnpm-store"): 40, str(self.copy / "frontend/node_modules"): 100,
                 str(self.copy / "frontend/.shadow-cljs"): 300, str(self.copy / ".devenv/logs"): 2,
                 str(self.copy): 7, str(self.main / "tmp"): 900}
        usages, apart = disk.measure(self.du(sizes), [("ws0", self.main, False), ("ws5", self.copy, False)],
                                     self.main / store.STORE)
        ws0, ws5 = usages
        self.assertEqual(apart, 0)
        self.assertEqual((ws5.kb["pnpm-store"], ws5.kb["node_modules"], ws5.kb["caches"], ws5.kb["logs"],
                          ws5.kb["other"]), (40, 100, 300, 2, 7))
        self.assertEqual(ws0.kb["tmp"], 900)
        self.assertEqual(ws5.checkout_kb, 40 + 100 + 300 + 2 + 7 + 1)  # .git

    def test_without_ws0_the_main_store_comes_back_apart(self):
        usages, apart = disk.measure(self.du({str(self.main / ".pnpm-store"): 1200}), [("ws5", self.copy, False)],
                                     self.main / store.STORE)
        self.assertEqual(apart, 1200)
        self.assertEqual(self.operands[0], str(self.main / store.STORE))

    def test_sizes_and_volumes(self):
        self.assertEqual(disk.parse_size("186.9MB"), 186_900_000)
        self.assertEqual(disk.parse_size("4GB"), 4_000_000_000)
        self.assertEqual(disk.parse_size("0B"), 0)
        self.assertIsNone(disk.parse_size("n/a"))
        r = FakeRunner()
        r.on(starts("docker", "system", "df"), stdout=DF)
        from pdv.docker import Docker
        self.assertEqual(disk.volume_sizes(Docker(r)), {
            "penpotdev_ws5_user_data": 4_000_000_000, "penpotdev_postgres_data_pg18": 186_900_000,
            "penpotdev_ws9_user_data": 1_500_000_000, "other_volume": 127_000})


class DuCommandTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        tree(self.box.checkout, [".pnpm-store/v11/files", ".git"])
        copy = self.box.copy(5)
        tree(copy, [".pnpm-store/v11/files", ".git", "render-wasm/target"])
        self.runner = FakeRunner()
        self.runner.on(starts("du", "-sk"), lambda argv: Result(0, "".join(f"2048\t{p}\n" for p in argv[2:])))
        self.runner.on(starts("docker", "system", "df"), stdout=DF)

    def test_every_workspace_with_its_home_volume(self):
        status, out, err = self.box.run(self.runner, "du")
        self.assertEqual(status, 0, err)
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("WORKSPACE  CHECKOUT  pnpm-store"))
        self.assertTrue(lines[2].startswith("ws5"))
        self.assertIn("3.7G", lines[2], "its home volume")
        self.assertIn("shared volumes: penpotdev_postgres_data_pg18 178.2 MB", out)
        self.assertIn("home volumes without a checkout: penpotdev_ws9_user_data", out)

    def test_json_in_bytes(self):
        status, out, err = self.box.run(self.runner, "du", "--ws", "5", "--json")
        self.assertEqual(status, 0, err)
        data = json.loads(out)
        [ws5] = data["workspaces"]
        self.assertEqual(ws5["name"], "ws5")
        self.assertEqual(ws5["categories"]["wasm"], 2048 * 1024)
        self.assertEqual(ws5["home_volume_bytes"], 4_000_000_000)
        self.assertEqual(data["shared_store_bytes"], 2048 * 1024)

    def test_a_workspace_without_a_checkout_and_the_container_are_refused(self):
        status, _, err = self.box.run(self.runner, "du", "--ws", "4")
        self.assertEqual(status, 1)
        self.assertIn("ws4 has no checkout", err)
        status, _, err = self.box.run(self.runner, "du", env={"PDV_IN_CONTAINER": "1"})
        self.assertEqual(status, 2)


if __name__ == "__main__":
    unittest.main()
