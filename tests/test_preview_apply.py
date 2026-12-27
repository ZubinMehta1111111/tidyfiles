"""Preview is read-only; --apply moves files into category folders."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tidyfiles.categories import default_extension_map
from tidyfiles.organize import build_plan
from tests.helpers import isolated_env, names_in, run_cli, write_file


class PreviewApplyTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_preview_does_not_move_files(self) -> None:
        write_file(self.folder / "photo.jpg", "img")
        write_file(self.folder / "notes.txt", "txt")
        before = names_in(self.folder)

        code, out, err = run_cli([str(self.folder)])

        self.assertEqual(code, 0, err)
        self.assertIn("Preview:", out)
        self.assertIn("photo.jpg", out)
        self.assertIn("Images/photo.jpg", out)
        self.assertIn("Documents/notes.txt", out)
        self.assertIn("--apply", out)
        self.assertEqual(names_in(self.folder), before)
        self.assertFalse((self.folder / "Images").exists())
        self.assertFalse((self.folder / ".tidyfiles").exists())

    def test_apply_moves_files_into_categories(self) -> None:
        write_file(self.folder / "photo.jpg", "img")
        write_file(self.folder / "notes.txt", "txt")
        write_file(self.folder / "clip.mp4", "vid")
        write_file(self.folder / "song.mp3", "aud")
        write_file(self.folder / "bundle.zip", "zip")
        write_file(self.folder / "script.py", "print(1)")
        write_file(self.folder / "setup.exe", "bin")
        write_file(self.folder / "mystery.xyz", "???")

        code, out, err = run_cli(["--apply", str(self.folder)])

        self.assertEqual(code, 0, err)
        self.assertIn("Moved 8 files", out)
        self.assertTrue((self.folder / "Images" / "photo.jpg").is_file())
        self.assertTrue((self.folder / "Documents" / "notes.txt").is_file())
        self.assertTrue((self.folder / "Videos" / "clip.mp4").is_file())
        self.assertTrue((self.folder / "Audio" / "song.mp3").is_file())
        self.assertTrue((self.folder / "Archives" / "bundle.zip").is_file())
        self.assertTrue((self.folder / "Code" / "script.py").is_file())
        self.assertTrue((self.folder / "Installers" / "setup.exe").is_file())
        self.assertTrue((self.folder / "Other" / "mystery.xyz").is_file())
        self.assertFalse((self.folder / "photo.jpg").exists())
        self.assertTrue((self.folder / ".tidyfiles" / "runs").is_dir())

    def test_apply_preserves_file_contents(self) -> None:
        write_file(self.folder / "notes.txt", "keep me")
        run_cli(["--apply", str(self.folder)])
        self.assertEqual(
            (self.folder / "Documents" / "notes.txt").read_text(encoding="utf-8"),
            "keep me",
        )

    def test_second_apply_is_a_noop(self) -> None:
        write_file(self.folder / "notes.txt", "txt")
        run_cli(["--apply", str(self.folder)])
        code, out, err = run_cli(["--apply", str(self.folder)])
        self.assertEqual(code, 0, err)
        self.assertIn("Nothing to organize.", out)
        self.assertTrue((self.folder / "Documents" / "notes.txt").is_file())

    def test_by_month_groups_using_mtime(self) -> None:
        import os
        from datetime import datetime

        january = write_file(self.folder / "old.txt", "jan")
        march = write_file(self.folder / "new.txt", "mar")
        jan_ts = datetime(2026, 1, 15, 12, 0, 0).timestamp()
        mar_ts = datetime(2026, 3, 2, 8, 0, 0).timestamp()
        os.utime(january, (jan_ts, jan_ts))
        os.utime(march, (mar_ts, mar_ts))

        code, out, err = run_cli(["--by-month", str(self.folder)])
        self.assertEqual(code, 0, err)
        self.assertIn("2026-01/old.txt", out)
        self.assertIn("2026-03/new.txt", out)
        self.assertTrue((self.folder / "old.txt").is_file())

        code, out, err = run_cli(["--apply", "--by-month", str(self.folder)])
        self.assertEqual(code, 0, err)
        self.assertTrue((self.folder / "2026-01" / "old.txt").is_file())
        self.assertTrue((self.folder / "2026-03" / "new.txt").is_file())

    def test_plan_uses_other_for_unknown_extension(self) -> None:
        write_file(self.folder / "file.unknownext", "x")
        plan = build_plan(self.folder, default_extension_map())
        self.assertEqual(len(plan.moves), 1)
        self.assertEqual(plan.moves[0].category, "Other")

    def test_module_entrypoint_preview(self) -> None:
        import subprocess
        import sys

        write_file(self.folder / "a.jpg", "img")
        completed = subprocess.run(
            [sys.executable, "-m", "tidyfiles", str(self.folder)],
            check=False,
            capture_output=True,
            text=True,
            env=isolated_env(),
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("Images/a.jpg", completed.stdout)
        self.assertTrue((self.folder / "a.jpg").is_file())


if __name__ == "__main__":
    unittest.main()
