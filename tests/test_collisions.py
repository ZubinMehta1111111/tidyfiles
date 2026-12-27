"""Name collisions never overwrite; a unique name is chosen instead."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tidyfiles.categories import default_extension_map
from tidyfiles.organize import apply_plan, build_plan
from tidyfiles.safety import unique_destination
from tests.helpers import run_cli, write_file


class CollisionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_existing_destination_gets_numbered_name(self) -> None:
        write_file(self.folder / "Documents" / "report.pdf", "original")
        write_file(self.folder / "report.pdf", "incoming")

        plan = build_plan(self.folder, default_extension_map())
        self.assertEqual(len(plan.moves), 1)
        self.assertEqual(plan.moves[0].destination.name, "report (1).pdf")

        apply_plan(plan)
        self.assertEqual(
            (self.folder / "Documents" / "report.pdf").read_text(encoding="utf-8"),
            "original",
        )
        self.assertEqual(
            (self.folder / "Documents" / "report (1).pdf").read_text(encoding="utf-8"),
            "incoming",
        )

    def test_second_collision_increments_the_counter(self) -> None:
        write_file(self.folder / "Documents" / "report.pdf", "a")
        write_file(self.folder / "Documents" / "report (1).pdf", "b")
        write_file(self.folder / "report.pdf", "c")

        code, out, err = run_cli(["--apply", str(self.folder)])
        self.assertEqual(code, 0, err)
        self.assertTrue((self.folder / "Documents" / "report (2).pdf").is_file())
        self.assertEqual(
            (self.folder / "Documents" / "report.pdf").read_text(encoding="utf-8"),
            "a",
        )
        self.assertEqual(
            (self.folder / "Documents" / "report (1).pdf").read_text(encoding="utf-8"),
            "b",
        )

    def test_unique_destination_skips_reserved_names(self) -> None:
        dest = self.folder / "photo.jpg"
        write_file(dest, "taken")
        reserved = [self.folder / "photo (1).jpg"]
        chosen = unique_destination(dest, reserved)
        self.assertEqual(chosen.name, "photo (2).jpg")

    def test_file_without_extension_collision(self) -> None:
        write_file(self.folder / "Other" / "README", "old")
        write_file(self.folder / "README", "new")
        apply_plan(build_plan(self.folder, default_extension_map()))
        self.assertEqual(
            (self.folder / "Other" / "README").read_text(encoding="utf-8"), "old"
        )
        self.assertEqual(
            (self.folder / "Other" / "README (1)").read_text(encoding="utf-8"), "new"
        )

    def test_apply_does_not_overwrite_on_cli(self) -> None:
        write_file(self.folder / "Images" / "shot.png", "keep")
        write_file(self.folder / "shot.png", "new")
        code, _out, err = run_cli(["--apply", str(self.folder)])
        self.assertEqual(code, 0, err)
        self.assertEqual(
            (self.folder / "Images" / "shot.png").read_text(encoding="utf-8"), "keep"
        )
        self.assertEqual(
            (self.folder / "Images" / "shot (1).png").read_text(encoding="utf-8"), "new"
        )


if __name__ == "__main__":
    unittest.main()
