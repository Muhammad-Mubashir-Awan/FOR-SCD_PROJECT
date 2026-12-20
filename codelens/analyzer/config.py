"""Configurable smell thresholds (requirement M5)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any, Mapping, TypeAlias, cast


ThresholdOverrides: TypeAlias = Mapping[str, int | None]


class ConfigError(ValueError):
    """Raised when a configuration file or value is invalid."""


@dataclass
class Thresholds:
    """Limits above which a smell is reported. Defaults follow the project brief."""

    max_method_lines: int = 30
    max_complexity: int = 10
    max_class_methods: int = 15
    max_class_loc: int = 400
    max_imports: int = 8
    duplicate_block_lines: int = 5

    def __post_init__(self) -> None:
        for item in fields(self):
            value = getattr(self, item.name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                raise ConfigError(f"{item.name} must be a positive integer")

    @classmethod
    def from_file(cls, path: Path) -> Thresholds:
        """Load thresholds from a JSON file; missing keys keep their default."""
        try:
            data: Any = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ConfigError(f"Cannot read config {path}: {exc}") from exc

        if not isinstance(data, dict):
            raise ConfigError("Config file must contain a JSON object")

        known = {item.name for item in fields(cls)}
        unknown = set(data) - known

        if unknown:
            raise ConfigError(
                f"Unknown config keys: {', '.join(sorted(unknown))}"
            )

        return cls(**cast(dict[str, int], data))

    def with_overrides(self, overrides: ThresholdOverrides) -> Thresholds:
        """Return a copy where every non-None override replaces the value."""
        values = asdict(self)
        values.update(
            {key: value for key, value in overrides.items() if value is not None}
        )
        return Thresholds(**values)
