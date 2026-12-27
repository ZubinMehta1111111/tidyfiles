"""Undo restores the last run; history lists recorded runs."""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path

from tests.helpers import names_in, run_cli, write_file


class UndoHistoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_undo_restores_files_and_removes_empty_created_folders(self) -> None:
        write_file(self.folder / "photo.jpg", "img")
        write_file(self.folder / "notes.txt", "txt")
        code, _out, err = run_cli(["--apply", str(self.folder)])
        self.assertEqual(code, 0, err)

        code, out, err = run_cli(["undo", str(self.folder)])
        self.assertEqual(code, 0, err)
        self.assertIn("Restored 2 files", out)
        self.assertTrue((self.folder / "photo.jpg").is_file())
        self.assertTrue((self.folder / "notes.txt").is_file())
        self.assertEqual(
            (self.folder / "photo.jpg").read_text(encoding="utf-8"), "img"
        )
        self.assertFalse((self.folder / "Images").exists())
        self.assertFalse((self.folder / "Documents").exists())

    def test_undo_keeps_preexisting_category_folder(self) -> None:
        write_file(self.folder / "Images" / "already.jpg", "old")
        write_file(self.folder / "photo.jpg", "new")
        run_cli(["--apply", str(self.folder)])
        run_cli(["undo", str(self.folder)])
        self.assertTrue((self.folder / "Images").is_dir())
        self.assertTrue((self.folder / "Images" / "already.jpg").is_file())
        self.assertTrue((self.folder / "photo.jpg").is_file())
        self.assertFalse((self.folder / "Images" / "photo.jpg").exists())

    def test_undo_does_not_overwrite_occupied_original_path(self) -> None:
        write_file(self.folder / "notes.txt", "organized")
        run_cli(["--apply", str(self.folder)])
        write_file(self.folder / "notes.txt", "new occupant")

        code, out, err = run_cli(["undo", str(self.folder)])
        self.assertEqual(code, 1)
        self.assertIn("Could not restore", out)
        self.assertIn("occupied", out)
        self.assertEqual(
            (self.folder / "notes.txt").read_text(encoding="utf-8"), "new occupant"
        )
        self.assertEqual(
            (self.folder / "Documents" / "notes.txt").read_text(encoding="utf-8"),
            "organized",
        )

    def test_undo_reports_file_moved_since_run(self) -> None:
        write_file(self.folder / "notes.txt", "txt")
        run_cli(["--apply", str(self.folder)])
        moved_away = self.folder / "elsewhere.txt"
        (self.folder / "Documents" / "notes.txt").rename(moved_away)

        code, out, err = run_cli(["undo", str(self.folder)])
        self.assertEqual(code, 1)
        self.assertIn("moved or deleted since", out)
        self.assertTrue(moved_away.is_file())
        self.assertFalse((self.folder / "notes.txt").exists())

    def test_undo_reports_file_changed_since_run(self) -> None:
        write_file(self.folder / "notes.txt", "txt")
        run_cli(["--apply", str(self.folder)])
        organized = self.folder / "Documents" / "notes.txt"
        organized.write_text("edited later", encoding="utf-8")
        # Ensure mtime can differ even on coarse filesystems.
        later = time.time() + 5
        os.utime(organized, (later, later))

        code, out, err = run_cli(["undo", str(self.folder)])
        self.assertEqual(code, 0, err)
        self.assertIn("Changed since this run", out)
        self.assertEqual(
            (self.folder / "notes.txt").read_text(encoding="utf-8"), "edited later"
        )

    def test_undo_only_reverts_the_last_run(self) -> None:
        write_file(self.folder / "a.jpg", "a")
        run_cli(["--apply", str(self.folder)])
        write_file(self.folder / "b.txt", "b")
        run_cli(["--apply", str(self.folder)])

        code, out, err = run_cli(["undo", str(self.folder)])
        self.assertEqual(code, 0, err)
        self.assertTrue((self.folder / "b.txt").is_file())
        self.assertTrue((self.folder / "Images" / "a.jpg").is_file())
        self.assertFalse((self.folder / "a.jpg").exists())

        code, out, err = run_cli(["undo", str(self.folder)])
        self.assertEqual(code, 0, err)
        self.assertTrue((self.folder / "a.jpg").is_file())

    def test_history_lists_runs(self) -> None:
        code, out, err = run_cli(["history", str(self.folder)])
        self.assertEqual(code, 0, err)
        self.assertIn("No tidyfiles runs recorded.", out)

        write_file(self.folder / "a.jpg", "a")
        run_cli(["--apply", str(self.folder)])
        code, out, err = run_cli(["history", str(self.folder)])
        self.assertEqual(code, 0, err)
        self.assertIn("complete", out)
        self.assertIn("1 file", out)

        run_cli(["undo", str(self.folder)])
        code, out, err = run_cli(["history", str(self.folder)])
        self.assertEqual(code, 0, err)
        self.assertIn("undone", out)

    def test_undo_with_no_runs_is_an_error(self) -> None:
        code, _out, err = run_cli(["undo", str(self.folder)])
        self.assertEqual(code, 1)
        self.assertIn("No tidyfiles runs to undo", err)

    def test_undo_leaves_nonempty_folder_if_extra_file_present(self) -> None:
        write_file(self.folder / "photo.jpg", "img")
        run_cli(["--apply", str(self.folder)])
        write_file(self.folder / "Images" / "extra.jpg", "stay")
        run_cli(["undo", str(self.folder)])
        self.assertTrue((self.folder / "photo.jpg").is_file())
        self.assertTrue((self.folder / "Images" / "extra.jpg").is_file())


if __name__ == "__main__":
    unittest.main()
