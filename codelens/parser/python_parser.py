"""Python parser built on the standard ``ast`` module (requirement M2)."""

from __future__ import annotations

import ast
import hashlib
import logging
import re
from pathlib import Path
from typing import Iterator, List, Optional

from codelens.parser.base import CodeParser
from codelens.parser.models import (
    AttributeInfo,
    ClassInfo,
    MethodInfo,
    ModuleInfo,
    ProjectModel,
)

LOGGER = logging.getLogger(__name__)

IGNORED_DIRS = {
    "venv",
    "env",
    "node_modules",
    "build",
    "dist",
    "site-packages",
    "__pycache__",
}

_FUNC_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_BRANCH_NODES = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.ExceptHandler,
    ast.IfExp,
    ast.Assert,
)
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def iter_python_files(root: Path) -> Iterator[Path]:
    """Yield every .py file below ``root``, skipping hidden and vendored folders."""
    for path in sorted(root.rglob("*.py")):
        parts = path.relative_to(root).parts[:-1]
        if any(p.startswith(".") or p in IGNORED_DIRS for p in parts):
            continue
        yield path


def cyclomatic_complexity(node: ast.AST) -> int:
    """McCabe complexity: 1 + number of decision points inside ``node``."""
    score = 1
    for child in ast.walk(node):
        if isinstance(child, _BRANCH_NODES):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += len(child.values) - 1
        elif isinstance(child, ast.comprehension):
            score += 1 + len(child.ifs)
        elif type(child).__name__ == "match_case":
            score += 1
    return score


def body_fingerprint(node: ast.AST) -> str:
    """Hash of a function body's AST, ignoring docstring, names and positions."""
    body = list(getattr(node, "body", []))
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        body = body[1:]
    dump = ast.dump(ast.Module(body=body, type_ignores=[]))
    return hashlib.md5(dump.encode("utf-8")).hexdigest()  # nosec - not security


def count_code_lines(lines: List[str]) -> int:
    """Count lines that are neither blank nor pure comments."""
    return sum(1 for line in lines if line.strip() and not line.strip().startswith("#"))


def _type_names(annotation: Optional[ast.AST]) -> Optional[str]:
    """Flatten an annotation such as ``List[Foo]`` to the string 'List[Foo]'."""
    if annotation is None:
        return None
    try:
        return ast.unparse(annotation)
    except ValueError:  # pragma: no cover - defensive
        return None


class _ClassBuilder:
    """Collects methods and attributes of one ClassDef."""

    def __init__(self, node: ast.ClassDef, module_name: str) -> None:
        self.node = node
        self.module_name = module_name
        self.info = ClassInfo(
            name=node.name,
            lineno=node.lineno,
            end_lineno=node.end_lineno or node.lineno,
            module=module_name,
            bases=[_type_names(b) or "?" for b in node.bases],
        )
        self._seen = set()

    def build(self) -> ClassInfo:
        """Walk the class body and fill in the ClassInfo."""
        for item in self.node.body:
            if isinstance(item, _FUNC_NODES):
                self.info.methods.append(
                    make_method(item, self.module_name, self.node.name)
                )
                self._collect_instance_attributes(item)
            elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                self._add(item.target.id, _type_names(item.annotation), False, item)
            elif isinstance(item, ast.Assign):
                for target in item.targets:
                    if isinstance(target, ast.Name):
                        self._add(target.id, None, False, item)
        return self.info

    def _add(self, name: str, type_name, composed: bool, node: ast.AST) -> None:
        if name in self._seen:
            return
        self._seen.add(name)
        self.info.attributes.append(
            AttributeInfo(name, type_name, composed, getattr(node, "lineno", 0))
        )

    def _collect_instance_attributes(self, func: ast.AST) -> None:
        """Find ``self.x = ...`` assignments and guess the type of ``x``."""
        param_types = {
            a.arg: _type_names(a.annotation)
            for a in func.args.args + func.args.kwonlyargs
            if a.annotation is not None
        }
        for node in ast.walk(func):
            targets: List[ast.AST] = []
            annotation = None
            value = None
            if isinstance(node, ast.Assign):
                targets, value = node.targets, node.value
            elif isinstance(node, ast.AnnAssign):
                targets, value = [node.target], node.value
                annotation = _type_names(node.annotation)
            for target in targets:
                if (
                    isinstance(target, ast.Attribute)
                    and isinstance(target.value, ast.Name)
                    and target.value.id == "self"
                ):
                    type_name, composed = self._guess_type(
                        annotation, value, param_types
                    )
                    self._add(target.attr, type_name, composed, node)

    @staticmethod
    def _guess_type(annotation, value, param_types):
        if annotation:
            return annotation, False
        if isinstance(value, ast.Call):
            func = value.func
            if isinstance(func, ast.Name) and func.id[:1].isupper():
                return func.id, True
            if isinstance(func, ast.Attribute) and func.attr[:1].isupper():
                return func.attr, True
        if isinstance(value, ast.Name) and value.id in param_types:
            return param_types[value.id], False
        return None, False


def make_method(node, module_name: str, owner: str = "") -> MethodInfo:
    """Build a MethodInfo from a FunctionDef node."""
    args = node.args
    names = [a.arg for a in args.posonlyargs + args.args + args.kwonlyargs]
    return MethodInfo(
        name=node.name,
        lineno=node.lineno,
        end_lineno=node.end_lineno or node.lineno,
        params=names,
        complexity=cyclomatic_complexity(node),
        owner=owner,
        fingerprint=body_fingerprint(node),
        module=module_name,
    )


class PythonParser(CodeParser):
    """Parses .py files into a ProjectModel."""

    extensions = (".py",)

    def parse_project(self, root: Path) -> ProjectModel:
        """Parse all Python files below ``root``; broken files are skipped."""
        root = Path(root).resolve()
        project = ProjectModel(root=root)
        for path in iter_python_files(root):
            rel = path.relative_to(root)
            try:
                module = self.parse_file(path, root)
            except (SyntaxError, UnicodeDecodeError, ValueError) as exc:
                LOGGER.warning("Skipping %s: %s", rel, exc)
                project.skipped.append((str(rel), f"{type(exc).__name__}: {exc}"))
                continue
            project.modules.append(module)
        return project

    def parse_file(self, path: Path, root: Path) -> ModuleInfo:
        """Parse one file. Raises SyntaxError for invalid code."""
        source = Path(path).read_text(encoding="utf-8")
        rel = Path(path).resolve().relative_to(Path(root).resolve())
        parts = list(rel.with_suffix("").parts)
        is_init = parts[-1] == "__init__"
        if is_init:
            parts = parts[:-1]
        name = ".".join(parts) if parts else rel.stem
        return self.parse_source(source, name, rel, is_init)

    def parse_source(
        self, source: str, name: str, path: Path, is_init: bool = False
    ) -> ModuleInfo:
        """Parse a source string into a ModuleInfo."""
        tree = ast.parse(source)
        lines = source.splitlines()
        module = ModuleInfo(
            name=name,
            path=Path(path),
            loc=count_code_lines(lines),
            source_lines=lines,
            is_package_init=is_init,
        )
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                module.classes.append(_ClassBuilder(node, name).build())
            elif isinstance(node, _FUNC_NODES):
                module.functions.append(make_method(node, name))
        module.imports = self._collect_imports(tree, module)
        return module

    @staticmethod
    def _collect_imports(tree: ast.AST, module: ModuleInfo) -> List[str]:
        """Return the distinct imported module names (relative ones resolved)."""
        found: List[str] = []
        base = module.name if module.is_package_init else module.package
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                prefix = node.module or ""
                if node.level:
                    pkg_parts = base.split(".") if base else []
                    keep = len(pkg_parts) - (node.level - 1)
                    pkg = ".".join(pkg_parts[: max(keep, 0)])
                    prefix = ".".join(p for p in (pkg, prefix) if p)
                if prefix:
                    found.append(prefix)
                    found.extend(f"{prefix}.{a.name}" for a in node.names)
        return sorted(set(found))
