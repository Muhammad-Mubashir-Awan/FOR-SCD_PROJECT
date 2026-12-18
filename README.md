# CodeLens Lite

Command-line tool that clones a GitHub repository, analyzes its Python code and produces
**UML diagrams** (PlantUML), a **smell and metrics report**, and **refactoring suggestions**,
with two automated refactorings (Rename, Extract Method) that support undo.

## Install (one command)

```bash
pip install -e ".[dev]"      # Python 3.10+; no runtime dependencies, only git
```

Optional: set `PLANTUML_JAR=/path/to/plantuml.jar` (needs Java + Graphviz) to also render PNGs.

## Run (one command)

```bash
codelens analyze https://github.com/xxh/xxh --render
```

Output goes to `codelens_out/`: `report.txt`, `report.html`, `metrics.json`,
`class_diagram.puml`, `package_diagram.puml` (+ `.png` with `--render`).

## Screenshots

Analysis of `github.com/xxh/xxh` (1,075 lines): metrics, ranked smells, diagram files.

![analyze](docs/screenshots/01_analyze.png)

Automated Rename with before/after metrics, undo, and a clean error for an invalid URL.

![refactor](docs/screenshots/02_refactor_undo.png)

Generated class diagram and package diagram (PlantUML):

![class diagram](docs/screenshots/03_class_diagram.png)
![package diagram](docs/screenshots/04_package_diagram.png)

## Commands

| Command | Purpose |
|---|---|
| `codelens analyze <url-or-folder> [--out DIR] [--config FILE] [--render]` | full analysis |
| `codelens clone <url> [--dest DIR]` / `pull <path>` / `branches <path>` | git helpers |
| `codelens refactor rename <path> OLD NEW` | rename an identifier project-wide |
| `codelens refactor extract <path> <file> <func or Class.method> START END NEWNAME` | Extract Method |
| `codelens undo <path>` | revert the last refactoring (works across runs) |

Thresholds can be set in a JSON file (`codelens.example.json`) or with
`--max-method-lines --max-complexity --max-class-methods --max-class-loc --max-imports --duplicate-lines`.
CLI options override the file.

## Architecture

```
cli  ->  report, uml, refactor, analyzer, parser, git_ops
refactor -> analyzer -> parser          uml -> parser          (no cycles)
```
Patterns: **Factory** (`ParserFactory`), **Strategy** (`SmellRule`), **Visitor** (`ModelVisitor`),
**Command** (`RefactoringCommand`).

## Quality

```bash
black --check . && pylint codelens && pytest --cov=codelens
```
Test, coverage and Pylint output: `docs/coverage_output.txt`, `docs/pylint_output.txt`.
Case study (xxh/xxh) before/after reports: `docs/case_study/`.

Known limits: Python only; rename is name-based (not type-aware); Extract Method rejects blocks with
`return`/`yield`/multi-line strings; private repositories are reported as an error, not cloned.
