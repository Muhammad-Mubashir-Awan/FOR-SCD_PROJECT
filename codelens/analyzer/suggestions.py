"""Refactoring suggestions for detected smells, ranked by estimated impact."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import TypeAlias

from codelens.analyzer.rules import (
    DUPLICATE_CODE,
    GOD_CLASS,
    HIGH_COUPLING,
    LONG_METHOD,
    Smell,
)

AdviceDetails: TypeAlias = tuple[str, str, float]

# kind -> (technique, advice, weight). Weight reflects how much a fix usually helps.
_ADVICE: dict[str, AdviceDetails] = {
    LONG_METHOD: (
        "Extract Method",
        "Move cohesive blocks into small, well-named methods.",
        1.0,
    ),
    GOD_CLASS: (
        "Extract Class / Move Method",
        "Split responsibilities into separate classes.",
        1.5,
    ),
    HIGH_COUPLING: (
        "Introduce Facade / Move Method",
        "Group related imports behind one module and remove unused imports.",
        1.2,
    ),
    DUPLICATE_CODE: (
        "Extract Method",
        "Pull the repeated block into one shared function.",
        1.3,
    ),
}

_DEFAULT_ADVICE: AdviceDetails = (
    "Review manually",
    "Inspect this code.",
    1.0,
)


@dataclass(frozen=True)
class Suggestion:
    """One refactoring suggestion."""

    smell: Smell
    technique: str
    advice: str
    impact: float


def suggest(smells: Iterable[Smell]) -> list[Suggestion]:
    """Create suggestions, highest estimated impact first."""
    result: list[Suggestion] = []

    for smell in smells:
        technique, advice, weight = _ADVICE.get(
            smell.kind,
            _DEFAULT_ADVICE,
        )

        impact = round(smell.severity * weight, 2)

        result.append(
            Suggestion(
                smell=smell,
                technique=technique,
                advice=advice,
                impact=impact,
            )
        )

    return sorted(result, key=lambda suggestion: -suggestion.impact)
