"""Default category map and user config loading."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Tuple

# Extension (lowercase, with dot) -> category folder name.
DEFAULT_CATEGORIES: Dict[str, Tuple[str, ...]] = {
    "Images": (
        ".jpg",
        ".jpeg",
        ".png",
        ".gif",
        ".webp",
        ".svg",
        ".bmp",
        ".ico",
        ".tif",
        ".tiff",
        ".heic",
        ".heif",
        ".avif",
        ".raw",
    ),
    "Documents": (
        ".pdf",
        ".doc",
        ".docx",
        ".odt",
        ".rtf",
        ".txt",
        ".md",
        ".xls",
        ".xlsx",
        ".ods",
        ".csv",
        ".ppt",
        ".pptx",
        ".odp",
        ".pages",
        ".numbers",
        ".key",
        ".epub",
    ),
    "Videos": (
        ".mp4",
        ".mkv",
        ".avi",
        ".mov",
        ".wmv",
        ".flv",
        ".webm",
        ".m4v",
        ".mpeg",
        ".mpg",
        ".3gp",
    ),
    "Audio": (
        ".mp3",
        ".wav",
        ".flac",
        ".aac",
        ".ogg",
        ".m4a",
        ".wma",
        ".aiff",
        ".aif",
        ".opus",
    ),
    "Archives": (
        ".zip",
        ".tar",
        ".gz",
        ".tgz",
        ".bz2",
        ".xz",
        ".7z",
        ".rar",
        ".iso",
        ".zst",
    ),
    "Code": (
        ".py",
        ".js",
        ".ts",
        ".jsx",
        ".tsx",
        ".java",
        ".c",
        ".cpp",
        ".h",
        ".hpp",
        ".cs",
        ".go",
        ".rs",
        ".rb",
        ".php",
        ".swift",
        ".kt",
        ".sh",
        ".bash",
        ".zsh",
        ".ps1",
        ".html",
        ".htm",
        ".css",
        ".json",
        ".xml",
        ".yml",
        ".yaml",
        ".toml",
        ".sql",
        ".r",
        ".lua",
        ".pl",
        ".scala",
        ".vue",
    ),
    "Installers": (
        ".exe",
        ".msi",
        ".dmg",
        ".pkg",
        ".deb",
        ".rpm",
        ".apk",
        ".appimage",
        ".snap",
    ),
}

OTHER_CATEGORY = "Other"

IN_PROGRESS_SUFFIXES = frozenset({".crdownload", ".part", ".tmp"})

JOURNAL_DIR_NAME = ".tidyfiles"


class ConfigError(ValueError):
    """Raised when a user config file cannot be used."""


def default_config_path() -> Path:
    """Return the platform-specific user config path."""
    if os.name == "nt":
        base = os.environ.get("APPDATA")
        if base:
            return Path(base) / "tidyfiles" / "config.json"
        return Path.home() / "AppData" / "Roaming" / "tidyfiles" / "config.json"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / "tidyfiles" / "config.json"
    return Path.home() / ".config" / "tidyfiles" / "config.json"


def normalize_extension(ext: str) -> str:
    text = ext.strip().lower()
    if not text:
        raise ConfigError("Extension cannot be empty")
    if not text.startswith("."):
        text = "." + text
    if "/" in text or "\\" in text or text in {".", ".."}:
        raise ConfigError(f"Invalid extension: {ext!r}")
    return text


def validate_category_name(name: str) -> str:
    cleaned = name.strip()
    if not cleaned:
        raise ConfigError("Category name cannot be empty")
    if cleaned in {".", ".."}:
        raise ConfigError(f"Invalid category name: {name!r}")
    if any(sep in cleaned for sep in ("/", "\\", "\0")):
        raise ConfigError(f"Category name cannot contain path separators: {name!r}")
    if cleaned == JOURNAL_DIR_NAME:
        raise ConfigError(f"Category name {cleaned!r} is reserved")
    return cleaned


def extension_map(categories: Mapping[str, Iterable[str]]) -> Dict[str, str]:
    """Build extension -> category. Later categories override earlier ones."""
    mapping: Dict[str, str] = {}
    for category, extensions in categories.items():
        folder = validate_category_name(category)
        for ext in extensions:
            mapping[normalize_extension(ext)] = folder
    return mapping


def default_extension_map() -> Dict[str, str]:
    return extension_map(DEFAULT_CATEGORIES)


def category_for(filename: str, mapping: Mapping[str, str]) -> str:
    suffix = Path(filename).suffix.lower()
    return mapping.get(suffix, OTHER_CATEGORY)


def load_config(path: Optional[Path], *, required: bool) -> Dict[str, str]:
    """Load extension map, merging a config file over the defaults.

    If *path* is None, the default user config is used when it exists.
    """
    mapping = default_extension_map()
    config_path = path if path is not None else default_config_path()
    if path is None and not config_path.is_file():
        return mapping
    if not config_path.is_file():
        if required:
            raise ConfigError(f"Config file not found: {config_path}")
        return mapping
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(f"Cannot read config file {config_path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Config file is not valid JSON ({config_path}): {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("Config file must contain a JSON object")
    categories = raw.get("categories")
    if categories is None:
        return mapping
    if not isinstance(categories, dict):
        raise ConfigError('"categories" must be an object of name -> extension list')
    user_categories: Dict[str, List[str]] = {}
    for name, extensions in categories.items():
        if not isinstance(name, str):
            raise ConfigError("Category names must be strings")
        if not isinstance(extensions, list) or not all(
            isinstance(item, str) for item in extensions
        ):
            raise ConfigError(
                f'Category {name!r} must be a list of extension strings'
            )
        user_categories[name] = extensions
    mapping.update(extension_map(user_categories))
    return mapping
