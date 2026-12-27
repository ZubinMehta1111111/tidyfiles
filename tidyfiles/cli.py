"""Command-line interface for tidyfiles."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional, Sequence

from tidyfiles import __version__
from tidyfiles.categories import ConfigError, load_config
from tidyfiles.organize import (
    apply_plan,
    build_plan,
    format_apply,
    format_history,
    format_nothing,
    format_preview,
    format_undo,
    history_rows,
    undo_last_run,
)
from tidyfiles.safety import SafetyError

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tidyfiles",
        description=(
            "Organize a messy folder by file type. "
            "By default, only a preview is shown. Pass --apply to move files."
        ),
        epilog=(
            "commands:\n"
            "  tidyfiles [DIR]              preview planned moves\n"
            "  tidyfiles --apply [DIR]      move files and record a journal\n"
            "  tidyfiles undo [DIR]         restore the last applied run\n"
            "  tidyfiles history [DIR]      list recorded runs\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "directory",
        nargs="?",
        default=".",
        help="folder to organize (default: current directory)",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="move files; without this flag, only a preview is printed",
    )
    parser.add_argument(
        "--by-month",
        action="store_true",
        help="group files into YYYY-MM folders by modification time",
    )
    parser.add_argument(
        "--config",
        metavar="PATH",
        help="JSON config file with custom categories",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"tidyfiles {__version__}",
    )
    return parser


def build_simple_parser(command: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=f"tidyfiles {command}",
        description={
            "undo": "Restore files moved by the last tidyfiles run.",
            "history": "List tidyfiles runs recorded in a folder.",
        }[command],
    )
    parser.add_argument(
        "directory",
        nargs="?",
        default=".",
        help="folder to inspect (default: current directory)",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if args_list and args_list[0] in {"undo", "history"}:
        return _run_subcommand(args_list[0], args_list[1:])
    parser = build_parser()
    try:
        args = parser.parse_args(args_list)
    except SystemExit as exc:
        code = exc.code
        return EXIT_USAGE if code not in (0, None) else EXIT_OK

    directory = Path(args.directory)
    config_path = Path(args.config) if args.config else None
    try:
        mapping = load_config(config_path, required=config_path is not None)
        plan = build_plan(directory, mapping, by_month=args.by_month)
        if not args.apply:
            sys.stdout.write(format_preview(plan))
            return EXIT_OK
        if not plan.moves:
            sys.stdout.write(format_nothing(plan.target, plan.skipped))
            return EXIT_OK
        result = apply_plan(plan)
        sys.stdout.write(format_apply(result))
        return EXIT_OK
    except (SafetyError, ConfigError) as exc:
        sys.stderr.write(f"tidyfiles: {exc}\n")
        return EXIT_ERROR
    except OSError as exc:
        sys.stderr.write(f"tidyfiles: {exc}\n")
        sys.stderr.write("If some files were already moved, run tidyfiles undo.\n")
        return EXIT_ERROR


def _run_subcommand(command: str, args_list: List[str]) -> int:
    parser = build_simple_parser(command)
    try:
        args = parser.parse_args(args_list)
    except SystemExit as exc:
        code = exc.code
        return EXIT_USAGE if code not in (0, None) else EXIT_OK
    directory = Path(args.directory)
    try:
        if command == "undo":
            result = undo_last_run(directory)
            sys.stdout.write(format_undo(result))
            return EXIT_ERROR if result.incomplete else EXIT_OK
        target, rows = history_rows(directory)
        sys.stdout.write(format_history(target, rows))
        return EXIT_OK
    except SafetyError as exc:
        sys.stderr.write(f"tidyfiles: {exc}\n")
        return EXIT_ERROR
    except OSError as exc:
        sys.stderr.write(f"tidyfiles: {exc}\n")
        return EXIT_ERROR
