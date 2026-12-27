"""Smell rules. Each rule is a Strategy plugged into SmellDetector (M5)."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TypeAlias

from codelens.analyzer.config import Thresholds
from codelens.parser.models import (
    MethodInfo,
    ModuleInfo,
    ProjectModel,
)

LineEntry: TypeAlias = tuple[int, str]
ModuleLines: TypeAlias = dict[str, list[LineEntry]]
WindowLocation: TypeAlias = tuple[str, int]
WindowIndex: TypeAlias = dict[str, list[WindowLocation]]
DuplicateStarts: TypeAlias = dict[str, dict[int, str]]
ConsecutiveRuns: TypeAlias = list[list[int]]

LONG_METHOD = "Long Method"
GOD_CLASS = "God Class"
HIGH_COUPLING = "High Coupling"
DUPLICATE_CODE = "Duplicate Code"
MIN_DUPLICATE_LINES = 2

_TRIVIAL_LINES = {"else:", "try:", "finally:", "pass", "continue", "break", "return"}
_NO_WORDS = re.compile(r"^\W*$")


@dataclass(frozen=True)
class Smell:
    """A detected code smell."""

    kind: str
    location: str
    path: str
    line: int
    message: str
    value: float
    limit: float

    @property
    def severity(self) -> float:
        """How far the value is above the limit (1.0 = exactly at the limit)."""
        return round(self.value / self.limit, 2) if self.limit else 0.0


class SmellRule(ABC):
    """Strategy interface: one rule finds one kind of smell."""

    name: str = "smell"

    def __init__(self, thresholds: Thresholds) -> None:
        self.thresholds = thresholds

    @abstractmethod
    def check(self, project: ProjectModel) -> list[Smell]:
        """Return every smell of this kind found in ``project``."""


def _path_of(project: ProjectModel, module_name: str) -> str:
    for module in project.modules:
        if module.name == module_name:
            return str(module.path)
    return module_name


class LongMethodRule(SmellRule):
    """Method too long or too complex."""

    name = LONG_METHOD

    def check(self, project: ProjectModel) -> list[Smell]:
        limits = self.thresholds
        smells: list[Smell] = []

        for method in project.all_methods():
            path = _path_of(project, method.module)

            if method.lines > limits.max_method_lines:
                smells.append(
                    Smell(
                        LONG_METHOD,
                        method.qualified_name,
                        path,
                        method.lineno,
                        f"{method.lines} lines (limit {limits.max_method_lines})",
                        method.lines,
                        limits.max_method_lines,
                    )
                )

            if method.complexity > limits.max_complexity:
                smells.append(
                    Smell(
                        LONG_METHOD,
                        method.qualified_name,
                        path,
                        method.lineno,
                        f"complexity {method.complexity} "
                        f"(limit {limits.max_complexity})",
                        method.complexity,
                        limits.max_complexity,
                    )
                )

        return smells


class GodClassRule(SmellRule):
    """Class with too many methods or too many lines."""

    name = GOD_CLASS

    def check(self, project: ProjectModel) -> list[Smell]:
        limits = self.thresholds
        smells: list[Smell] = []

        for cls in project.all_classes():
            path = _path_of(project, cls.module)

            if len(cls.methods) > limits.max_class_methods:
                smells.append(
                    Smell(
                        GOD_CLASS,
                        cls.qualified_name,
                        path,
                        cls.lineno,
                        f"{len(cls.methods)} methods "
                        f"(limit {limits.max_class_methods})",
                        len(cls.methods),
                        limits.max_class_methods,
                    )
                )

            if cls.lines > limits.max_class_loc:
                smells.append(
                    Smell(
                        GOD_CLASS,
                        cls.qualified_name,
                        path,
                        cls.lineno,
                        f"{cls.lines} lines (limit {limits.max_class_loc})",
                        cls.lines,
                        limits.max_class_loc,
                    )
                )

        return smells


class HighCouplingRule(SmellRule):
    """Module that imports too many other modules."""

    name = HIGH_COUPLING

    def check(self, project: ProjectModel) -> list[Smell]:
        limit = self.thresholds.max_imports
        smells: list[Smell] = []

        for module in project.modules:
            count = len(project.dependencies(module))

            if count > limit:
                smells.append(
                    Smell(
                        HIGH_COUPLING,
                        module.name,
                        str(module.path),
                        1,
                        f"imports {count} modules (limit {limit})",
                        count,
                        limit,
                    )
                )

        return smells


def normalize_lines(module: ModuleInfo) -> list[LineEntry]:
    """Strip comments, blanks, imports and trivial lines; return (lineno, text)."""
    result: list[LineEntry] = []

    for number, raw in enumerate(module.source_lines, start=1):
        text = " ".join(raw.split())

        if not text or text.startswith("#"):
            continue

        if text.startswith(("import ", "from ")) or text in _TRIVIAL_LINES:
            continue

        if _NO_WORDS.match(text):
            continue

        result.append((number, text))

    return result


class DuplicateCodeRule(SmellRule):
    """Identical normalized line blocks, and methods with identical AST bodies."""

    name = DUPLICATE_CODE

    def check(self, project: ProjectModel) -> list[Smell]:
        return self._block_duplicates(project) + self._ast_duplicates(project)

    def _block_duplicates(self, project: ProjectModel) -> list[Smell]:
        size = self.thresholds.duplicate_block_lines
        lines, windows = self._index_windows(project, size)
        starts = self._duplicate_starts(windows, size)
        smells: list[Smell] = []

        for mod, found in starts.items():
            for run in _runs(sorted(found)):
                first = run[0]
                count = run[-1] - first + size

                p_mod, p_idx = self._partner(windows[found[first]], mod, first, size)

                line = lines[mod][first][0]
                other = f"{p_mod}:{lines[p_mod][p_idx][0]}"

                smells.append(
                    Smell(
                        DUPLICATE_CODE,
                        f"{mod}:{line}",
                        _path_of(project, mod),
                        line,
                        f"{count} duplicated lines, also at {other}",
                        count,
                        size,
                    )
                )

        return smells

    @staticmethod
    def _index_windows(
        project: ProjectModel,
        size: int,
    ) -> tuple[ModuleLines, WindowIndex]:
        """Hash every window of ``size`` normalized lines of every module."""
        lines: ModuleLines = {}
        windows: WindowIndex = {}

        for module in project.modules:
            norm = normalize_lines(module)
            lines[module.name] = norm

            for idx in range(len(norm) - size + 1):
                key = "\n".join(text for _, text in norm[idx : idx + size])
                windows.setdefault(key, []).append((module.name, idx))

        return lines, windows

    @staticmethod
    def _duplicate_starts(
        windows: WindowIndex,
        size: int,
    ) -> DuplicateStarts:
        """Window starts that have an identical, non-overlapping partner."""
        starts: DuplicateStarts = {}

        for key, places in windows.items():
            for mod, idx in places:
                if any(
                    other_mod != mod or abs(other_idx - idx) >= size
                    for other_mod, other_idx in places
                ):
                    starts.setdefault(mod, {})[idx] = key

        return starts

    @staticmethod
    def _partner(
        places: list[WindowLocation],
        mod: str,
        idx: int,
        size: int,
    ) -> WindowLocation:
        for other_mod, other_idx in places:
            if other_mod != mod or abs(other_idx - idx) >= size:
                return other_mod, other_idx

        return mod, idx

    def _ast_duplicates(self, project: ProjectModel) -> list[Smell]:
        minimum = max(self.thresholds.duplicate_block_lines - 1, MIN_DUPLICATE_LINES)
        groups: dict[str, list[MethodInfo]] = {}

        for method in project.all_methods():
            if method.lines >= minimum and method.name != "__init__":
                groups.setdefault(method.fingerprint, []).append(method)

        smells: list[Smell] = []

        for members in groups.values():
            if len(members) < 2:
                continue

            first = members[0]

            for other in members[1:]:
                smells.append(
                    Smell(
                        DUPLICATE_CODE,
                        other.qualified_name,
                        _path_of(project, other.module),
                        other.lineno,
                        f"identical body to {first.qualified_name}",
                        other.lines,
                        minimum,
                    )
                )

        return smells


def _runs(numbers: list[int]) -> ConsecutiveRuns:
    """Group a sorted list of ints into runs of consecutive values."""
    runs: ConsecutiveRuns = []
    seen: set[int] = set()

    for number in numbers:
        if number in seen:
            continue

        seen.add(number)

        if runs and runs[-1][-1] == number - 1:
            runs[-1].append(number)
        else:
            runs.append([number])

    return runs
