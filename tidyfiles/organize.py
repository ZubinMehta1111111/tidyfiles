"""Plan, preview, apply, undo, and history for a target folder."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from tidyfiles.categories import JOURNAL_DIR_NAME, category_for
from tidyfiles.journal import RunJournal, latest_undoable_run, list_runs
from tidyfiles.safety import (
    SafetyError,
    ensure_operable_directory,
    move_exclusive,
    skip_reason,
    unique_destination,
)

AfterMove = Optional[Callable[[int], None]]


@dataclass(frozen=True)
class PlannedMove:
    source: Path
    destination: Path
    category: str

    @property
    def source_name(self) -> str:
        return self.source.name

    def relative_destination(self, target: Path) -> str:
        return self.destination.relative_to(target).as_posix()


@dataclass
class Plan:
    target: Path
    moves: List[PlannedMove] = field(default_factory=list)
    skipped: List[Tuple[str, str]] = field(default_factory=list)
    mode: str = "category"


@dataclass
class ApplyResult:
    target: Path
    run_id: str
    moves: List[PlannedMove]
    created_dirs: List[str]


@dataclass
class UndoItem:
    source: str
    destination: str
    status: str
    detail: str = ""


@dataclass
class UndoResult:
    target: Path
    run_id: str
    restored: List[UndoItem]
    skipped: List[UndoItem]
    changed: List[UndoItem]
    removed_dirs: List[str]

    @property
    def incomplete(self) -> bool:
        return bool(self.skipped)


def month_folder(path: Path) -> str:
    mtime = path.stat().st_mtime
    return datetime.fromtimestamp(mtime).strftime("%Y-%m")


def destination_folder(path: Path, mapping: Mapping[str, str], by_month: bool) -> str:
    if by_month:
        return month_folder(path)
    return category_for(path.name, mapping)


def build_plan(
    directory: Path,
    mapping: Mapping[str, str],
    *,
    by_month: bool = False,
) -> Plan:
    target = ensure_operable_directory(directory)
    plan = Plan(target=target, mode="month" if by_month else "category")
    reserved: List[Path] = []
    entries = sorted(target.iterdir(), key=lambda item: item.name.lower())
    for entry in entries:
        reason = skip_reason(entry)
        if reason is not None:
            if reason != "journal":
                plan.skipped.append((entry.name, reason))
            continue
        folder_name = destination_folder(entry, mapping, by_month)
        dest_dir = target / folder_name
        if dest_dir.exists() and not dest_dir.is_dir():
            raise SafetyError(
                f"Cannot create category folder {folder_name!r}: "
                f"a file already exists at {dest_dir}"
            )
        intended = dest_dir / entry.name
        destination = unique_destination(intended, reserved)
        reserved.append(destination)
        plan.moves.append(
            PlannedMove(source=entry, destination=destination, category=folder_name)
        )
    return plan


def _rel(target: Path, path: Path) -> str:
    return path.relative_to(target).as_posix()


def _ensure_dir(path: Path, created: List[str], target: Path) -> None:
    if path.is_dir():
        return
    if path.exists() or path.is_symlink():
        raise SafetyError(f"Cannot create folder {path}: path already exists")
    path.mkdir(parents=False, exist_ok=False)
    created.append(_rel(target, path))


def apply_plan(
    plan: Plan,
    *,
    after_each_move: AfterMove = None,
) -> ApplyResult:
    """Apply *plan*, writing a crash-safe journal before and during moves."""
    target = plan.target
    planned_records = [
        {
            "src": move.source_name,
            "dest": move.relative_destination(target),
        }
        for move in plan.moves
    ]
    journal = RunJournal.create(target, mode=plan.mode, planned=planned_records)
    meta = journal.load_meta()
    created_dirs: List[str] = []
    moved = 0
    try:
        for index, move in enumerate(plan.moves):
            dest_dir = move.destination.parent
            created_before = len(created_dirs)
            _ensure_dir(dest_dir, created_dirs, target)
            if len(created_dirs) != created_before:
                meta["created_dirs"] = list(created_dirs)
                journal.save_meta(meta)
            src_rel = move.source_name
            dest_rel = move.relative_destination(target)
            journal.append({"event": "move_start", "src": src_rel, "dest": dest_rel})
            move_exclusive(move.source, move.destination)
            stat_result = move.destination.stat()
            journal.append(
                {
                    "event": "move_done",
                    "src": src_rel,
                    "dest": dest_rel,
                    "size": stat_result.st_size,
                    "mtime_ns": getattr(
                        stat_result, "st_mtime_ns", int(stat_result.st_mtime * 1e9)
                    ),
                }
            )
            moved += 1
            meta["moved_count"] = moved
            journal.save_meta(meta)
            if after_each_move is not None:
                after_each_move(index)
        meta["status"] = "complete"
        meta["created_dirs"] = list(created_dirs)
        meta["moved_count"] = moved
        journal.save_meta(meta)
    except Exception:
        meta["status"] = "partial"
        meta["created_dirs"] = list(created_dirs)
        meta["moved_count"] = moved
        try:
            journal.save_meta(meta)
        except OSError:
            pass
        raise
    return ApplyResult(
        target=target,
        run_id=journal.run_id,
        moves=list(plan.moves),
        created_dirs=created_dirs,
    )


def _collect_moves(journal: RunJournal) -> List[Dict[str, object]]:
    """Rebuild the moves that may have happened, including crash windows."""
    started: Dict[str, Dict[str, object]] = {}
    order: List[str] = []
    for record in journal.operations():
        event = record.get("event")
        src = record.get("src")
        dest = record.get("dest")
        if not isinstance(src, str) or not isinstance(dest, str):
            continue
        key = src + "->" + dest
        if event == "move_start":
            if key not in started:
                order.append(key)
            started[key] = {"src": src, "dest": dest, "done": False}
        elif event == "move_done":
            current = started.get(key, {"src": src, "dest": dest})
            current["done"] = True
            current["size"] = record.get("size")
            current["mtime_ns"] = record.get("mtime_ns")
            if key not in started:
                order.append(key)
            started[key] = current
    return [started[key] for key in order]


def _file_changed(path: Path, size: object, mtime_ns: object) -> bool:
    try:
        stat_result = path.stat()
    except OSError:
        return False
    if isinstance(size, int) and stat_result.st_size != size:
        return True
    recorded_mtime = mtime_ns if isinstance(mtime_ns, int) else None
    actual_mtime = getattr(stat_result, "st_mtime_ns", None)
    if recorded_mtime is not None and actual_mtime is not None:
        return actual_mtime != recorded_mtime
    return False


def undo_last_run(directory: Path) -> UndoResult:
    target = ensure_operable_directory(directory)
    journal = latest_undoable_run(target)
    if journal is None:
        raise SafetyError(f"No tidyfiles runs to undo in {target}")
    meta = journal.load_meta()
    moves = _collect_moves(journal)
    restored: List[UndoItem] = []
    skipped: List[UndoItem] = []
    changed: List[UndoItem] = []

    for move in reversed(moves):
        src_rel = str(move["src"])
        dest_rel = str(move["dest"])
        original = target / src_rel
        current = target / dest_rel
        dest_exists = current.exists() or current.is_symlink()
        src_exists = original.exists() or original.is_symlink()

        if not dest_exists and src_exists:
            # Move never completed, or the file is already back.
            continue
        if not dest_exists and not src_exists:
            skipped.append(
                UndoItem(
                    source=src_rel,
                    destination=dest_rel,
                    status="missing",
                    detail="file was moved or deleted since this run",
                )
            )
            continue
        if dest_exists and src_exists:
            skipped.append(
                UndoItem(
                    source=src_rel,
                    destination=dest_rel,
                    status="occupied",
                    detail="original path is occupied; left the organized file in place",
                )
            )
            continue
        if current.is_symlink() or current.is_dir():
            skipped.append(
                UndoItem(
                    source=src_rel,
                    destination=dest_rel,
                    status="changed",
                    detail="organized path is no longer the original file",
                )
            )
            continue

        was_changed = False
        if move.get("done"):
            was_changed = _file_changed(current, move.get("size"), move.get("mtime_ns"))

        try:
            move_exclusive(current, original)
        except FileExistsError:
            skipped.append(
                UndoItem(
                    source=src_rel,
                    destination=dest_rel,
                    status="occupied",
                    detail="original path is occupied; left the organized file in place",
                )
            )
            continue
        except OSError as exc:
            skipped.append(
                UndoItem(
                    source=src_rel,
                    destination=dest_rel,
                    status="error",
                    detail=str(exc),
                )
            )
            continue

        restored.append(UndoItem(source=src_rel, destination=dest_rel, status="restored"))
        if was_changed:
            changed.append(
                UndoItem(
                    source=src_rel,
                    destination=dest_rel,
                    status="changed",
                    detail="file was modified after it was organized; restored anyway",
                )
            )

    removed_dirs: List[str] = []
    created_dirs = meta.get("created_dirs") or []
    if isinstance(created_dirs, list):
        for rel in reversed(created_dirs):
            if not isinstance(rel, str):
                continue
            folder = target / rel
            try:
                if folder.is_dir() and not folder.is_symlink():
                    folder.rmdir()
                    removed_dirs.append(rel)
            except OSError:
                # Not empty, or already gone.
                pass

    meta["status"] = "undone" if not skipped else "undo_partial"
    meta["undo_restored"] = len(restored)
    meta["undo_skipped"] = len(skipped)
    journal.save_meta(meta)
    journal.append(
        {
            "event": "undo",
            "restored": len(restored),
            "skipped": len(skipped),
        }
    )
    return UndoResult(
        target=target,
        run_id=journal.run_id,
        restored=restored,
        skipped=skipped,
        changed=changed,
        removed_dirs=removed_dirs,
    )


def history_rows(directory: Path) -> Tuple[Path, List[Dict[str, object]]]:
    target = ensure_operable_directory(directory)
    rows: List[Dict[str, object]] = []
    for journal in reversed(list_runs(target)):
        try:
            meta = journal.load_meta()
        except (OSError, ValueError):
            rows.append(
                {
                    "id": journal.run_id,
                    "status": "unreadable",
                    "moved_count": "?",
                    "created_at": "",
                    "mode": "",
                }
            )
            continue
        rows.append(
            {
                "id": meta.get("id", journal.run_id),
                "status": meta.get("status", "unknown"),
                "moved_count": meta.get("moved_count", 0),
                "created_at": meta.get("created_at", ""),
                "mode": meta.get("mode", ""),
            }
        )
    return target, rows


def format_preview(plan: Plan) -> str:
    lines = [f"Preview: {plan.target}", ""]
    if not plan.moves:
        lines.append("Nothing to organize.")
    else:
        count = len(plan.moves)
        noun = "file" if count == 1 else "files"
        grouping = "month modified" if plan.mode == "month" else "category"
        lines.append(f"Would move {count} {noun} by {grouping}:")
        lines.append("")
        width = max(len(move.source_name) for move in plan.moves)
        for move in plan.moves:
            dest = move.relative_destination(plan.target)
            lines.append(f"  {move.source_name:<{width}}  ->  {dest}")
        lines.append("")
        lines.append("Run again with --apply to move these files.")
    if plan.skipped:
        lines.append("")
        lines.append(_skipped_summary(plan.skipped))
    return "\n".join(lines) + "\n"


def format_apply(result: ApplyResult) -> str:
    lines = [f"Organized: {result.target}", ""]
    count = len(result.moves)
    noun = "file" if count == 1 else "files"
    lines.append(f"Moved {count} {noun}:")
    lines.append("")
    width = max((len(move.source_name) for move in result.moves), default=0)
    for move in result.moves:
        dest = move.relative_destination(result.target)
        lines.append(f"  {move.source_name:<{width}}  ->  {dest}")
    lines.append("")
    lines.append(f"Journal: {JOURNAL_DIR_NAME}/runs/{result.run_id}")
    lines.append(f"Undo with: tidyfiles undo {result.target}")
    return "\n".join(lines) + "\n"


def format_nothing(target: Path, skipped: Sequence[Tuple[str, str]]) -> str:
    lines = [f"Organized: {target}", "", "Nothing to organize."]
    if skipped:
        lines.append("")
        lines.append(_skipped_summary(skipped))
    return "\n".join(lines) + "\n"


def format_undo(result: UndoResult) -> str:
    lines = [f"Undo run {result.run_id} in {result.target}", ""]
    restored_count = len(result.restored)
    noun = "file" if restored_count == 1 else "files"
    lines.append(f"Restored {restored_count} {noun}.")
    if result.changed:
        lines.append("")
        lines.append("Changed since this run (restored anyway):")
        for item in result.changed:
            lines.append(f"  {item.destination}  ->  {item.source}")
    if result.skipped:
        lines.append("")
        lines.append("Could not restore:")
        for item in result.skipped:
            lines.append(f"  {item.destination}  ->  {item.source}  ({item.detail})")
    if result.removed_dirs:
        lines.append("")
        lines.append("Removed empty folders created by this run:")
        for name in result.removed_dirs:
            lines.append(f"  {name}")
    return "\n".join(lines) + "\n"


def format_history(target: Path, rows: Sequence[Mapping[str, object]]) -> str:
    lines = [f"History: {target}", ""]
    if not rows:
        lines.append("No tidyfiles runs recorded.")
        return "\n".join(lines) + "\n"
    for row in rows:
        created = str(row.get("created_at") or "")
        stamp = created.replace("T", " ").replace("+00:00", " UTC")
        if "." in stamp:
            head, rest = stamp.split(".", 1)
            suffix = " UTC" if rest.endswith(" UTC") else ""
            stamp = head + suffix
        moved = row.get("moved_count", 0)
        noun = "file" if moved == 1 else "files"
        status = row.get("status", "")
        mode = row.get("mode", "")
        run_id = row.get("id", "")
        lines.append(f"  {stamp}  {moved} {noun}  {status}  {mode}  {run_id}")
    return "\n".join(lines) + "\n"


def _skipped_summary(skipped: Sequence[Tuple[str, str]]) -> str:
    count = len(skipped)
    noun = "item" if count == 1 else "items"
    reasons: Dict[str, int] = {}
    for _name, reason in skipped:
        reasons[reason] = reasons.get(reason, 0) + 1
    parts = [f"{reason} ({n})" for reason, n in sorted(reasons.items())]
    return f"Skipped {count} {noun}: " + ", ".join(parts) + "."
