"""Abstract parser interface shared by every supported language."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Tuple

from codelens.parser.models import ProjectModel


class CodeParser(ABC):
    """Turns a source tree into a language-independent ProjectModel."""

    extensions: Tuple[str, ...] = ()

    @abstractmethod
    def parse_project(self, root: Path) -> ProjectModel:
        """Parse every supported file below ``root``."""
