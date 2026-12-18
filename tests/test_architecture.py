"""The architecture rules of the SCD document, checked on the real source."""

from pathlib import Path

from codelens.parser.python_parser import PythonParser

ROOT = Path(__file__).resolve().parent.parent


def package_graph():
    """Package dependency graph of codelens itself (tests excluded)."""
    project = PythonParser().parse_project(ROOT)
    graph = {}
    for src, dst in project.package_dependencies():
        if src.startswith("codelens") and dst.startswith("codelens"):
            graph.setdefault(src, set()).add(dst)
    return graph


def has_cycle(graph):
    def visit(node, path):
        if node in path:
            return True
        return any(visit(nxt, path | {node}) for nxt in graph.get(node, ()))

    return any(visit(node, frozenset()) for node in graph)


def test_no_circular_package_dependencies():
    assert not has_cycle(package_graph())


def test_lowest_layer_depends_on_no_other_package():
    graph = package_graph()
    assert "codelens.parser" not in graph
    assert "codelens.git_ops" not in graph


def test_cli_is_the_only_package_that_uses_the_top_layer():
    graph = package_graph()
    users = {src for src, targets in graph.items() if "codelens.cli" in targets}
    assert users <= {"codelens"}  # only the __main__ module
