"""Extract Method refactoring: move a block of statements into a new method."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from codelens.refactor.refactorer import RefactoringCommand, RefactoringError

_FUNCS = (ast.FunctionDef, ast.AsyncFunctionDef)


def _find_function(
    body: List[ast.stmt], name: str, owner: Optional[ast.ClassDef] = None
) -> Optional[Tuple[ast.AST, Optional[ast.ClassDef]]]:
    """Find ``name`` (or ``Class.name``) among module- and class-level defs."""
    wanted_class, _, wanted = name.rpartition(".")
    for node in body:
        if isinstance(node, _FUNCS) and node.name == wanted:
            if not wanted_class or (owner and owner.name == wanted_class):
                return node, owner
        elif isinstance(node, ast.ClassDef):
            hit = _find_function(node.body, name, node)
            if hit:
                return hit
    return None


def _statement_lists(func: ast.AST) -> List[List[ast.stmt]]:
    lists = []
    for node in ast.walk(func):
        for attr in ("body", "orelse", "finalbody"):
            block = getattr(node, attr, None)
            if isinstance(block, list) and block and isinstance(block[0], ast.stmt):
                lists.append(block)
    return lists


def _check_block(node: ast.AST, in_loop: bool = False) -> None:
    """Reject statements that cannot move into a separate function."""
    if isinstance(node, (ast.Return, ast.Yield, ast.YieldFrom, ast.Await)):
        raise RefactoringError("Block contains return/yield/await; not supported")
    if isinstance(node, (ast.Global, ast.Nonlocal)):
        raise RefactoringError("Block uses global/nonlocal; not supported")
    if isinstance(node, (ast.Break, ast.Continue)) and not in_loop:
        raise RefactoringError("Block has break/continue that leaves the block")
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        if (node.end_lineno or 0) > node.lineno:
            raise RefactoringError("Block has a multi-line string; not supported")
    if isinstance(node, (*_FUNCS, ast.Lambda, ast.ClassDef)):
        return  # a nested scope may contain its own return statements
    loop = in_loop or isinstance(node, (ast.For, ast.While, ast.AsyncFor))
    for child in ast.iter_child_nodes(node):
        _check_block(child, loop)


class _Names(ast.NodeVisitor):
    """Collect names read and written (with first position) in some nodes."""

    def __init__(self) -> None:
        self.loaded: Dict[str, Tuple[int, int]] = {}
        self.stored: Set[str] = set()

    def visit_Name(self, node: ast.Name) -> None:  # noqa: N802
        pos = (node.lineno, node.col_offset)
        if isinstance(node.ctx, ast.Load):
            self.loaded.setdefault(node.id, pos)
        else:
            self.stored.add(node.id)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:  # noqa: N802
        if isinstance(node.target, ast.Name):
            self.loaded.setdefault(
                node.target.id, (node.target.lineno, node.target.col_offset)
            )
        self.generic_visit(node)

    def visit_alias(self, node: ast.alias) -> None:  # noqa: N802
        self.stored.add((node.asname or node.name).split(".")[0])

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:  # noqa: N802
        if node.name:
            self.stored.add(node.name)
        self.generic_visit(node)

    def _define(self, node) -> None:
        self.stored.add(node.name)
        self.generic_visit(node)

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _define  # noqa: N815


def _names_in(nodes: List[ast.AST]) -> _Names:
    collector = _Names()
    for node in nodes:
        collector.visit(node)
    return collector


def _definitely_assigned(block: List[ast.stmt]) -> Set[str]:
    """Names bound by top-level simple statements of the block."""
    names: Set[str] = set()
    for stmt in block:
        if isinstance(stmt, (ast.Assign, ast.AnnAssign, ast.AugAssign, *_FUNCS)):
            names |= _names_in([stmt]).stored
        elif isinstance(stmt, (ast.Import, ast.ImportFrom, ast.ClassDef)):
            names |= _names_in([stmt]).stored
    return names


class ExtractMethodRefactoring(RefactoringCommand):
    """Extract the statements on lines ``start``-``end`` of ``function``.

    Parameters of the new method are the variables the block reads that were
    defined earlier; return values are the variables it writes that the rest
    of the function reads afterwards.
    """

    def __init__(
        self,
        root: Path,
        file: Path,
        function: str,
        start: int,
        end: int,
        new_name: str,
    ) -> None:
        super().__init__(root)
        self.file = self.root / file
        self.function = function
        self.start = start
        self.end = end
        self.new_name = new_name

    @property
    def description(self) -> str:
        return (
            f"Extract Method '{self.new_name}' from {self.function} "
            f"(lines {self.start}-{self.end})"
        )

    # -- helpers ---------------------------------------------------------
    def _trim(self, lines: List[str]) -> Tuple[int, int]:
        start, end = self.start, self.end
        while start <= end and (
            not lines[start - 1].strip() or lines[start - 1].strip().startswith("#")
        ):
            start += 1
        while end >= start and (
            not lines[end - 1].strip() or lines[end - 1].strip().startswith("#")
        ):
            end -= 1
        return start, end

    @staticmethod
    def _select(func, start: int, end: int) -> List[ast.stmt]:
        for block in _statement_lists(func):
            for i, first in enumerate(block):
                if first.lineno != start:
                    continue
                for j in range(i, len(block)):
                    if block[j].end_lineno == end:
                        return block[i : j + 1]
        ranges = ", ".join(
            f"{s.lineno}-{s.end_lineno}" for s in func.body  # type: ignore[attr-defined]
        )
        raise RefactoringError(
            f"Lines {start}-{end} are not whole consecutive statements. "
            f"Top-level statement ranges in the function: {ranges}"
        )

    def _analyse(self, func, block: List[ast.stmt], is_method: bool):
        first, last = block[0].lineno, block[-1].end_lineno
        inside = _names_in(block)
        outside_nodes = [
            n
            for n in ast.walk(func)
            if isinstance(n, ast.Name) and not first <= n.lineno <= last
        ]
        args = func.args
        arg_names = {a.arg for a in args.posonlyargs + args.args + args.kwonlyargs}
        if args.vararg:
            arg_names.add(args.vararg.arg)
        if args.kwarg:
            arg_names.add(args.kwarg.arg)
        before = _names_in(
            [s for s in func.body if s.lineno < first and s.end_lineno < first]
        )
        defined_before = arg_names | before.stored
        # names bound by statements that begin before the block but enclose it
        defined_before |= {
            n.id
            for n in outside_nodes
            if isinstance(n.ctx, ast.Store) and n.lineno < first
        }
        used_after = {n.id for n in outside_nodes if isinstance(n.ctx, ast.Load)}
        ordered = sorted(inside.loaded.items(), key=lambda item: item[1])
        params = [
            name
            for name, _ in ordered
            if name in defined_before and not (is_method and name == "self")
        ]
        outputs = sorted(inside.stored & used_after)
        safe = _definitely_assigned(block) | set(params)
        for name in outputs:
            if name not in safe:
                raise RefactoringError(
                    f"Variable '{name}' is only conditionally assigned in the "
                    "block and used afterwards; choose a different range"
                )
        return params, outputs

    def _locate(self, tree: ast.Module):
        """Find the target function and check that extraction is supported."""
        hit = _find_function(tree.body, self.function)
        if hit is None:
            raise RefactoringError(f"Function '{self.function}' not found")
        func, owner = hit
        if any(
            isinstance(n, _FUNCS) and n.name == self.new_name
            for n in ast.walk(owner or tree)
        ):
            raise RefactoringError(f"'{self.new_name}' already exists")
        first_arg = func.args.args[0].arg if func.args.args else ""
        if owner is not None and first_arg != "self":
            raise RefactoringError("Only instance methods and functions are supported")
        return func, owner

    @staticmethod
    def _reindent(block_lines: List[str], indent: str, body_indent: str) -> List[str]:
        """Move the block from its old indentation to the new function body."""
        result = []
        for line in block_lines:
            if not line.strip():
                result.append(line)
            elif line.startswith(indent):
                result.append(body_indent + line[len(indent) :])
            else:
                raise RefactoringError("Inconsistent indentation in the block")
        return result

    # -- main --------------------------------------------------------------
    def plan(self) -> Dict[Path, str]:  # pylint: disable=too-many-locals
        if not self.new_name.isidentifier():
            raise RefactoringError(f"'{self.new_name}' is not a valid name")
        source = self.file.read_text(encoding="utf-8")
        tree = ast.parse(source)
        lines = source.splitlines(keepends=True)
        func, owner = self._locate(tree)
        is_method = owner is not None

        start, end = self._trim(lines)
        block = self._select(func, start, end)
        for stmt in block:
            _check_block(stmt)
        params, outputs = self._analyse(func, block, is_method)

        indent = lines[start - 1][: block[0].col_offset]
        func_indent = lines[func.lineno - 1][: func.col_offset]
        body_indent = lines[func.body[0].lineno - 1][: func.body[0].col_offset]
        extracted = self._reindent(lines[start - 1 : end], indent, body_indent)

        signature = (["self"] if is_method else []) + params
        new_def = [f"{func_indent}def {self.new_name}({', '.join(signature)}):\n"]
        new_def += extracted
        if outputs:
            new_def.append(f"{body_indent}return {', '.join(outputs)}\n")
        target = f"self.{self.new_name}" if is_method else self.new_name
        call = f"{target}({', '.join(params)})"
        if outputs:
            call = f"{', '.join(outputs)} = {call}"

        gap = ["\n"] if owner is not None or func_indent else ["\n", "\n"]
        new_lines = (
            lines[: start - 1]
            + [f"{indent}{call}\n"]
            + lines[end : func.end_lineno]
            + gap
            + new_def
            + lines[func.end_lineno :]
        )
        return {self.file: "".join(new_lines)}
