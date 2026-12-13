"""Writes PlantUML text for the class diagram using a ModelVisitor (M3)."""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Set

from codelens.parser.models import (
    AttributeInfo,
    ClassInfo,
    MethodInfo,
    ModelVisitor,
    ProjectModel,
)

_WORDS = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NO_BASE = {"object", "?"}


def make_id(*parts: str) -> str:
    """Create a safe PlantUML identifier."""
    return re.sub(r"\W", "_", "_".join(p for p in parts if p))


def visibility(name: str) -> str:
    """UML visibility marker based on Python naming conventions."""
    if name.startswith("__") and name.endswith("__"):
        return "+"
    if name.startswith("__"):
        return "-"
    return "#" if name.startswith("_") else "+"


class ClassDiagramWriter(ModelVisitor):
    """Visitor that emits class boxes first, then relationships."""

    def __init__(self, project: ProjectModel) -> None:
        self.project = project
        self.lines: List[str] = []
        self.relations: List[str] = []
        self._by_name: Dict[str, List[ClassInfo]] = {}
        for cls in project.all_classes():
            self._by_name.setdefault(cls.name, []).append(cls)
        self._external: Set[str] = set()
        self._current: Optional[ClassInfo] = None

    def _class_id(self, cls: ClassInfo) -> str:
        return make_id(cls.module, cls.name)

    def _lookup(self, name: str, near: ClassInfo) -> Optional[ClassInfo]:
        """Find the project class called ``name``, preferring the same module."""
        candidates = self._by_name.get(name, [])
        for cand in candidates:
            if cand.module == near.module:
                return cand
        return candidates[0] if candidates else None

    def render(self) -> str:
        """Return the complete PlantUML document."""
        self.lines = [
            "@startuml",
            "hide empty members",
            "skinparam classAttributeIconSize 0",
        ]
        self.relations = []
        self._external = set()
        self.project.accept(self)
        for name in sorted(self._external):
            self.lines.append(f'class "{name}" as {make_id("ext", name)} <<external>>')
        self.lines.extend(self.relations)
        self.lines.append("@enduml")
        return "\n".join(self.lines) + "\n"

    def visit_class(self, cls: ClassInfo) -> None:
        self._current = cls
        self.lines.append(f'class "{cls.name}" as {self._class_id(cls)} {{')
        super().visit_class(cls)
        self.lines.append("}")
        self._add_relations(cls)

    def visit_attribute(self, attribute: AttributeInfo) -> None:
        text = f"{visibility(attribute.name)}{attribute.name}"
        if attribute.type_name:
            text += f" : {attribute.type_name}"
        self.lines.append(f"  {text}")

    def visit_method(self, method: MethodInfo) -> None:
        if self._current is None or method.owner != self._current.name:
            return  # module-level functions are not part of a class diagram
        params = ", ".join(p for p in method.params if p not in ("self", "cls"))
        self.lines.append(f"  {visibility(method.name)}{method.name}({params})")

    def _add_relations(self, cls: ClassInfo) -> None:
        source = self._class_id(cls)
        for base in cls.bases:
            if base in _NO_BASE:
                continue
            simple = base.split(".")[-1].split("[")[0]
            parent = self._lookup(simple, cls)
            if parent is not None:
                self.relations.append(f"{self._class_id(parent)} <|-- {source}")
            else:
                self._external.add(simple)
                self.relations.append(f"{make_id('ext', simple)} <|-- {source}")
        for attr in cls.attributes:
            for word in set(_WORDS.findall(attr.type_name or "")):
                target = self._lookup(word, cls)
                if target is None or target is cls:
                    continue
                arrow = "*--" if attr.composed else "-->"
                self.relations.append(
                    f"{source} {arrow} {self._class_id(target)} : {attr.name}"
                )


class PackageDiagramWriter:
    """Writes the package (or module) dependency diagram (M4)."""

    def __init__(self, project: ProjectModel) -> None:
        self.project = project

    def render(self) -> str:
        """Return a PlantUML package diagram built from the import structure."""
        out = ["@startuml", "skinparam packageStyle rectangle"]
        packages: Dict[str, List[str]] = {}
        for module in self.project.modules:
            packages.setdefault(module.package or "(root)", []).append(module.name)
        for package, modules in sorted(packages.items()):
            out.append(f'package "{package}" as {make_id("pkg", package)} {{')
            for name in sorted(modules):
                short = name.rpartition(".")[2] or name
                if name == package:
                    short = "__init__"
                out.append(f'  [{short}] as {make_id("mod", name)}')
            out.append("}")
        for (src, dst), count in sorted(self.project.package_dependencies().items()):
            label = f" : {count} import{'s' if count != 1 else ''}"
            out.append(
                f"{make_id('pkg', src or '(root)')} ..> "
                f"{make_id('pkg', dst or '(root)')}{label}"
            )
        out.append("@enduml")
        return "\n".join(out) + "\n"
