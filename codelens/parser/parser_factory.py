"""Factory that returns the right CodeParser for a language (Factory pattern)."""

from __future__ import annotations

from typing import Callable, Dict

from codelens.parser.base import CodeParser
from codelens.parser.python_parser import PythonParser


class UnsupportedLanguageError(ValueError):
    """Raised when no parser is registered for the requested language."""


class ParserFactory:
    """Creates parsers by language name; new languages can be registered."""

    _registry: Dict[str, Callable[[], CodeParser]] = {"python": PythonParser}

    @classmethod
    def register(cls, language: str, builder: Callable[[], CodeParser]) -> None:
        """Make ``language`` available, e.g. ``register('java', JavaParser)``."""
        cls._registry[language.lower()] = builder

    @classmethod
    def supported_languages(cls) -> list:
        """Names of all registered languages."""
        return sorted(cls._registry)

    @classmethod
    def create(cls, language: str = "python") -> CodeParser:
        """Return a new parser for ``language``."""
        try:
            builder = cls._registry[language.lower()]
        except KeyError as exc:
            known = ", ".join(cls.supported_languages())
            raise UnsupportedLanguageError(
                f"No parser for '{language}'. Supported: {known}"
            ) from exc
        return builder()
