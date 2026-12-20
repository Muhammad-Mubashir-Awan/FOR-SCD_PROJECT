"""Command-line entry point: ``codelens <command>``."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import List, Optional

from codelens.analyzer.config import ConfigError, Thresholds
from codelens.cli.job import AnalysisJob
from codelens.git_ops.repo_manager import RepoError, RepoManager
from codelens.refactor.extract_method import ExtractMethodRefactoring
from codelens.refactor.refactorer import Refactorer, RefactoringError
from codelens.refactor.rename import RenameRefactoring
from codelens.report.summary import ReportData, render_text

THRESHOLD_OPTIONS = {
    "--max-method-lines": "max_method_lines",
    "--max-complexity": "max_complexity",
    "--max-class-methods": "max_class_methods",
    "--max-class-loc": "max_class_loc",
    "--max-imports": "max_imports",
    "--duplicate-lines": "duplicate_block_lines",
}


def build_parser() -> argparse.ArgumentParser:
    """Define all sub-commands."""
    parser = argparse.ArgumentParser(
        prog="codelens", description="Analyze Python repositories and refactor them."
    )
    parser.add_argument("--version", action="version", version="CodeLens Lite 1.0.0")
    sub = parser.add_subparsers(dest="command", required=True)

    analyze = sub.add_parser("analyze", help="clone/analyze a repo, write the report")
    analyze.add_argument("source", help="GitHub URL or local folder")
    analyze.add_argument("--out", default="codelens_out", help="output folder")
    analyze.add_argument("--workspace", default="codelens_workspace")
    analyze.add_argument("--config", help="JSON file with thresholds")
    analyze.add_argument("--render", action="store_true", help="render PNG diagrams")
    for flag, dest in THRESHOLD_OPTIONS.items():
        analyze.add_argument(flag, dest=dest, type=int, help="override a threshold")

    clone = sub.add_parser("clone", help="clone a GitHub repository")
    clone.add_argument("url")
    clone.add_argument("--dest", default=None)

    pull = sub.add_parser("pull", help="pull updates of a cloned repository")
    pull.add_argument("path")

    branches = sub.add_parser("branches", help="list branches of a cloned repository")
    branches.add_argument("path")

    refactor = sub.add_parser("refactor", help="apply an automated refactoring")
    kinds = refactor.add_subparsers(dest="kind", required=True)
    rename = kinds.add_parser("rename", help="rename an identifier project-wide")
    rename.add_argument("path")
    rename.add_argument("old")
    rename.add_argument("new")
    extract = kinds.add_parser("extract", help="extract lines into a new method")
    extract.add_argument("path")
    extract.add_argument("file", help="file relative to path")
    extract.add_argument("function", help="function or Class.method")
    extract.add_argument("start", type=int)
    extract.add_argument("end", type=int)
    extract.add_argument("new_name")

    undo = sub.add_parser("undo", help="undo the last refactoring")
    undo.add_argument("path")
    return parser


def _thresholds(args: argparse.Namespace) -> Thresholds:
    base = Thresholds.from_file(Path(args.config)) if args.config else Thresholds()
    overrides = {key: getattr(args, key) for key in THRESHOLD_OPTIONS.values()}
    return base.with_overrides(overrides)


def _cmd_analyze(args: argparse.Namespace) -> int:
    job = AnalysisJob(
        source=args.source,
        out_dir=Path(args.out),
        workspace=Path(args.workspace),
        thresholds=_thresholds(args),
        render=args.render,
    )
    result = job.run()
    data = ReportData(
        job.root.name,
        result.metrics,
        result.suggestions,
        result.diagram_files,
        list(result.project.skipped),
    )
    print(render_text(data, top=10))
    print(f"Full report written to {Path(args.out).resolve()}")
    return 0


def _cmd_refactor(args: argparse.Namespace) -> int:
    root = Path(args.path)
    if args.kind == "rename":
        command = RenameRefactoring(root, args.old, args.new)
    else:
        command = ExtractMethodRefactoring(
            root, Path(args.file), args.function, args.start, args.end, args.new_name
        )
    report = Refactorer(root).run(command)
    print(f"Applied: {report.description}")
    for path in report.changed_files:
        print(f"  changed {path}")
    print(f"Smells: {report.smells_before} -> {report.smells_after}")
    for row in report.comparison:
        print(f"  {row.metric:<20} {row.before} -> {row.after}")
    print("Run 'codelens undo <path>' to revert.")
    return 0


def run(args: argparse.Namespace) -> int:
    """Dispatch a parsed command line."""
    manager = RepoManager()
    if args.command == "analyze":
        return _cmd_analyze(args)
    if args.command == "clone":
        dest = Path(args.dest or manager.repo_name(args.url))
        print(f"Cloned into {manager.clone(args.url, dest)}")
    elif args.command == "pull":
        print(manager.pull(Path(args.path)) or "Already up to date.")
    elif args.command == "branches":
        print("\n".join(manager.branches(Path(args.path))))
    elif args.command == "refactor":
        return _cmd_refactor(args)
    elif args.command == "undo":
        print(f"Undone: {Refactorer(Path(args.path)).undo_last()}")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    logging.basicConfig(level=logging.WARNING, format="warning: %(message)s")
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except (RepoError, RefactoringError, ConfigError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # pylint: disable=broad-except
        print(f"unexpected error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
