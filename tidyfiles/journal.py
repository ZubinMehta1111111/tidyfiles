"""Crash-safe run journals stored inside the target folder."""

from __future__ import annotations

import json
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from tidyfiles.categories import JOURNAL_DIR_NAME

RUN_META = "run.json"
OPS_LOG = "ops.jsonl"


def journal_root(target: Path) -> Path:
    return target / JOURNAL_DIR_NAME


def runs_dir(target: Path) -> Path:
    return journal_root(target) / "runs"


def new_run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return f"{stamp}-{secrets.token_hex(3)}"


def _fsync_dir(path: Path) -> None:
    if os.name == "nt":
        return
    try:
        fd = os.open(os.fspath(path), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def write_json_atomic(path: Path, data: Dict[str, Any]) -> None:
    tmp = path.with_name(path.name + ".tmp")
    payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(os.fspath(tmp), os.fspath(path))
    _fsync_dir(path.parent)


def append_jsonl(path: Path, record: Dict[str, Any]) -> None:
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(line)
        handle.flush()
        os.fsync(handle.fileno())


def read_json(path: Path) -> Dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return data


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.is_file():
        return []
    records: List[Dict[str, Any]] = []
    with open(path, encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            text = line.strip()
            if not text:
                continue
            try:
                item = json.loads(text)
            except json.JSONDecodeError:
                # A crash can leave a partial last line; ignore it.
                if line_number and not text.endswith("}"):
                    break
                raise
            if isinstance(item, dict):
                records.append(item)
    return records


class RunJournal:
    """One applied run: metadata plus an append-only operation log."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.meta_path = directory / RUN_META
        self.ops_path = directory / OPS_LOG

    @property
    def run_id(self) -> str:
        return self.directory.name

    def load_meta(self) -> Dict[str, Any]:
        return read_json(self.meta_path)

    def save_meta(self, meta: Dict[str, Any]) -> None:
        write_json_atomic(self.meta_path, meta)

    def append(self, record: Dict[str, Any]) -> None:
        append_jsonl(self.ops_path, record)

    def operations(self) -> List[Dict[str, Any]]:
        return read_jsonl(self.ops_path)

    @classmethod
    def create(
        cls,
        target: Path,
        *,
        mode: str,
        planned: List[Dict[str, str]],
    ) -> "RunJournal":
        run_id = new_run_id()
        directory = runs_dir(target) / run_id
        directory.mkdir(parents=True, exist_ok=False)
        journal = cls(directory)
        meta = {
            "id": run_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "target": str(target),
            "mode": mode,
            "status": "in_progress",
            "planned": planned,
            "created_dirs": [],
            "moved_count": 0,
        }
        journal.save_meta(meta)
        journal.ops_path.touch()
        _fsync_dir(directory)
        return journal


def _run_sort_key(journal: RunJournal) -> Tuple[str, str]:
    created = ""
    try:
        created = str(journal.load_meta().get("created_at") or "")
    except (OSError, ValueError, json.JSONDecodeError):
        created = ""
    return (created, journal.run_id)


def iter_runs(target: Path) -> Iterator[RunJournal]:
    root = runs_dir(target)
    if not root.is_dir():
        return
    journals = [
        RunJournal(entry)
        for entry in root.iterdir()
        if entry.is_dir() and (entry / RUN_META).is_file()
    ]
    for journal in sorted(journals, key=_run_sort_key):
        yield journal


def list_runs(target: Path) -> List[RunJournal]:
    return list(iter_runs(target))


def latest_undoable_run(target: Path) -> Optional[RunJournal]:
    """Return the newest run that has not already been undone."""
    candidates = []
    for journal in list_runs(target):
        try:
            meta = journal.load_meta()
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        status = meta.get("status")
        if status in {"complete", "in_progress", "partial"}:
            candidates.append(journal)
    if not candidates:
        return None
    return candidates[-1]
