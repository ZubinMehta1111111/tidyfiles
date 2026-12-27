"""Custom category config and CLI usage."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tidyfiles.categories import ConfigError, load_config
from tests.helpers import run_cli, write_file


class ConfigAndCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_custom_category_from_config(self) -> None:
        config = self.folder / "config.json"
        config.write_text(
            json.dumps({"categories": {"Books": [".epub", "mobi"]}}),
            encoding="utf-8",
        )
        write_file(self.folder / "novel.epub", "book")
        write_file(self.folder / "guide.mobi", "book")
        # Keep config.json from being treated as a file to organize: it is Code (.json).
        code, out, err = run_cli(
            ["--config", str(config), "--apply", str(self.folder)]
        )
        self.assertEqual(code, 0, err)
        self.assertTrue((self.folder / "Books" / "novel.epub").is_file())
        self.assertTrue((self.folder / "Books" / "guide.mobi").is_file())
        # Default mapping still applies to other files; config.json itself is moved.
        self.assertTrue((self.folder / "Code" / "config.json").is_file())

    def test_config_overrides_default_extension(self) -> None:
        config = self.folder / "custom.json"
        config.write_text(
            json.dumps({"categories": {"Screenshots": [".png"]}}),
            encoding="utf-8",
        )
        mapping = load_config(config, required=True)
        self.assertEqual(mapping[".png"], "Screenshots")
        self.assertEqual(mapping[".jpg"], "Images")

    def test_missing_required_config_is_an_error(self) -> None:
        missing = self.folder / "nope.json"
        with self.assertRaises(ConfigError):
            load_config(missing, required=True)
        write_file(self.folder / "a.txt", "x")
        code, _out, err = run_cli(["--config", str(missing), str(self.folder)])
        self.assertEqual(code, 1)
        self.assertIn("not found", err)

    def test_invalid_json_config_is_an_error(self) -> None:
        bad = self.folder / "bad.json"
        bad.write_text("{not json", encoding="utf-8")
        code, _out, err = run_cli(["--config", str(bad), str(self.folder)])
        self.assertEqual(code, 1)
        self.assertIn("not valid JSON", err)

    def test_help_and_version(self) -> None:
        code, out, err = run_cli(["--help"])
        self.assertEqual(code, 0, err)
        self.assertIn("--apply", out)
        self.assertIn("undo", out)
        self.assertIn("history", out)

        code, out, err = run_cli(["--version"])
        self.assertEqual(code, 0, err)
        self.assertIn("tidyfiles", out)

    def test_unknown_flag_is_usage_error(self) -> None:
        code, _out, _err = run_cli(["--not-a-real-flag"])
        self.assertEqual(code, 2)

    def test_category_folder_blocked_by_file(self) -> None:
        write_file(self.folder / "Images", "not a folder")
        write_file(self.folder / "photo.jpg", "img")
        code, _out, err = run_cli(["--apply", str(self.folder)])
        self.assertEqual(code, 1)
        self.assertIn("Cannot create category folder", err)
        self.assertTrue((self.folder / "photo.jpg").is_file())
        self.assertEqual(
            (self.folder / "Images").read_text(encoding="utf-8"), "not a folder"
        )


if __name__ == "__main__":
    unittest.main()
