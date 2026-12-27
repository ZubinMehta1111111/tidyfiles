"""Shared helpers for tidyfiles tests."""

from __future__ import annotations

import io
import os
import tempfile
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Optional, Tuple

from tidyfiles.cli import main


def write_file(path: Path, content: str = "data") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def names_in(folder: Path) -> List[str]:
    return sorted(entry.name for entry in folder.iterdir())


@contextmanager
def isolated_user_config() -> Iterator[Dict[str, Optional[str]]]:
    """Point default config lookup at an empty directory for the duration."""
    fake = os.path.join(tempfile.gettempdir(), "tidyfiles-test-no-user-config")
    keys = ("XDG_CONFIG_HOME", "APPDATA")
    previous: Dict[str, Optional[str]] = {key: os.environ.get(key) for key in keys}
    try:
        for key in keys:
            os.environ[key] = fake
        yield previous
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def isolated_env() -> Dict[str, str]:
    env = os.environ.copy()
    fake = os.path.join(tempfile.gettempdir(), "tidyfiles-test-no-user-config")
    env["XDG_CONFIG_HOME"] = fake
    env["APPDATA"] = fake
    return env


def run_cli(args: Iterable[str]) -> Tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    with isolated_user_config(), redirect_stdout(stdout), redirect_stderr(stderr):
        code = main(list(args))
    return code, stdout.getvalue(), stderr.getvalue()


def can_symlink(directory: Path) -> bool:
    source = directory / "_symlink_src"
    link = directory / "_symlink_dst"
    try:
        write_file(source, "x")
        os.symlink(os.fspath(source), os.fspath(link))
    except (OSError, NotImplementedError, AttributeError):
        return False
    finally:
        if link.exists() or link.is_symlink():
            link.unlink()
        if source.exists():
            source.unlink()
    return True
