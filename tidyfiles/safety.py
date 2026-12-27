"""Path checks, skip rules, unique names, and non-overwriting moves."""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Iterable, Optional, Set

from tidyfiles.categories import IN_PROGRESS_SUFFIXES, JOURNAL_DIR_NAME


class SafetyError(ValueError):
    """Raised when tidyfiles refuses to operate on a path."""


def resolved(path: Path) -> Path:
    return path.expanduser().resolve()


def filesystem_root(path: Path) -> Path:
    resolved_path = resolved(path)
    return Path(resolved_path.anchor)


def is_filesystem_root(path: Path) -> bool:
    resolved_path = resolved(path)
    return resolved_path == Path(resolved_path.anchor)


def is_home_directory(path: Path) -> bool:
    try:
        home = Path.home().resolve()
    except (OSError, RuntimeError):
        return False
    return resolved(path) == home


def ensure_operable_directory(path: Path) -> Path:
    """Resolve *path* and refuse root, home, missing, or non-directories."""
    try:
        target = resolved(path)
    except OSError as exc:
        raise SafetyError(f"Cannot resolve path {path}: {exc}") from exc
    if not target.exists():
        raise SafetyError(f"Directory does not exist: {target}")
    if not target.is_dir():
        raise SafetyError(f"Not a directory: {target}")
    if is_filesystem_root(target):
        raise SafetyError(
            f"Refusing to operate on the filesystem root: {target}"
        )
    if is_home_directory(target):
        raise SafetyError(
            f"Refusing to operate on the home directory itself: {target}"
        )
    return target


def is_hidden(path: Path) -> bool:
    if path.name.startswith("."):
        return True
    if os.name == "nt":
        try:
            attributes = path.stat().st_file_attributes  # type: ignore[attr-defined]
        except (AttributeError, OSError):
            return False
        hidden = getattr(stat, "FILE_ATTRIBUTE_HIDDEN", 0x2)
        return bool(attributes & hidden)
    return False


def is_in_progress_download(path: Path) -> bool:
    return path.suffix.lower() in IN_PROGRESS_SUFFIXES


def skip_reason(path: Path) -> Optional[str]:
    """Return why *path* should be left alone, or None if it can be organized."""
    name = path.name
    if name == JOURNAL_DIR_NAME:
        return "journal"
    try:
        if path.is_symlink():
            return "symlink"
    except OSError:
        return "unreadable"
    if is_hidden(path):
        return "hidden"
    try:
        if path.is_dir():
            return "folder"
    except OSError:
        return "unreadable"
    if is_in_progress_download(path):
        return "in-progress download"
    try:
        if not path.is_file():
            return "not a regular file"
    except OSError:
        return "unreadable"
    return None


def path_key(path: Path) -> str:
    """Key used to detect collisions, case-insensitive on Windows."""
    text = str(path)
    if os.name == "nt":
        return text.casefold()
    return text


def unique_destination(dest: Path, reserved: Iterable[Path]) -> Path:
    """Return *dest*, or ``name (1).ext`` style if that path is taken."""
    reserved_keys: Set[str] = {path_key(item) for item in reserved}

    def taken(candidate: Path) -> bool:
        if path_key(candidate) in reserved_keys:
            return True
        try:
            return candidate.exists() or candidate.is_symlink()
        except OSError:
            return True

    if not taken(dest):
        return dest
    stem = dest.stem
    suffix = dest.suffix
    parent = dest.parent
    index = 1
    while True:
        candidate = parent / f"{stem} ({index}){suffix}"
        if not taken(candidate):
            return candidate
        index += 1


def move_exclusive(src: Path, dest: Path) -> None:
    """Move *src* to *dest* without overwriting an existing path."""
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(f"Refusing to overwrite existing path: {dest}")
    os.rename(os.fspath(src), os.fspath(dest))
