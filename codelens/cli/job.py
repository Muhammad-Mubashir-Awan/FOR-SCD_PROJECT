"""Analysis job: a table-driven state machine that runs the whole pipeline."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Set

from codelens.analyzer.config import Thresholds
from codelens.analyzer.metrics import ProjectMetrics, compute_metrics
from codelens.analyzer.smell_detector import SmellDetector
from codelens.analyzer.suggestions import Suggestion, suggest
from codelens.git_ops.repo_manager import RepoManager
from codelens.parser.models import ProjectModel
from codelens.parser.parser_factory import ParserFactory
from codelens.report.summary import ReportData, render_html, render_text
from codelens.uml.diagram_generator import DiagramGenerator


class JobState(Enum):
    """Lifecycle states of one analysis job."""

    CREATED = "created"
    ACQUIRING = "acquiring"
    PARSING = "parsing"
    ANALYZING = "analyzing"
    GENERATING = "generating"
    REPORTING = "reporting"
    COMPLETED = "completed"
    FAILED = "failed"


# Table-driven transitions: state -> states it may move to.
TRANSITIONS: Dict[JobState, Set[JobState]] = {
    JobState.CREATED: {JobState.ACQUIRING, JobState.FAILED},
    JobState.ACQUIRING: {JobState.PARSING, JobState.FAILED},
    JobState.PARSING: {JobState.ANALYZING, JobState.FAILED},
    JobState.ANALYZING: {JobState.GENERATING, JobState.FAILED},
    JobState.GENERATING: {JobState.REPORTING, JobState.FAILED},
    JobState.REPORTING: {JobState.COMPLETED, JobState.FAILED},
    JobState.COMPLETED: set(),
    JobState.FAILED: set(),
}


class InvalidTransitionError(RuntimeError):
    """Raised when the job tries a transition that is not in the table."""


@dataclass
class StageTiming:
    """How long a stage took (used for the timing diagram)."""

    state: JobState
    seconds: float


@dataclass
class AnalysisResult:
    """Everything produced by a successful job."""

    project: ProjectModel
    metrics: ProjectMetrics
    suggestions: List[Suggestion]
    diagram_files: List[Path]
    report_files: List[Path]


@dataclass
class AnalysisJob:
    """Runs: acquire -> parse -> analyze -> generate diagrams -> report."""

    source: str
    out_dir: Path
    workspace: Path
    thresholds: Thresholds = field(default_factory=Thresholds)
    language: str = "python"
    render: bool = False
    state: JobState = JobState.CREATED
    timeline: List[StageTiming] = field(default_factory=list)
    error: Optional[str] = None
    root: Optional[Path] = None

    def transition(self, new_state: JobState) -> None:
        """Move to ``new_state`` if the transition table allows it."""
        if new_state not in TRANSITIONS[self.state]:
            raise InvalidTransitionError(
                f"Cannot go from {self.state.value} to {new_state.value}"
            )
        self.state = new_state

    def _stage(self, state: JobState, action):
        self.transition(state)
        started = time.perf_counter()
        value = action()
        self.timeline.append(StageTiming(state, time.perf_counter() - started))
        return value

    def _acquire(self) -> Path:
        local = Path(self.source)
        if local.is_dir():
            return local.resolve()
        manager = RepoManager()
        dest = self.workspace / manager.repo_name(self.source)
        return manager.clone_or_pull(self.source, dest)

    def run(self) -> AnalysisResult:
        """Execute the pipeline. On any error the job ends in FAILED."""
        try:
            root = self._stage(JobState.ACQUIRING, self._acquire)
            self.root = root
            parser = ParserFactory.create(self.language)
            project = self._stage(JobState.PARSING, lambda: parser.parse_project(root))
            metrics, suggestions = self._stage(
                JobState.ANALYZING, lambda: self._analyze(project)
            )
            diagrams = self._stage(
                JobState.GENERATING,
                lambda: DiagramGenerator(project).write_all(self.out_dir, self.render),
            )
            reports = self._stage(
                JobState.REPORTING,
                lambda: self._report(root, project, metrics, suggestions, diagrams),
            )
            self.transition(JobState.COMPLETED)
            return AnalysisResult(project, metrics, suggestions, diagrams, reports)
        except Exception as exc:
            self.error = str(exc)
            if self.state not in (JobState.COMPLETED, JobState.FAILED):
                self.transition(JobState.FAILED)
            raise

    def _analyze(self, project: ProjectModel):
        metrics = compute_metrics(project)
        smells = SmellDetector.default(self.thresholds).detect(project)
        return metrics, suggest(smells)

    def _report(self, root, project, metrics, suggestions, diagrams) -> List[Path]:
        data = ReportData(
            root.name, metrics, suggestions, diagrams, list(project.skipped)
        )
        self.out_dir.mkdir(parents=True, exist_ok=True)
        files = {
            "report.txt": render_text(data),
            "report.html": render_html(data),
            "metrics.json": json.dumps(metrics.to_dict(), indent=2),
        }
        paths = []
        for name, text in files.items():
            path = self.out_dir / name
            path.write_text(text, encoding="utf-8")
            paths.append(path)
        return paths
