"""Text and HTML summary report (requirement M8)."""

from __future__ import annotations

import html
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from codelens.analyzer.metrics import ComparisonRow, ProjectMetrics
from codelens.analyzer.suggestions import Suggestion


@dataclass
class ReportData:
    """Everything a report needs."""

    project_name: str
    metrics: ProjectMetrics
    suggestions: List[Suggestion]
    diagram_files: List[Path] = field(default_factory=list)
    skipped: List[tuple] = field(default_factory=list)
    comparison: Optional[List[ComparisonRow]] = None


def render_text(data: ReportData, top: int = 15) -> str:
    """Plain-text report."""
    out = [f"CodeLens Lite report: {data.project_name}", "=" * 50, "", "METRICS"]
    for key, value in data.metrics.summary().items():
        out.append(f"  {key:<20} {value}")
    out += ["", f"SMELLS ({len(data.suggestions)} found, top {top} by impact)"]
    for item in data.suggestions[:top]:
        smell = item.smell
        out.append(
            f"  [{smell.kind}] {smell.location} ({smell.path}:{smell.line}) "
            f"- {smell.message}"
        )
        out.append(f"      -> {item.technique} (impact {item.impact})")
    if not data.suggestions:
        out.append("  No smells detected.")
    if data.comparison:
        out += ["", "BEFORE / AFTER"]
        for row in data.comparison:
            out.append(f"  {row.metric:<20} {row.before} -> {row.after}")
    out += ["", "DIAGRAM FILES"]
    out += [f"  {p}" for p in data.diagram_files] or ["  (none)"]
    if data.skipped:
        out += ["", "SKIPPED FILES"]
        out += [f"  {name}: {reason}" for name, reason in data.skipped]
    return "\n".join(out) + "\n"


def render_html(data: ReportData) -> str:
    """Self-contained HTML report (all values are escaped)."""
    esc = html.escape
    rows = "".join(
        f"<tr><td>{esc(k)}</td><td>{esc(str(v))}</td></tr>"
        for k, v in data.metrics.summary().items()
    )
    smell_rows = "".join(
        "<tr>"
        f"<td>{esc(s.smell.kind)}</td><td>{esc(s.smell.location)}</td>"
        f"<td>{esc(s.smell.path)}:{s.smell.line}</td>"
        f"<td>{esc(s.smell.message)}</td><td>{esc(s.technique)}</td>"
        f"<td>{s.impact}</td></tr>"
        for s in data.suggestions
    )
    files = "".join(f"<li>{esc(str(p))}</li>" for p in data.diagram_files)
    compare = ""
    if data.comparison:
        body = "".join(
            f"<tr><td>{esc(r.metric)}</td><td>{r.before}</td>"
            f"<td>{r.after}</td><td>{r.change:+}</td></tr>"
            for r in data.comparison
        )
        compare = (
            "<h2>Before / after</h2><table><tr><th>Metric</th><th>Before</th>"
            f"<th>After</th><th>Change</th></tr>{body}</table>"
        )
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>CodeLens Lite - {esc(data.project_name)}</title>"
        "<style>body{font-family:sans-serif;max-width:960px;margin:2em auto}"
        "table{border-collapse:collapse;width:100%}"
        "td,th{border:1px solid #ccc;padding:4px 8px;text-align:left}"
        "th{background:#eee}</style></head><body>"
        f"<h1>CodeLens Lite report: {esc(data.project_name)}</h1>"
        f"<h2>Metrics</h2><table>{rows}</table>"
        f"<h2>Smells ({len(data.suggestions)})</h2><table><tr><th>Kind</th>"
        "<th>Location</th><th>File</th><th>Detail</th><th>Suggestion</th>"
        f"<th>Impact</th></tr>{smell_rows}</table>{compare}"
        f"<h2>Diagram files</h2><ul>{files}</ul></body></html>"
    )
