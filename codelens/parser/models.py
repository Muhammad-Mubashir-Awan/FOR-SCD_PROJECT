"""Project model recovered from source code, plus the ModelVisitor base class.

The model is a tree: ProjectModel -> ModuleInfo -> ClassInfo -> MethodInfo and
AttributeInfo. Every node has ``accept(visitor)`` so new operations (metrics,
UML writing) can be added without modifying the model classes (Visitor pattern).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Set, Tuple

STDLIB_FUTURE = "__future__"


class ModelVisitor:
    """Base visitor. The default methods simply walk the children."""

    def visit_project(self, project: "ProjectModel") -> None:
        """Visit every module of the project."""
        for module in project.modules:
            module.accept(self)

    def visit_module(self, module: "ModuleInfo") -> None:
        """Visit the classes and functions of a module."""
        for cls in module.classes:
            cls.accept(self)
        for func in module.functions:
            func.accept(self)

    def visit_class(self, cls: "ClassInfo") -> None:
        """Visit the attributes and methods of a class."""
        for attr in cls.attributes:
            attr.accept(self)
        for method in cls.methods:
            method.accept(self)

    def visit_attribute(self, attribute: "AttributeInfo") -> None:
        """Visit one attribute (no children)."""

    def visit_method(self, method: "MethodInfo") -> None:
        """Visit one method or function (no children)."""


@dataclass
class AttributeInfo:
    """A class or instance attribute."""

    name: str
    type_name: Optional[str] = None
    composed: bool = False  # True when the class creates the object itself
    lineno: int = 0

    def accept(self, visitor: ModelVisitor) -> None:
        """Dispatch to ``visitor.visit_attribute``."""
        visitor.visit_attribute(self)


@dataclass
class MethodInfo:
    """A method (inside a class) or a module-level function."""

    name: str
    lineno: int
    end_lineno: int
    params: List[str] = field(default_factory=list)
    complexity: int = 1
    owner: str = ""  # class name, empty for module-level functions
    fingerprint: str = ""  # hash of the normalized AST body, for duplicates
    module: str = ""

    @property
    def lines(self) -> int:
        """Number of source lines the method spans."""
        return self.end_lineno - self.lineno + 1

    @property
    def qualified_name(self) -> str:
        """Dotted name such as ``module.Class.method``."""
        parts = [self.module, self.owner, self.name]
        return ".".join(p for p in parts if p)

    def accept(self, visitor: ModelVisitor) -> None:
        """Dispatch to ``visitor.visit_method``."""
        visitor.visit_method(self)


@dataclass
class ClassInfo:
    """A class definition."""

    name: str
    lineno: int
    end_lineno: int
    module: str = ""
    bases: List[str] = field(default_factory=list)
    methods: List[MethodInfo] = field(default_factory=list)
    attributes: List[AttributeInfo] = field(default_factory=list)

    @property
    def lines(self) -> int:
        """Number of source lines the class spans."""
        return self.end_lineno - self.lineno + 1

    @property
    def qualified_name(self) -> str:
        """Dotted name such as ``module.Class``."""
        return f"{self.module}.{self.name}" if self.module else self.name

    def accept(self, visitor: ModelVisitor) -> None:
        """Dispatch to ``visitor.visit_class``."""
        visitor.visit_class(self)


@dataclass
class ModuleInfo:
    """One Python source file."""

    name: str
    path: Path
    loc: int = 0  # non-blank, non-comment lines
    classes: List[ClassInfo] = field(default_factory=list)
    functions: List[MethodInfo] = field(default_factory=list)
    imports: List[str] = field(default_factory=list)
    source_lines: List[str] = field(default_factory=list)
    is_package_init: bool = False

    @property
    def package(self) -> str:
        """Dotted package that contains this module ('' for a top-level file)."""
        if self.is_package_init:
            return self.name
        return self.name.rpartition(".")[0]

    def accept(self, visitor: ModelVisitor) -> None:
        """Dispatch to ``visitor.visit_module``."""
        visitor.visit_module(self)


@dataclass
class ProjectModel:
    """The whole analyzed project."""

    root: Path
    modules: List[ModuleInfo] = field(default_factory=list)
    skipped: List[Tuple[str, str]] = field(default_factory=list)  # (file, reason)

    def accept(self, visitor: ModelVisitor) -> None:
        """Dispatch to ``visitor.visit_project``."""
        visitor.visit_project(self)

    @property
    def module_names(self) -> Set[str]:
        """Dotted names of all modules in the project."""
        return {m.name for m in self.modules}

    def all_classes(self) -> Iterator[ClassInfo]:
        """Iterate over every class in the project."""
        for module in self.modules:
            yield from module.classes

    def all_methods(self) -> Iterator[MethodInfo]:
        """Iterate over every method and module-level function."""
        for module in self.modules:
            for cls in module.classes:
                yield from cls.methods
            yield from module.functions

    def resolve_import(self, imported: str) -> Optional[str]:
        """Map an import string to a project module, or None if it is external."""
        names = self.module_names
        parts = imported.split(".")
        while parts:
            candidate = ".".join(parts)
            if candidate in names:
                return candidate
            parts.pop()
        return None

    def dependencies(self, module: ModuleInfo) -> Set[str]:
        """Distinct modules imported by ``module``.

        Project modules are reported by full name, external ones by their top-level
        package. ``__future__`` imports and self-imports are ignored.
        """
        result: Set[str] = set()
        for imported in module.imports:
            if imported.split(".")[0] == STDLIB_FUTURE:
                continue
            internal = self.resolve_import(imported)
            target = internal if internal else imported.split(".")[0]
            if target != module.name:
                result.add(target)
        return result

    def package_dependencies(self) -> Dict[Tuple[str, str], int]:
        """Count imports between different packages: {(from, to): count}."""
        by_name = {m.name: m for m in self.modules}
        edges: Dict[Tuple[str, str], int] = {}
        for module in self.modules:
            for dep in self.dependencies(module):
                target = by_name.get(dep)
                if target is None or target.package == module.package:
                    continue
                key = (module.package, target.package)
                edges[key] = edges.get(key, 0) + 1
        return edges
