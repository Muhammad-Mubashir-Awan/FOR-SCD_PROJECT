"""SmellDetector runs a list of pluggable SmellRule strategies."""

from __future__ import annotations

from typing import Iterable, List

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
        self.rules: List[SmellRule] = list(rules)

    @classmethod
    def default(cls, thresholds: Thresholds = None) -> "SmellDetector":
        """Detector with the four mandatory rules."""
        limits = thresholds or Thresholds()
        return cls(
            [
                LongMethodRule(limits),
                GodClassRule(limits),
                HighCouplingRule(limits),
                DuplicateCodeRule(limits),
            ]
        )

    def register(self, rule: SmellRule) -> None:
        """Plug in an additional rule without changing the detector."""
        self.rules.append(rule)

    def detect(self, project: ProjectModel) -> List[Smell]:
        """Run all rules; the most severe smells come first."""
        found: List[Smell] = []
        for rule in self.rules:
            found.extend(rule.check(project))
        return sorted(found, key=lambda s: (-s.severity, s.kind, s.location))
