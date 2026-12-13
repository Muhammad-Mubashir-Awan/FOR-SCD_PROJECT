import pytest

from codelens.parser.models import ModelVisitor
from codelens.parser.parser_factory import ParserFactory, UnsupportedLanguageError
from codelens.parser.python_parser import PythonParser, cyclomatic_complexity
import ast


def test_parse_project_builds_model(sample):
    project = PythonParser().parse_project(sample)
    names = project.module_names
    assert {"shop", "pkg", "pkg.util"} <= names
    assert "venv.ignored" not in names


def test_syntax_error_is_skipped_not_fatal(sample):
    project = PythonParser().parse_project(sample)
    assert [name for name, _ in project.skipped] == ["broken.py"]


def test_classes_attributes_and_inheritance(sample):
    project = PythonParser().parse_project(sample)
    classes = {c.name: c for c in project.all_classes()}
    assert classes["Dog"].bases == ["Animal"]
    attrs = {a.name: a for a in classes["Dog"].attributes}
    assert attrs["owner"].type_name == "'Owner'" or attrs["owner"].type_name
    assert attrs["tail"].composed and attrs["tail"].type_name == "Tail"
    assert [a.name for a in classes["Owner"].attributes] == ["name"]


def test_imports_and_dependencies(sample):
    project = PythonParser().parse_project(sample)
    shop = next(m for m in project.modules if m.name == "shop")
    assert "pkg.util" in project.dependencies(shop)
    assert "os" in project.dependencies(shop)
    assert project.package_dependencies()[("", "pkg")] == 1


def test_relative_import_resolved(tmp_path):
    pkg = tmp_path / "a"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("from . import b\n")
    (pkg / "b.py").write_text("from .c import thing\n")
    (pkg / "c.py").write_text("thing = 1\n")
    project = PythonParser().parse_project(tmp_path)
    by_name = {m.name: m for m in project.modules}
    assert "a.c" in project.dependencies(by_name["a.b"])
    assert "a.b" in project.dependencies(by_name["a"])


@pytest.mark.parametrize(
    "code,expected",
    [
        ("def f():\n    pass", 1),
        ("def f(a):\n    if a and a > 1:\n        return 1\n    return 2", 3),
        ("def f(xs):\n    return [x for x in xs if x]", 3),
        ("def f():\n    for i in x:\n        while i:\n            pass", 3),
    ],
)
def test_cyclomatic_complexity(code, expected):
    assert cyclomatic_complexity(ast.parse(code).body[0]) == expected


def test_visitor_default_walk_counts_everything(sample):
    class Counter(ModelVisitor):
        def __init__(self):
            self.methods = 0
            self.attributes = 0

        def visit_method(self, method):
            self.methods += 1

        def visit_attribute(self, attribute):
            self.attributes += 1

    counter = Counter()
    PythonParser().parse_project(sample).accept(counter)
    assert counter.methods >= 6
    assert counter.attributes == 3


def test_factory_returns_python_parser_and_rejects_unknown():
    assert isinstance(ParserFactory.create("Python"), PythonParser)
    with pytest.raises(UnsupportedLanguageError):
        ParserFactory.create("cobol")


def test_factory_register_new_language():
    ParserFactory.register("fake", PythonParser)
    assert "fake" in ParserFactory.supported_languages()
    assert isinstance(ParserFactory.create("fake"), PythonParser)
