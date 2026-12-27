"""Skipped files and refused paths."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from tidyfiles.categories import default_extension_map
from tidyfiles.organize import build_plan
from tidyfiles.safety import SafetyError, ensure_operable_directory
from tests.helpers import can_symlink, names_in, run_cli, write_file


class SkipAndSafetyTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_skips_hidden_files(self) -> None:
        write_file(self.folder / ".secret", "hidden")
        write_file(self.folder / "visible.txt", "ok")
        plan = build_plan(self.folder, default_extension_map())
        sources = [move.source_name for move in plan.moves]
        self.assertEqual(sources, ["visible.txt"])
        self.assertIn((".secret", "hidden"), plan.skipped)

        run_cli(["--apply", str(self.folder)])
        self.assertTrue((self.folder / ".secret").is_file())
        self.assertTrue((self.folder / "Documents" / "visible.txt").is_file())

    def test_skips_subfolders(self) -> None:
        nested = self.folder / "nested"
        nested.mkdir()
        write_file(nested / "inside.txt", "nope")
        write_file(self.folder / "top.txt", "yes")
        run_cli(["--apply", str(self.folder)])
        self.assertTrue((nested / "inside.txt").is_file())
        self.assertTrue((self.folder / "Documents" / "top.txt").is_file())
        self.assertIn("nested", names_in(self.folder))

    def test_skips_in_progress_downloads(self) -> None:
        write_file(self.folder / "movie.mp4.crdownload", "partial")
        write_file(self.folder / "archive.zip.part", "partial")
        write_file(self.folder / "scratch.tmp", "partial")
        write_file(self.folder / "done.pdf", "ok")
        plan = build_plan(self.folder, default_extension_map())
        sources = [move.source_name for move in plan.moves]
        self.assertEqual(sources, ["done.pdf"])
        skipped_names = {name for name, _reason in plan.skipped}
        self.assertEqual(
            skipped_names,
            {"movie.mp4.crdownload", "archive.zip.part", "scratch.tmp"},
        )

        code, out, err = run_cli([str(self.folder)])
        self.assertEqual(code, 0, err)
        self.assertIn("in-progress download", out)
        self.assertTrue((self.folder / "movie.mp4.crdownload").is_file())

    def test_skips_symlinks(self) -> None:
        if not can_symlink(self.folder):
            self.skipTest("symlinks are not available")
        target = write_file(self.folder / "real.txt", "content")
        link = self.folder / "link.txt"
        os.symlink(os.fspath(target), os.fspath(link))
        plan = build_plan(self.folder, default_extension_map())
        sources = [move.source_name for move in plan.moves]
        self.assertEqual(sources, ["real.txt"])
        self.assertIn(("link.txt", "symlink"), plan.skipped)

        run_cli(["--apply", str(self.folder)])
        self.assertTrue(link.is_symlink())
        self.assertTrue((self.folder / "Documents" / "real.txt").is_file())

    def test_refuses_filesystem_root(self) -> None:
        root = Path(self.folder.anchor)
        with self.assertRaises(SafetyError) as ctx:
            ensure_operable_directory(root)
        self.assertIn("filesystem root", str(ctx.exception))

        code, _out, err = run_cli([str(root)])
        self.assertEqual(code, 1)
        self.assertIn("filesystem root", err)

        code, _out, err = run_cli(["--apply", str(root)])
        self.assertEqual(code, 1)
        self.assertIn("filesystem root", err)

    def test_refuses_home_directory(self) -> None:
        home = Path.home()
        with self.assertRaises(SafetyError) as ctx:
            ensure_operable_directory(home)
        self.assertIn("home directory", str(ctx.exception))

        code, _out, err = run_cli([str(home)])
        self.assertEqual(code, 1)
        self.assertIn("home directory", err)

        code, _out, err = run_cli(["undo", str(home)])
        self.assertEqual(code, 1)
        self.assertIn("home directory", err)

    def test_refuses_missing_directory(self) -> None:
        missing = self.folder / "does-not-exist"
        code, _out, err = run_cli([str(missing)])
        self.assertEqual(code, 1)
        self.assertIn("does not exist", err)

    def test_refuses_file_path(self) -> None:
        file_path = write_file(self.folder / "not-a-dir.txt", "x")
        code, _out, err = run_cli([str(file_path)])
        self.assertEqual(code, 1)
        self.assertIn("Not a directory", err)

    def test_preview_skip_summary_does_not_create_journal(self) -> None:
        write_file(self.folder / ".hidden", "x")
        write_file(self.folder / "file.part", "x")
        before = names_in(self.folder)
        code, out, err = run_cli([str(self.folder)])
        self.assertEqual(code, 0, err)
        self.assertIn("Skipped", out)
        self.assertEqual(names_in(self.folder), before)


if __name__ == "__main__":
    unittest.main()
