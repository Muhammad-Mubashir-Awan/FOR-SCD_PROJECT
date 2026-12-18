import importlib.util
import textwrap
from pathlib import Path

import pytest

from codelens.refactor.extract_method import ExtractMethodRefactoring
from codelens.refactor.refactorer import Refactorer, RefactoringError
from codelens.refactor.rename import RenameRefactoring


def load(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write(tmp_path, text, name="m.py"):
    (tmp_path / name).write_text(
        textwrap.dedent(text),
        encoding="utf-8"
    )
    return tmp_path / name

def test_rename_function_across_files(tmp_path):
    write(tmp_path, "def calc(a):\n    return a\n\nprint(calc(1))\n", "a.py")
    write(tmp_path, "from a import calc\nvalue = calc(2)\n", "b.py")
    command = RenameRefactoring(tmp_path, "calc", "compute")
    command.execute()
    assert "calc" not in (tmp_path / "a.py").read_text()
    assert "from a import compute" in (tmp_path / "b.py").read_text()
    command.undo()
    assert "calc" in (tmp_path / "a.py").read_text()


def test_rename_covers_attr_keyword_class_except_global(tmp_path):
    path = write(
        tmp_path,
        """
        counter = 0

        class Box:
            def __init__(self, size):
                self.size = size

        def build(size=1):
            global counter
            try:
                return Box(size=size)
            except ValueError as size_err:
                raise size_err

        print(Box(size=3).size)
        """,
    )
    RenameRefactoring(tmp_path, "size", "width").execute()
    text = path.read_text()
    assert "size" not in text.replace("size_err", "")
    assert "Box(width=width)" in text and ".width" in text
    RenameRefactoring(tmp_path, "counter", "total").execute()
    assert "global total" in path.read_text()
    RenameRefactoring(tmp_path, "size_err", "problem").execute()
    assert "as problem" in path.read_text()
    RenameRefactoring(tmp_path, "Box", "Crate").execute()
    assert "class Crate" in path.read_text()
    load(path)  # still importable


def test_rename_handles_non_ascii_lines(tmp_path):
    path = write(tmp_path, "s = 'é'; name = 1; print(name)\n")
    RenameRefactoring(tmp_path, "name", "label").execute()
    assert path.read_text(encoding="utf-8") == (
        "s = 'é'; label = 1; print(label)\n"
    )


@pytest.mark.parametrize(
    "old,new,message",
    [
        ("1x", "y", "not a valid"),
        ("a", "class", "not a valid"),
        ("a", "a", "same"),
        ("zzz", "yyy", "not found"),
        ("a", "b", "already used"),
    ],
)
def test_rename_errors(tmp_path, old, new, message):
    write(tmp_path, "a = 1\nb = 2\n")
    with pytest.raises(RefactoringError, match=message):
        RenameRefactoring(tmp_path, old, new).execute()


def test_rename_skips_broken_files(tmp_path):
    write(tmp_path, "def f(:\n", "bad.py")
    write(tmp_path, "x = 1\n", "ok.py")
    RenameRefactoring(tmp_path, "x", "y").execute()
    assert (tmp_path / "ok.py").read_text() == "y = 1\n"


METHOD_SRC = """
class Shop:
    def total(self, items, tax):
        subtotal = 0
        for item in items:
            subtotal += item * 2
        rate = tax / 100
        result = subtotal * (1 + rate)
        return result
"""


def test_extract_method_keeps_behaviour(tmp_path):
    path = write(tmp_path, METHOD_SRC)
    before = load(path).Shop().total([1, 2, 3], 10)
    command = ExtractMethodRefactoring(
        tmp_path, Path("m.py"), "Shop.total", 4, 6, "compute_subtotal"
    )
    command.execute()
    text = path.read_text()
    assert "def compute_subtotal(self, items):" in text
    assert "subtotal = self.compute_subtotal(items)" in text
    assert load(path).Shop().total([1, 2, 3], 10) == before
    command.undo()
    assert path.read_text() == textwrap.dedent(METHOD_SRC)


def test_extract_function_with_two_outputs(tmp_path):
    path = write(
        tmp_path,
        """
        def stats(values):
            lo = min(values)
            hi = max(values)
            spread = hi - lo
            return lo, hi, spread
        """,
    )
    ExtractMethodRefactoring(tmp_path, Path("m.py"), "stats", 3, 4, "bounds").execute()
    text = path.read_text()
    assert "hi, lo = bounds(values)" in text
    assert load(path).stats([3, 9, 5]) == (3, 9, 6)


def test_extract_inside_loop_with_loop_carried_value(tmp_path):
    path = write(
        tmp_path,
        """
        def run(items):
            total = 0
            for item in items:
                bonus = item * 2
                total = total + bonus
            return total
        """,
    )
    ExtractMethodRefactoring(tmp_path, Path("m.py"), "run", 5, 5, "add_bonus").execute()
    assert load(path).run([1, 2, 3]) == 12


def test_extract_trims_blank_and_comment_edges(tmp_path):
    path = write(
        tmp_path,
        """
        def f(a):
            # setup
            b = a + 1
            c = b * 2

            return c
        """,
    )
    ExtractMethodRefactoring(tmp_path, Path("m.py"), "f", 3, 6, "step").execute()
    assert load(path).f(1) == 4


@pytest.mark.parametrize(
    "src,start,end,message",
    [
        ("def f(a):\n    if a:\n        return 1\n    return 2\n", 2, 3, "return"),
        ("def f(a):\n    x = 1\n    y = x\n    return y\n", 3, 3, "x"),
        (
            "def f(a):\n    for i in a:\n        if i:\n            break\n    return 1\n",
            4,
            4,
            "break",
        ),
        ("def f(a):\n    s = '''a\n    b'''\n    return s\n", 2, 3, "multi-line"),
        ("def f(a):\n    if a:\n        z = 1\n    return z\n", 2, 3, "conditionally"),
        ("def f(a):\n    a = 1\n    a = 2\n    return a\n", 3, 4, "return"),
    ],
)
def test_extract_unsafe_cases_are_rejected_or_valid(tmp_path, src, start, end, message):
    write(tmp_path, src)
    command = ExtractMethodRefactoring(tmp_path, Path("m.py"), "f", start, end, "g")
    if message == "x":  # x is a parameter of the new function: allowed
        command.execute()
        return
    with pytest.raises(RefactoringError, match=message):
        command.execute()


def test_extract_errors(tmp_path):
    write(tmp_path, METHOD_SRC)
    with pytest.raises(RefactoringError, match="not found"):
        ExtractMethodRefactoring(tmp_path, Path("m.py"), "nope", 4, 5, "g").execute()
    with pytest.raises(RefactoringError, match="not whole"):
        ExtractMethodRefactoring(tmp_path, Path("m.py"), "total", 5, 5, "g").execute()
    with pytest.raises(RefactoringError, match="not a valid"):
        ExtractMethodRefactoring(tmp_path, Path("m.py"), "total", 4, 6, "1g").execute()
    with pytest.raises(RefactoringError, match="already exists"):
        ExtractMethodRefactoring(
            tmp_path, Path("m.py"), "total", 4, 6, "total"
        ).execute()


def test_command_cannot_run_twice_or_undo_before_run(tmp_path):
    write(tmp_path, "a = 1\n")
    command = RenameRefactoring(tmp_path, "a", "b")
    with pytest.raises(RefactoringError):
        command.undo()
    command.execute()
    with pytest.raises(RefactoringError):
        command.execute()


def test_refactorer_reports_and_undoes_from_journal(tmp_path):
    path = write(tmp_path, METHOD_SRC)
    original = path.read_text()
    report = Refactorer(tmp_path).run(
        ExtractMethodRefactoring(tmp_path, Path("m.py"), "Shop.total", 4, 6, "sub")
    )
    assert report.changed_files == [path.resolve()]
    methods = next(r for r in report.comparison if r.metric == "Methods")
    assert methods.after == methods.before + 1
    # new Refactorer instance = new process: undo must use the journal
    assert "Shop.total" in Refactorer(tmp_path).undo_last()
    assert path.read_text() == original
    with pytest.raises(RefactoringError):
        Refactorer(tmp_path).undo_last()


def test_refactorer_in_memory_undo(tmp_path):
    path = write(tmp_path, "a = 1\n")
    refactorer = Refactorer(tmp_path)
    refactorer.run(RenameRefactoring(tmp_path, "a", "b"))
    refactorer.undo_last()
    assert path.read_text() == "a = 1\n"
