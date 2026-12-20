"""Metrics computed by a ModelVisitor (requirement M6)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, TypeAlias

from codelens.parser.models import (
    ClassInfo,
    MethodInfo,
    ModelVisitor,
    ModuleInfo,
    ProjectModel,
)


MetricSummary: TypeAlias = dict[str, int | float]


@dataclass
class MethodMetric:
    """Size and complexity of one method."""

    qualified_name: str
    lines: int
    complexity: int


@dataclass
class ModuleMetric:
    """Size and coupling of one module."""

    name: str
    loc: int
    classes: int
    methods: int
    coupling: int


@dataclass
class ProjectMetrics:
    """All metrics for a project."""

    total_loc: int = 0
    modules: int = 0
    classes: int = 0
    methods: int = 0
    skipped_files: int = 0
    method_metrics: list[MethodMetric] = field(default_factory=list)
    module_metrics: list[ModuleMetric] = field(default_factory=list)

    @property
    def average_complexity(self) -> float:
        """Mean cyclomatic complexity over all methods."""
        if not self.method_metrics:
            return 0.0

        total = sum(metric.complexity for metric in self.method_metrics)
        return round(total / len(self.method_metrics), 2)

    @property
    def max_complexity(self) -> int:
        """Highest cyclomatic complexity of any method."""
        return max(
            (metric.complexity for metric in self.method_metrics),
            default=0,
        )

    @property
    def average_coupling(self) -> float:
        """Mean module coupling."""
        if not self.module_metrics:
            return 0.0

        total = sum(metric.coupling for metric in self.module_metrics)
        return round(total / len(self.module_metrics), 2)

    def summary(self) -> MetricSummary:
        """Headline numbers used in reports and before/after comparisons."""
        return {
            "Lines of code": self.total_loc,
            "Modules": self.modules,
            "Classes": self.classes,
            "Methods": self.methods,
            "Average complexity": self.average_complexity,
            "Max complexity": self.max_complexity,
            "Average coupling": self.average_coupling,
        }

    def to_dict(self) -> dict[str, Any]:
        """JSON-friendly representation."""
        data = asdict(self)
        data["summary"] = self.summary()
        return data


class MetricsVisitor(ModelVisitor):
    """Walks the model once and gathers LOC, counts, complexity and coupling."""

    def __init__(self, project: ProjectModel) -> None:
        self.project = project
        self.result = ProjectMetrics(skipped_files=len(project.skipped))
        self._current = ModuleMetric("", 0, 0, 0, 0)

    def visit_project(self, project: ProjectModel) -> None:
        super().visit_project(project)
        self.result.modules = len(project.modules)

    def visit_module(self, module: ModuleInfo) -> None:
        self._current = ModuleMetric(
            name=module.name,
            loc=module.loc,
            classes=0,
            methods=0,
            coupling=len(self.project.dependencies(module)),
        )
        self.result.module_metrics.append(self._current)
        self.result.total_loc += module.loc
        super().visit_module(module)

    def visit_class(self, cls: ClassInfo) -> None:
        self.result.classes += 1
        self._current.classes += 1
        super().visit_class(cls)

    def visit_method(self, method: MethodInfo) -> None:
        self.result.methods += 1
        self._current.methods += 1
        self.result.method_metrics.append(
            MethodMetric(
                qualified_name=method.qualified_name,
                lines=method.lines,
                complexity=method.complexity,
            )
        )


def compute_metrics(project: ProjectModel) -> ProjectMetrics:
    """Run the MetricsVisitor over ``project``."""
    visitor = MetricsVisitor(project)
    project.accept(visitor)
    return visitor.result


@dataclass
class ComparisonRow:
    """One line of a before/after table."""

    metric: str
    before: float
    after: float

    @property
    def change(self) -> float:
        """Signed difference (after minus before)."""
        return round(self.after - self.before, 2)


def compare_metrics(
    before: ProjectMetrics,
    after: ProjectMetrics,
) -> list[ComparisonRow]:
    """Build a before/after comparison of the headline metrics."""
    old = before.summary()
    new = after.summary()

    return [
        ComparisonRow(metric=key, before=old[key], after=new[key])
        for key in old
    ]
