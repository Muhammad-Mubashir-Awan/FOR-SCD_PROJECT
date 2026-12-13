"""Creates diagram files and optionally renders them to PNG."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import List, Optional

from codelens.parser.models import ProjectModel
from codelens.uml.plantuml_writer import ClassDiagramWriter, PackageDiagramWriter


def plantuml_command() -> Optional[List[str]]:
    """Command line to run PlantUML, or None if it is not installed."""
    exe = shutil.which("plantuml")
    if exe:
        return [exe]
    jar = os.environ.get("PLANTUML_JAR")
    if jar and Path(jar).is_file() and shutil.which("java"):
        return ["java", "-jar", jar]
    return None


class DiagramGenerator:
    """Writes .puml files (always) and .png files (when PlantUML is available)."""

    def __init__(self, project: ProjectModel) -> None:
        self.project = project

    def class_diagram(self) -> str:
        """PlantUML source of the class diagram."""
        return ClassDiagramWriter(self.project).render()

    def package_diagram(self) -> str:
        """PlantUML source of the package diagram."""
        return PackageDiagramWriter(self.project).render()

    def write_all(self, out_dir: Path, render: bool = False) -> List[Path]:
        """Write both diagrams into ``out_dir`` and return the created files."""
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        files = []
        for name, text in (
            ("class_diagram", self.class_diagram()),
            ("package_diagram", self.package_diagram()),
        ):
            path = out_dir / f"{name}.puml"
            path.write_text(text, encoding="utf-8")
            files.append(path)
        if render:
            files.extend(self._render(files))
        return files

    @staticmethod
    def _render(sources: List[Path]) -> List[Path]:
        command = plantuml_command()
        if command is None:
            return []
        images = []
        for src in sources:
            result = subprocess.run(
                command + ["-tpng", str(src)],
                capture_output=True,
                check=False,
                timeout=120,
            )
            png = src.with_suffix(".png")
            if result.returncode == 0 and png.exists():
                images.append(png)
        return images
