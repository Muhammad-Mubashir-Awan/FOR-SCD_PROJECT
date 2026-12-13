"""Refactoring commands with undo (Command pattern) and the Refactorer invoker."""

from __future__ import annotations

import ast
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from codelens.analyzer.metrics import ComparisonRow, compare_metrics, compute_metrics
from codelens.analyzer.smell_detector import SmellDetector
from codelens.parser.python_parser import PythonParser

JOURNAL_DIR = ".codelens"
JOURNAL_FILE = "journal.json"


class RefactoringError(Exception):
    """Raised when a refactoring cannot be applied safely."""


class RefactoringCommand(ABC):
    """A refactoring with ``execute()`` and ``undo()``.

    Subclasses only implement ``plan()``, which computes the new file contents
    without touching the disk (so it doubles as a dry run). ``execute`` is the
    template method: plan, verify that the result still parses, back up, write.
    """

    def __init__(self, root: Path) -> None:
        self.root = Path(root).resolve()
        self._backup: Dict[Path, str] = {}
        self.executed = False

    @property
    @abstractmethod
    def description(self) -> str:
        """Human-readable summary, e.g. "Rename 'a' to 'b'"."""

    @abstractmethod
    def plan(self) -> Dict[Path, str]:
        """Return {file: new_source} for every file that must change."""

    def execute(self) -> List[Path]:
        """Apply the refactoring and return the changed files."""
        if self.executed:
            raise RefactoringError("Command was already executed")
        changes = self.plan()
        for path, text in changes.items():
            try:
                ast.parse(text)
            except SyntaxError as exc:
                raise RefactoringError(
                    f"Refactoring would break {path.name}: {exc}"
                ) from exc
        self._backup = {p: p.read_text(encoding="utf-8") for p in changes}
        for path, text in changes.items():
            path.write_text(text, encoding="utf-8")
        self.executed = True
        return sorted(changes)

    def undo(self) -> None:
        """Restore the files exactly as they were before ``execute``."""
        if not self.executed:
            raise RefactoringError("Nothing to undo")
        for path, text in self._backup.items():
            path.write_text(text, encoding="utf-8")
        self.executed = False

    def backup(self) -> Dict[Path, str]:
        """Original contents of the changed files (valid after ``execute``)."""
        return dict(self._backup)


@dataclass
class RefactoringReport:
    """Outcome of one applied refactoring, with before/after evidence."""

    description: str
    changed_files: List[Path]
    comparison: List[ComparisonRow] = field(default_factory=list)
    smells_before: int = 0
    smells_after: int = 0


class Refactorer:
    """Invoker: runs commands, keeps the undo history and a persistent journal."""

    def __init__(self, root: Path, detector: Optional[SmellDetector] = None) -> None:
        self.root = Path(root).resolve()
        self.detector = detector or SmellDetector.default()
        self._history: List[RefactoringCommand] = []
        self._parser = PythonParser()

    def _snapshot(self):
        project = self._parser.parse_project(self.root)
        return compute_metrics(project), len(self.detector.detect(project))

    def run(self, command: RefactoringCommand) -> RefactoringReport:
        """Execute ``command`` and report metrics before and after."""
        before, smells_before = self._snapshot()
        changed = command.execute()
        self._history.append(command)
        self._journal_push(command)
        after, smells_after = self._snapshot()
        return RefactoringReport(
            command.description,
            changed,
            compare_metrics(before, after),
            smells_before,
            smells_after,
        )

    def undo_last(self) -> str:
        """Undo the most recent refactoring (even from an earlier process)."""
        if self._history:
            command = self._history.pop()
            command.undo()
            entries = self._journal_load()
            if entries:
                entries.pop()
                self._journal_save(entries)
            return command.description
        entries = self._journal_load()
        if not entries:
            raise RefactoringError("No refactoring to undo")
        entry = entries.pop()
        for rel, text in entry["files"].items():
            (self.root / rel).write_text(text, encoding="utf-8")
        self._journal_save(entries)
        return entry["description"]

    # -- journal ---------------------------------------------------------
    @property
    def _journal_path(self) -> Path:
        return self.root / JOURNAL_DIR / JOURNAL_FILE

    def _journal_load(self) -> List[dict]:
        try:
            return json.loads(self._journal_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []

    def _journal_save(self, entries: List[dict]) -> None:
        self._journal_path.parent.mkdir(parents=True, exist_ok=True)
        self._journal_path.write_text(json.dumps(entries, indent=2), encoding="utf-8")

    def _journal_push(self, command: RefactoringCommand) -> None:
        entries = self._journal_load()
        files = {
            str(path.relative_to(self.root)): text
            for path, text in command.backup().items()
        }
        entries.append({"description": command.description, "files": files})
        self._journal_save(entries)
