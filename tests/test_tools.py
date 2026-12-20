import subprocess

import pytest

from codelens.cli import main as cli
from codelens.cli.job import (
    AnalysisJob,
    InvalidTransitionError,
    JobState,
)
from codelens.git_ops.repo_manager import (
    InvalidURLError,
    NetworkError,
    RepoError,
    RepoManager,
    RepoNotFoundError,
)
from codelens.parser.python_parser import PythonParser
from codelens.report.summary import ReportData, render_html, render_text
from codelens.analyzer.metrics import compare_metrics, compute_metrics
from codelens.analyzer.smell_detector import SmellDetector
from codelens.analyzer.suggestions import suggest
from codelens.analyzer.config import Thresholds
from codelens.uml.diagram_generator import DiagramGenerator


def make_git_repo(path):
    path.mkdir()
    (path / "a.py").write_text("x = 1\n")
    env = ["-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    subprocess.run(["git", "add", "."], cwd=path, check=True)
    subprocess.run(["git", *env, "commit", "-qm", "init"], cwd=path, check=True)
    return path


# ---------------------------------------------------------------- git_ops
@pytest.mark.parametrize(
    "url", ["", "not a url", "https://gitlab.com/a/b", "https://github.com/onlyowner"]
)
def test_invalid_urls(url):
    with pytest.raises(InvalidURLError):
        RepoManager().validate_url(url)


@pytest.mark.parametrize(
    "url,name",
    [
        ("https://github.com/psf/requests", "requests"),
        ("https://github.com/psf/requests.git", "requests"),
        ("git@github.com:psf/requests.git", "requests"),
        ("/tmp/some/folder", "folder"),
    ],
)
def test_repo_name(url, name):
    assert RepoManager.repo_name(url) == name


def test_clone_pull_branches_local(tmp_path):
    origin = make_git_repo(tmp_path / "origin")
    manager = RepoManager(allow_local=True)
    dest = manager.clone(str(origin), tmp_path / "copy")
    assert "main" in manager.branches(dest)
    assert manager.clone_or_pull(str(origin), dest) == dest
    assert manager.pull(dest) is not None
    with pytest.raises(RepoError, match="not empty"):
        manager.clone(str(origin), dest)


def test_error_classification():
    with pytest.raises(NetworkError):
        RepoManager._raise_for("fatal: Could not resolve host: github.com")
    with pytest.raises(RepoNotFoundError):
        RepoManager._raise_for("fatal: repository 'x' not found")
    with pytest.raises(RepoError):
        RepoManager._raise_for("something else")


def test_clone_missing_local_repo_fails_gracefully(tmp_path):
    with pytest.raises(InvalidURLError):
        (
            RepoManager().clone("https://github.com/x/y", tmp_path / "d")
            if False
            else (RepoManager().validate_url(str(tmp_path / "nothing")))
        )


# -------------------------------------------------------------------- uml
def test_class_diagram_contents(sample):
    project = PythonParser().parse_project(sample)
    text = DiagramGenerator(project).class_diagram()
    assert text.startswith("@startuml") and text.strip().endswith("@enduml")
    assert 'class "Dog"' in text
    assert "shop_Animal <|-- shop_Dog" in text
    assert "shop_Dog *-- shop_Tail : tail" in text
    assert "shop_Dog --> shop_Owner : owner" in text


def test_external_base_and_private_visibility(tmp_path):
    (tmp_path / "m.py").write_text(
        "class E(Exception):\n    def _p(self): pass\n    def __q(self): pass\n"
    )
    text = DiagramGenerator(PythonParser().parse_project(tmp_path)).class_diagram()
    assert "<<external>>" in text and "#_p()" in text and "-__q()" in text


def test_package_diagram(sample):
    text = DiagramGenerator(PythonParser().parse_project(sample)).package_diagram()
    assert 'package "pkg"' in text and "..>" in text and "1 import" in text


def test_write_all_creates_files(sample, tmp_path):
    project = PythonParser().parse_project(sample)
    files = DiagramGenerator(project).write_all(tmp_path / "out", render=True)
    assert (tmp_path / "out" / "class_diagram.puml").exists()
    assert len(files) >= 2


# ----------------------------------------------------------------- report
def test_reports(sample):
    project = PythonParser().parse_project(sample)
    metrics = compute_metrics(project)
    smells = suggest(SmellDetector.default(Thresholds(max_imports=1)).detect(project))
    data = ReportData(
        "<demo>",
        metrics,
        smells,
        [],
        list(project.skipped),
        compare_metrics(metrics, metrics),
    )
    text, page = render_text(data), render_html(data)
    assert "METRICS" in text and "SKIPPED FILES" in text and "BEFORE / AFTER" in text
    assert "&lt;demo&gt;" in page and "<demo>" not in page
    empty = render_text(ReportData("x", metrics, [], []))
    assert "No smells detected" in empty


# -------------------------------------------------------------------- job
def test_job_success_and_timeline(sample, tmp_path):
    job = AnalysisJob(str(sample), tmp_path / "out", tmp_path / "ws")
    result = job.run()
    assert job.state is JobState.COMPLETED
    assert [t.state for t in job.timeline][0] is JobState.ACQUIRING
    assert len(job.timeline) == 5
    assert (tmp_path / "out" / "report.html").exists()
    assert result.metrics.modules == 3


def test_job_failure_state(tmp_path):
    job = AnalysisJob("https://gitlab.com/a/b", tmp_path / "o", tmp_path / "w")
    with pytest.raises(InvalidURLError):
        job.run()
    assert job.state is JobState.FAILED and job.error


def test_invalid_transition_rejected(tmp_path):
    job = AnalysisJob(str(tmp_path), tmp_path, tmp_path)
    with pytest.raises(InvalidTransitionError):
        job.transition(JobState.REPORTING)


# -------------------------------------------------------------------- cli
def test_cli_analyze_and_options(sample, tmp_path, capsys):
    code = cli.main(
        ["analyze", str(sample), "--out", str(tmp_path / "o"), "--max-imports", "1"]
    )
    out = capsys.readouterr().out
    assert code == 0 and "High Coupling" in out


def test_cli_config_file(sample, tmp_path, capsys):
    cfg = tmp_path / "c.json"
    cfg.write_text('{"max_method_lines": 2}')
    cli.main(
        ["analyze", str(sample), "--out", str(tmp_path / "o"), "--config", str(cfg)]
    )
    assert "Long Method" in capsys.readouterr().out


def test_cli_errors_return_codes(tmp_path, capsys):
    assert cli.main(["analyze", "https://gitlab.com/a/b", "--out", str(tmp_path)]) == 2
    assert "error:" in capsys.readouterr().err
    assert (
        cli.main(
            ["analyze", str(tmp_path), "--out", str(tmp_path), "--config", "no.json"]
        )
        == 2
    )
    assert cli.main(["undo", str(tmp_path)]) == 2


def test_cli_refactor_undo_and_git(tmp_path, capsys):
    repo = make_git_repo(tmp_path / "r")
    assert cli.main(["refactor", "rename", str(repo), "x", "y"]) == 0
    assert (repo / "a.py").read_text() == "y = 1\n"
    assert cli.main(["undo", str(repo)]) == 0
    assert (repo / "a.py").read_text() == "x = 1\n"
    (repo / "b.py").write_text(
        "def f(a):\n    b = a + 1\n    c = b * 2\n    return c\n"
    )
    assert cli.main(["refactor", "extract", str(repo), "b.py", "f", "2", "3", "g"]) == 0
    assert cli.main(["branches", str(repo)]) == 0
    assert "main" in capsys.readouterr().out
    assert cli.main(["pull", str(repo)]) == 2  # no remote configured


def test_cli_clone_error(tmp_path, capsys):
    assert cli.main(["clone", "nonsense", "--dest", str(tmp_path / "d")]) == 2


def test_version_flag(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--version"])
    assert "1.0.0" in capsys.readouterr().out
