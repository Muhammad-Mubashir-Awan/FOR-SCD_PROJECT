"""SmellDetector runs a list of pluggable SmellRule strategies."""

from __future__ import annotations

from collections.abc import Iterable

from codelens.analyzer.config import Thresholds
from codelens.analyzer.rules import (
    DuplicateCodeRule,
    GodClassRule,
    HighCouplingRule,
    LongMethodRule,
    Smell,
    SmellRule,
)
from codelens.parser.models import ProjectModel


class SmellDetector:
    """Context of the Strategy pattern: it does not know any concrete rule."""

    def __init__(self, rules: Iterable[SmellRule] = ()) -> None:
        self.rules: list[SmellRule] = list(rules)

    @classmethod
    def default(
        cls,
        thresholds: Thresholds | None = None,
    ) -> SmellDetector:
        """Detector with the four mandatory rules."""
        limits = thresholds if thresholds is not None else Thresholds()

        default_rules: list[SmellRule] = [
            LongMethodRule(limits),
            GodClassRule(limits),
            HighCouplingRule(limits),
            DuplicateCodeRule(limits),
        ]

        return cls(default_rules)

    def register(self, rule: SmellRule) -> None:
        """Plug in an additional rule without changing the detector."""
        self.rules.append(rule)

    def detect(self, project: ProjectModel) -> list[Smell]:
        """Run all rules; the most severe smells come first."""
        found: list[Smell] = []

        for rule in self.rules:
            found.extend(rule.check(project))

        return sorted(
            found,
            key=lambda smell: (
                -smell.severity,
                smell.kind,
                smell.location,
            ),
        )
