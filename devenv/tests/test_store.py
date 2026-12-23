import errno
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pdv import store

from .fake import Sandbox
from . import test_workspace as tw
from .test_ws_start import fresh_runner
from .test_ws_start_recreate import first


def make_store(root: Path, files: dict[str, str], index: str = "index-of-main") -> Path:
    path = root / store.STORE
    layout = path / "v11"
    for rel, text in files.items():
        (layout / "files" / rel).parent.mkdir(parents=True, exist_ok=True)
        (layout / "files" / rel).write_text(text)
    (layout / "index.db").write_text(index)
    (layout / "projects").mkdir(parents=True, exist_ok=True)
    (layout / "projects" / "abc").symlink_to(root)
    return path


FILES = {"ab/1111": "one", "cd/2222-exec": "two", "ef/3333": "three"}


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.main = make_store(self.root / "main", FILES)
        (self.root / "copy").mkdir()
        self.target = self.root / "copy" / store.STORE

    def file(self, base, rel):
        return base / "v11" / "files" / rel

    def test_a_new_store_links_the_files_and_copies_the_index(self):
        out = store.link_new(self.main, self.target)
        self.assertEqual((out.linked, out.refused, out.other_fs), (3, 0, False))
        for rel in FILES:
            self.assertEqual(self.file(self.target, rel).stat().st_ino, self.file(self.main, rel).stat().st_ino)
        index, theirs = self.target / "v11" / "index.db", self.main / "v11" / "index.db"
        self.assertEqual(index.read_text(), "index-of-main")
        self.assertNotEqual(index.stat().st_ino, theirs.stat().st_ino, "an index installs rewrite is never shared")
        self.assertFalse((self.target / "v11" / "projects").exists())

    def test_a_second_pass_changes_nothing(self):
        store.link_new(self.main, self.target)
        out = store.dedupe(self.main, self.target)
        self.assertEqual((out.linked, out.already), (0, 3))

    def test_an_existing_store_shares_what_main_holds_and_keeps_its_index(self):
        make_store(self.root / "copy", {"ab/1111": "one", "cd/2222-exec": "two", "gh/4444": "its own",
                                        "ef/3333": "a different size"}, index="index-of-the-copy")
        out = store.dedupe(self.main, self.target)
        self.assertEqual((out.linked, out.already, out.refused), (2, 0, 0))
        for rel in ("ab/1111", "cd/2222-exec"):
            self.assertEqual(self.file(self.target, rel).stat().st_ino, self.file(self.main, rel).stat().st_ino)
        self.assertEqual(self.file(self.target, "ef/3333").read_text(), "a different size")
        self.assertEqual(self.file(self.target, "gh/4444").read_text(), "its own")
        self.assertEqual((self.target / "v11" / "index.db").read_text(), "index-of-the-copy")
        self.assertEqual([p.name for p in self.file(self.target, "ab").iterdir()], ["1111"], "no temporary left")

    def test_a_dry_run_counts_and_changes_nothing(self):
        make_store(self.root / "copy", {"ab/1111": "one"})
        before = self.file(self.target, "ab/1111").stat().st_ino
        out = store.dedupe(self.main, self.target, dry_run=True)
        self.assertEqual(out.linked, 1)
        self.assertEqual(self.file(self.target, "ab/1111").stat().st_ino, before)

    def test_another_file_system_leaves_the_store_to_pnpm(self):
        with mock.patch.object(store.os, "link", side_effect=OSError(errno.EXDEV, "cross-device")):
            out = store.link_new(self.main, self.target)
        self.assertTrue(out.other_fs)
        self.assertFalse(self.target.exists())

    def test_a_file_that_cannot_be_linked_leaves_no_half_store(self):
        real, calls = os.link, []

        def link(a, b):
            calls.append(a)
            if len(calls) == 2:
                raise PermissionError(errno.EPERM, "not yours")
            return real(a, b)
        with mock.patch.object(store.os, "link", side_effect=link):
            out = store.link_new(self.main, self.target)
        self.assertEqual(out.refused, 1)
        self.assertFalse(self.target.exists())

    def test_a_file_that_cannot_be_replaced_is_counted(self):
        make_store(self.root / "copy", {"ab/1111": "one", "cd/2222-exec": "two"})
        with mock.patch.object(store.os, "link", side_effect=PermissionError(errno.EPERM, "not yours")):
            out = store.dedupe(self.main, self.target)
        self.assertEqual((out.linked, out.refused), (0, 2))
        self.assertIn("2 could not be linked", out.summary("ws2"))


class ModulesTest(unittest.TestCase):
    """node_modules, linked by pnpm to the copy's old store files, follow the main store's."""

    def setUp(self):
        import hashlib
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.contents = {"index.js": b"module.exports = 1;\n", "cli.js": b"#!/usr/bin/env node\n"}
        files = {}
        for name, data in self.contents.items():
            digest = hashlib.sha512(data).hexdigest()
            files[f"{digest[:2]}/{digest[2:]}" + ("-exec" if name == "cli.js" else "")] = data.decode()
        self.main = make_store(self.root / "main", files)
        for rel in files:
            if rel.endswith("-exec"):
                (self.main / "v11" / "files" / rel).chmod(0o755)
        self.copy = self.root / "copy"
        package = self.copy / "frontend" / "node_modules" / ".pnpm" / "x@1" / "node_modules" / "x"
        package.mkdir(parents=True)
        for name, data in self.contents.items():
            (package / name).write_bytes(data)
        (package / "cli.js").chmod(0o755)
        (package / "own.js").write_text("not in main's store")
        (self.copy / "frontend" / "node_modules" / "x").symlink_to(package)
        self.package = package

    def test_each_file_links_to_the_store_file_with_its_content(self):
        out = store.relink_modules(self.main, self.copy)
        self.assertEqual((out.modules, out.refused), (2, 0))
        self.assertEqual((self.package / "index.js").stat().st_nlink, 2)
        self.assertEqual((self.package / "cli.js").stat().st_nlink, 2)
        self.assertTrue(os.access(self.package / "cli.js", os.X_OK))
        self.assertEqual((self.package / "own.js").stat().st_nlink, 1)
        self.assertEqual((self.package / "index.js").read_bytes(), self.contents["index.js"])
        self.assertEqual(store.relink_modules(self.main, self.copy).modules, 0, "a second pass changes nothing")

    def test_a_dry_run_changes_nothing(self):
        self.assertEqual(store.relink_modules(self.main, self.copy, dry_run=True).modules, 2)
        self.assertEqual((self.package / "index.js").stat().st_nlink, 1)

    def test_the_folders_found_skip_the_store_and_the_worktrees(self):
        (self.copy / ".worktrees" / "t" / "node_modules").mkdir(parents=True)
        (self.copy / ".pnpm-store" / "node_modules").mkdir(parents=True)
        (self.copy / "node_modules").mkdir()
        self.assertEqual(store.module_folders(self.copy),
                         [self.copy / "frontend" / "node_modules", self.copy / "node_modules"])


class CopyStoreTest(unittest.TestCase):
    """A copy pdv makes gets its store linked from the main checkout's."""

    def setUp(self):
        tw.CopyTest.setUp(self)
        repo = self.box.checkout
        (repo / ".gitignore").write_text("node_modules/\n.pnpm-store/\n")
        tw.git(repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qam", "ignore the store")
        self.main = make_store(repo, FILES)

    def start(self, *argv):
        r = first(fresh_runner(), tw.COPYING)
        return self.box.run(r, "ws", "start", *argv)

    def test_a_new_copy_shares_the_main_store(self):
        status, out, err = self.start("--ws", "2")
        self.assertEqual(status, 0, err)
        copy = self.box.workspaces / "ws2" / store.STORE / "v11"
        self.assertEqual((copy / "files" / "ab" / "1111").stat().st_nlink, 2)
        self.assertEqual((copy / "index.db").stat().st_nlink, 1)
        self.assertIn("[ws2] linked 3 files of its pnpm store to the main checkout's store", out)

    def test_a_sync_shares_what_the_copy_downloaded_itself(self):
        self.start("--ws", "2")
        mine = self.box.workspaces / "ws2" / store.STORE / "v11" / "files" / "ab" / "1111"
        mine.unlink()
        mine.write_text("one")
        status, out, err = self.start("--ws", "2", "--sync")
        self.assertEqual(status, 0, err)
        self.assertEqual(mine.stat().st_nlink, 2)
        self.assertIn("linked 1 files of its pnpm store", out)


class DedupeCommandTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(self)
        self.main = make_store(self.box.checkout, FILES)

    def copy(self, n, files):
        path = self.box.copy(n)
        (path / ".git").mkdir()
        make_store(path, files)
        return path

    def test_all_takes_the_copies_and_not_the_linked_slots(self):
        two = self.copy(2, {"ab/1111": "one"})
        clone = self.box.root / "clone"
        clone.mkdir()
        (clone / ".git").mkdir()
        make_store(clone, {"ab/1111": "one"})
        (self.box.workspaces / "ws3").symlink_to(clone)
        status, out, err = self.box.run(fresh_runner(), "dedupe", "--all")
        self.assertEqual(status, 0, err)
        self.assertIn("[ws2] linked 1 files of its pnpm store", out)
        self.assertNotIn("ws3", out)
        self.assertEqual((two / store.STORE / "v11" / "files" / "ab" / "1111").stat().st_nlink, 2)
        self.assertEqual((clone / store.STORE / "v11" / "files" / "ab" / "1111").stat().st_nlink, 1)
        status, out, err = self.box.run(fresh_runner(), "dedupe", "--ws", "3")
        self.assertEqual(status, 0, err)
        self.assertIn("[ws3] linked 1 files of its pnpm store", out)

    def test_ws0_and_a_missing_choice_are_refused(self):
        status, _, err = self.box.run(fresh_runner(), "dedupe", "--ws", "0")
        self.assertEqual(status, 2)
        self.assertIn("ws0 is the main checkout", err)
        status, _, _ = self.box.run(fresh_runner(), "dedupe")
        self.assertEqual(status, 2)

    def test_a_dry_run_says_would(self):
        self.copy(2, {"ab/1111": "one"})
        status, out, err = self.box.run(fresh_runner(), "dedupe", "--ws", "2", "--dry-run")
        self.assertEqual(status, 0, err)
        self.assertIn("[ws2] would link 1 files of its pnpm store", out)


if __name__ == "__main__":
    unittest.main()
