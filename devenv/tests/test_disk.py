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


class CleanTest(unittest.TestCase):
    def setUp(self):
        from .test_ws_start import STATE
        self.box = Sandbox(self)
        self.copy = self.box.copy(5)
        tree(self.copy, ["render-wasm/target/frontend", "render-wasm/target/exporter", "render-wasm/target/debug",
                         "frontend/.shadow-cljs", ".clj-kondo/.cache", ".clj-kondo/hooks", ".devenv/logs",
                         "backend/logs", "frontend/node_modules", ".git", "tmp"])
        (self.copy / "render-wasm/target/.rustc_info.json").write_text("{}")
        (self.copy / ".clj-kondo/config.edn").write_text("{}")
        for name in ("backend.log", "backend.log.1"):
            (self.copy / ".devenv/logs" / name).write_text("x")
        for name in ("main-latest.log", "main-1.log"):
            (self.copy / "backend/logs" / name).write_text("x")
        self.STATE = STATE

    def runner(self, state=None, tracked=()):
        r = FakeRunner()
        r.on(self.STATE, Result(0, f"{state}\n") if state else Result(1))
        r.on(starts("du", "-sk"), lambda argv: Result(0, "".join(f"1024\t{p}\n" for p in argv[2:])))
        r.on(lambda a: a[0] == "git" and "ls-files" in a,
             lambda a: Result(0, "x\n" if a[-1] in tracked else ""))
        r.on(lambda a: a[:2] == ["docker", "run"] and "sh" in a,
             stdout="2048\t/home/penpot/.cargo/registry\n1024\t/home/penpot/.npm/_cacache\n")
        return r

    def removed(self, r):
        return [a[-1] for a in r.argvs() if a[:2] == ["docker", "run"] and "rm" in a]

    def test_wasm_old_keeps_the_current_builds(self):
        r = self.runner()
        status, out, err = self.box.run(r, "clean", "wasm-old", "--ws", "5", "--yes")
        self.assertEqual(status, 0, err)
        self.assertEqual(self.removed(r), ["/clean/render-wasm/target/debug"])
        self.assertIn("[ws5] wasm-old: render-wasm/target/debug 1.0M", out)

    def test_logs_keep_the_live_files(self):
        r = self.runner()
        status, _, err = self.box.run(r, "clean", "logs", "--ws", "5", "--yes")
        self.assertEqual(status, 0, err)
        self.assertEqual(self.removed(r), ["/clean/.devenv/logs/backend.log.1", "/clean/backend/logs/main-1.log"])

    def test_caches_leave_the_tracked_configuration(self):
        r = self.runner()
        status, _, err = self.box.run(r, "clean", "caches", "--ws", "5", "--yes")
        self.assertEqual(status, 0, err)
        self.assertEqual(self.removed(r), ["/clean/frontend/.shadow-cljs", "/clean/.clj-kondo/.cache"])

    def test_a_path_with_tracked_files_is_left_whatever_the_category(self):
        r = self.runner(tracked=("frontend/node_modules",))
        status, out, err = self.box.run(r, "clean", "node_modules", "--ws", "5", "--yes")
        self.assertEqual(status, 1)
        self.assertIn("frontend/node_modules holds tracked files; left", out)
        self.assertEqual(self.removed(r), [])

    def test_downloads_go_through_the_home_volume(self):
        r = self.runner()
        status, out, err = self.box.run(r, "clean", "downloads", "--ws", "5", "--yes")
        self.assertEqual(status, 0, err)
        self.assertIn("[ws5] downloads: penpotdev_ws5_user_data: /home/penpot/.cargo/registry 2.0M", out)
        rm = [a for a in r.argvs() if a[:2] == ["docker", "run"] and "rm" in a]
        self.assertEqual([a[-1] for a in rm], ["/home/penpot/.cargo/registry", "/home/penpot/.npm/_cacache"])
        self.assertIn("penpotdev_ws5_user_data:/home/penpot", rm[0])
        self.assertIn("none", rm[0])

    def test_a_running_workspace_keeps_what_its_services_use(self):
        r = self.runner(state="running")
        status, out, err = self.box.run(r, "clean", "caches", "logs", "--ws", "5", "--yes")
        self.assertEqual(status, 1)
        self.assertIn("[ws5] caches: its workspace is running; `pdv ws stop --ws 5` first", out)
        self.assertEqual(len(self.removed(r)), 2, "the logs only")

    def test_nothing_is_removed_without_a_yes(self):
        r = self.runner()
        status, _, err = self.box.run(r, "clean", "wasm", "--ws", "5")
        self.assertEqual(status, 1)
        self.assertIn("nothing was removed", err)
        self.assertEqual(self.removed(r), [])
        self.assertTrue((self.copy / "render-wasm/target").is_dir())

    def test_tmp_git_and_worktrees_are_no_category(self):
        status, _, err = self.box.run(self.runner(), "clean", "tmp", "--ws", "5", "--yes")
        self.assertEqual(status, 2)
