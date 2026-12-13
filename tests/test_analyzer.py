import json

import pytest

from codelens.analyzer.config import ConfigError, Thresholds
from codelens.analyzer.metrics import compare_metrics, compute_metrics
from codelens.analyzer.rules import (
    DUPLICATE_CODE,
    GOD_CLASS,
    HIGH_COUPLING,
    LONG_METHOD,
    GodClassRule,
    Smell,
)
from codelens.analyzer.smell_detector import SmellDetector
from codelens.analyzer.suggestions import suggest
from codelens.parser.python_parser import PythonParser


@pytest.fixture
def project(sample):
    return PythonParser().parse_project(sample)


def kinds(smells):
    return {s.kind for s in smells}


def test_metrics(project):
    metrics = compute_metrics(project)
    assert metrics.modules == 3
    assert metrics.classes == 4
    assert metrics.methods >= 6
    assert metrics.skipped_files == 1
    assert metrics.max_complexity == 4 or metrics.max_complexity >= 3
    assert metrics.average_complexity > 1
    assert metrics.to_dict()["summary"]["Classes"] == 4
    assert metrics.average_coupling >= 0


def test_empty_metrics_are_zero(tmp_path):
    metrics = compute_metrics(PythonParser().parse_project(tmp_path))
    assert metrics.average_complexity == 0
    assert metrics.average_coupling == 0


def test_default_thresholds_find_nothing_big(project):
    found = SmellDetector.default().detect(project)
    assert LONG_METHOD not in kinds(found)
    assert GOD_CLASS not in kinds(found)


def test_low_thresholds_trigger_every_smell(project):
    limits = Thresholds(
        max_method_lines=3,
        max_complexity=2,
        max_class_methods=1,
        max_class_loc=5,
        max_imports=1,
        duplicate_block_lines=4,
    )
    found = SmellDetector.default(limits).detect(project)
    assert kinds(found) == {LONG_METHOD, GOD_CLASS, HIGH_COUPLING, DUPLICATE_CODE}
    severities = [s.severity for s in found]
    assert severities == sorted(severities, reverse=True)


def test_duplicate_detection_block_and_ast(project):
    found = SmellDetector.default(Thresholds(duplicate_block_lines=4)).detect(project)
    messages = [s.message for s in found if s.kind == DUPLICATE_CODE]
    assert any("duplicated lines" in m for m in messages)
    assert any("identical body" in m for m in messages)


def test_custom_rule_can_be_plugged_in(project):
    class AlwaysRule(GodClassRule):
        name = "always"

        def check(self, project):
            return [Smell("Custom", "x", "x.py", 1, "m", 2, 1)]

    detector = SmellDetector()
    detector.register(AlwaysRule(Thresholds()))
    assert kinds(detector.detect(project)) == {"Custom"}


def test_suggestions_ranked_by_impact(project):
    found = SmellDetector.default(Thresholds(max_method_lines=3)).detect(project)
    ranked = suggest(found)
    assert ranked[0].impact >= ranked[-1].impact
    assert ranked[0].technique
    unknown = suggest([Smell("Weird", "a", "a.py", 1, "m", 2, 1)])
    assert unknown[0].technique == "Review manually"


def test_thresholds_from_file_and_overrides(tmp_path):
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({"max_imports": 3}))
    limits = Thresholds.from_file(cfg)
    assert limits.max_imports == 3 and limits.max_method_lines == 30
    assert (
        limits.with_overrides({"max_imports": None, "max_complexity": 5}).max_complexity
        == 5
    )


@pytest.mark.parametrize(
    "content", ["[1]", '{"nope": 1}', "not json", '{"max_imports": 0}']
)
def test_bad_config_raises(tmp_path, content):
    cfg = tmp_path / "c.json"
    cfg.write_text(content)
    with pytest.raises(ConfigError):
        Thresholds.from_file(cfg)


def test_missing_config_file():
    with pytest.raises(ConfigError):
        Thresholds.from_file("/does/not/exist.json")


def test_compare_metrics(project):
    metrics = compute_metrics(project)
    rows = compare_metrics(metrics, metrics)
    assert all(r.change == 0 for r in rows)
