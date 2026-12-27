"""A crash mid-run still leaves a journal that undo can use."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tidyfiles.categories import default_extension_map
from tidyfiles.journal import RunJournal, latest_undoable_run
from tidyfiles.organize import apply_plan, build_plan, undo_last_run
from tests.helpers import write_file


class InterruptedRunTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_crash_after_first_move_can_be_undone(self) -> None:
        write_file(self.folder / "a.jpg", "a")
        write_file(self.folder / "b.txt", "b")
        plan = build_plan(self.folder, default_extension_map())
        self.assertEqual(len(plan.moves), 2)

        def crash_after_first(index: int) -> None:
            if index == 0:
                raise RuntimeError("simulated crash")

        with self.assertRaises(RuntimeError):
            apply_plan(plan, after_each_move=crash_after_first)

        journal = latest_undoable_run(self.folder)
        self.assertIsNotNone(journal)
        assert journal is not None
        meta = journal.load_meta()
        self.assertEqual(meta["status"], "partial")
        self.assertEqual(meta["moved_count"], 1)

        # One file moved, the other still at the top level.
        remaining = [
            name
            for name in ("a.jpg", "b.txt")
            if (self.folder / name).exists()
        ]
        moved = [
            path
            for path in self.folder.rglob("*")
            if path.is_file() and path.parent != self.folder and ".tidyfiles" not in path.parts
        ]
        self.assertEqual(len(remaining), 1)
        self.assertEqual(len(moved), 1)

        result = undo_last_run(self.folder)
        self.assertFalse(result.incomplete)
        self.assertTrue((self.folder / "a.jpg").is_file())
        self.assertTrue((self.folder / "b.txt").is_file())
        self.assertEqual((self.folder / "a.jpg").read_text(encoding="utf-8"), "a")
        self.assertEqual((self.folder / "b.txt").read_text(encoding="utf-8"), "b")

    def test_crash_after_rename_before_done_log_can_be_undone(self) -> None:
        write_file(self.folder / "notes.txt", "txt")
        images_or_docs = self.folder / "Documents"
        images_or_docs.mkdir()
        dest = images_or_docs / "notes.txt"
        (self.folder / "notes.txt").rename(dest)

        journal = RunJournal.create(
            self.folder,
            mode="category",
            planned=[{"src": "notes.txt", "dest": "Documents/notes.txt"}],
        )
        meta = journal.load_meta()
        meta["created_dirs"] = ["Documents"]
        meta["status"] = "in_progress"
        journal.save_meta(meta)
        journal.append(
            {"event": "move_start", "src": "notes.txt", "dest": "Documents/notes.txt"}
        )
        # No move_done record: crash between rename and the completion log.

        result = undo_last_run(self.folder)
        self.assertEqual(len(result.restored), 1)
        self.assertTrue((self.folder / "notes.txt").is_file())
        self.assertFalse(dest.exists())
        self.assertFalse(images_or_docs.exists())

    def test_partial_journal_line_is_ignored(self) -> None:
        write_file(self.folder / "notes.txt", "txt")
        run_plan = build_plan(self.folder, default_extension_map())
        apply_plan(run_plan)
        journal = latest_undoable_run(self.folder)
        assert journal is not None
        with open(journal.ops_path, "a", encoding="utf-8") as handle:
            handle.write('{"event": "move_start", "src": "x"')  # truncated

        result = undo_last_run(self.folder)
        self.assertFalse(result.incomplete)
        self.assertTrue((self.folder / "notes.txt").is_file())

    def test_journal_is_written_before_moves(self) -> None:
        write_file(self.folder / "a.jpg", "a")
        plan = build_plan(self.folder, default_extension_map())
        seen = {"journal_existed": False}

        def check_journal(index: int) -> None:
            journal = latest_undoable_run(self.folder)
            seen["journal_existed"] = journal is not None
            if journal is not None:
                records = journal.operations()
                self.assertTrue(any(item.get("event") == "move_done" for item in records))

        apply_plan(plan, after_each_move=check_journal)
        self.assertTrue(seen["journal_existed"])
        meta_files = list((self.folder / ".tidyfiles" / "runs").glob("*/run.json"))
        self.assertEqual(len(meta_files), 1)
        meta = json.loads(meta_files[0].read_text(encoding="utf-8"))
        self.assertEqual(meta["status"], "complete")
        self.assertEqual(meta["planned"][0]["src"], "a.jpg")


if __name__ == "__main__":
    unittest.main()
