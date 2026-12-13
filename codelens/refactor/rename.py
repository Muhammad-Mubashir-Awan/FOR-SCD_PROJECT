"""Rename refactoring: change an identifier everywhere it is used."""

from __future__ import annotations

import ast
import keyword
import re
from pathlib import Path
from typing import Dict, List, Set, Tuple

from codelens.parser.python_parser import iter_python_files
from codelens.refactor.refactorer import RefactoringCommand, RefactoringError

Position = Tuple[int, int]  # (1-based line, byte column)


def _find_positions(tree: ast.AST, lines: List[str], old: str) -> Set[Position]:
    """Locate every identifier token named ``old`` using AST node positions."""
    found: Set[Position] = set()
    pattern = re.compile(rf"\b{re.escape(old)}\b")
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == old:
            found.add((node.lineno, node.col_offset))
        elif isinstance(node, ast.Attribute) and node.attr == old:
            found.add((node.end_lineno, node.end_col_offset - len(old.encode())))
        elif isinstance(node, ast.arg) and node.arg == old:
            found.add((node.lineno, node.col_offset))
        elif isinstance(node, ast.keyword) and node.arg == old:
            found.add((node.lineno, node.col_offset))
        elif isinstance(node, ast.alias) and node.name == old:
            found.add((node.lineno, node.col_offset))
        elif (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and node.name == old
        ):
            text = lines[node.lineno - 1].encode()
            match = re.compile(rb"\b(?:def|class)\s+(" + old.encode() + rb")\b").search(
                text, node.col_offset
            )
            if match:
                found.add((node.lineno, match.start(1)))
        elif isinstance(node, ast.ExceptHandler) and node.name == old:
            text = lines[node.lineno - 1].encode()
            match = re.compile(rb"\bas\s+(" + old.encode() + rb")\b").search(text)
            if match:
                found.add((node.lineno, match.start(1)))
        elif isinstance(node, (ast.Global, ast.Nonlocal)) and old in node.names:
            text = lines[node.lineno - 1]
            for match in pattern.finditer(text, node.col_offset):
                found.add((node.lineno, len(text[: match.start()].encode())))
    return found


def _apply(source: str, positions: Set[Position], old: str, new: str) -> str:
    lines = source.splitlines(keepends=True)
    old_b, new_b = old.encode(), new.encode()
    by_line: Dict[int, List[int]] = {}
    for line_no, col in positions:
        by_line.setdefault(line_no, []).append(col)
    for line_no, cols in by_line.items():
        data = lines[line_no - 1].encode()
        for col in sorted(cols, reverse=True):
            if data[col : col + len(old_b)] != old_b:
                raise RefactoringError(
                    f"Unexpected text at line {line_no}, column {col}"
                )
            data = data[:col] + new_b + data[col + len(old_b) :]
        lines[line_no - 1] = data.decode()
    return "".join(lines)


class RenameRefactoring(RefactoringCommand):
    """Rename a function, method, class, variable, parameter or attribute.

    The rename is name-based (not type-aware): every identifier token with the
    old name is renamed. String literals and comments are left unchanged.
    """

    def __init__(self, root: Path, old_name: str, new_name: str) -> None:
        super().__init__(root)
        self.old_name = old_name
        self.new_name = new_name

    @property
    def description(self) -> str:
        return f"Rename '{self.old_name}' to '{self.new_name}'"

    def _validate(self) -> None:
        if not self.old_name.isidentifier():
            raise RefactoringError(f"'{self.old_name}' is not a valid identifier")
        if not self.new_name.isidentifier() or keyword.iskeyword(self.new_name):
            raise RefactoringError(f"'{self.new_name}' is not a valid new name")
        if self.old_name == self.new_name:
            raise RefactoringError("Old and new names are the same")

    def plan(self) -> Dict[Path, str]:
        self._validate()
        changes: Dict[Path, str] = {}
        for path in iter_python_files(self.root):
            source = path.read_text(encoding="utf-8")
            try:
                tree = ast.parse(source)
            except SyntaxError:
                continue  # unparsable files are left untouched
            lines = source.splitlines()
            if _find_positions(tree, lines, self.new_name):
                raise RefactoringError(
                    f"'{self.new_name}' is already used in {path.name}; "
                    "choose an unused name"
                )
            positions = _find_positions(tree, lines, self.old_name)
            if positions:
                changes[path] = _apply(source, positions, self.old_name, self.new_name)
        if not changes:
            raise RefactoringError(f"Identifier '{self.old_name}' was not found")
        return changes
