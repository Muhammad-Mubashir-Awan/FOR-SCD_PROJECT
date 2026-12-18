
# CodeLens Lite — Software Construction & Development Project

CodeLens Lite is a Python command-line tool for analyzing Python repositories. It generates UML diagrams, code metrics, code-smell reports, and refactoring suggestions. It also supports automated Rename and Extract Method refactorings with undo functionality.

## Features

- Clone and analyze GitHub repositories or local folders.
- Generate code metrics and ranked code-smell reports.
- Generate UML class and package diagrams using PlantUML.
- Suggest possible code refactorings.
- Rename identifiers across a project.
- Extract methods from existing code.
- Undo the most recent refactoring, including across separate runs.

## Installation

Requires Python 3.10 or later and Git.

```bash
pip install -e ".[dev]"
```

Optional: Set `PLANTUML_JAR` to the location of your PlantUML JAR file. Java and Graphviz are required for PNG rendering.

## Usage

Analyze a repository:

```bash
codelens analyze https://github.com/xxh/xxh --render
```

Output is generated in `codelens_out/`, including:

- `report.txt`
- `report.html`
- `metrics.json`
- `class_diagram.puml`
- `package_diagram.puml`
- PNG diagrams when rendering is enabled.

## Screenshots

Analysis output showing metrics, ranked code smells, and generated diagrams.

![Analysis](docs/screenshots/01_analyze.png)

Rename refactoring, before-and-after metrics, undo functionality, and invalid URL handling.

![Refactoring](docs/screenshots/02_refactor_undo.png)

Generated UML class diagram.

![Class Diagram](docs/screenshots/03_class_diagram.png)

Generated UML package diagram.

![Package Diagram](docs/screenshots/04_package_diagram.png)

## Available Commands

| Command | Purpose |
|---|---|
| `codelens analyze <url-or-folder> [--out DIR] [--config FILE] [--render]` | Analyze a repository |
| `codelens clone <url> [--dest DIR]` | Clone a repository |
| `codelens pull <path>` | Pull repository changes |
| `codelens branches <path>` | List repository branches |
| `codelens refactor rename <path> OLD NEW` | Rename an identifier |
| `codelens refactor extract <path> <file> <func-or-Class.method> START END NEWNAME` | Extract a method |
| `codelens undo <path>` | Undo the last refactoring |

Configuration thresholds can be defined in `codelens.example.json` or supplied through CLI options:

`--max-method-lines`, `--max-complexity`, `--max-class-methods`, `--max-class-loc`, `--max-imports`, and `--duplicate-lines`.

CLI options override configuration-file values.

## Architecture

```text
cli -> report, uml, refactor, analyzer, parser, git_ops

refactor -> analyzer -> parser
uml -> parser
```

The project uses these design patterns:

- **Factory:** `ParserFactory`
- **Strategy:** `SmellRule`
- **Visitor:** `ModelVisitor`
- **Command:** `RefactoringCommand`

## Quality Assurance

Run the following commands to check the project:

```bash
black --check .
pylint codelens
pytest --cov=codelens
```

Test and quality reports are available in:

- `docs/coverage_output.txt`
- `docs/pylint_output.txt`

The case-study reports are stored in `docs/case_study/`.

Run these checks in your own environment before claiming that the corresponding tools pass.

## Known Limitations

- Python projects only.
- Rename is name-based and is not type-aware.
- Extract Method rejects blocks containing `return`, `yield`, or multiline strings.
- Private repositories are reported as errors rather than cloned.

## Case Study

The prepared case study uses `xxh/xxh` as the target repository for analysis and refactoring.

Instructor approval for using this repository must be obtained and recorded before submission.

## Team Workflow and Verification

1. Import and verify the complete source tree.
2. Run tests and the CI workflow.
3. Resolve failures before merging changes.
4. Configure appropriate branch protection and review rules.
5. Use genuine issues and pull requests for substantive changes.
6. Obtain actual team-member reviews through their own GitHub accounts.
7. Create a release only after the project has been verified.
8. Record instructor approval for the selected case study.

## Project Integrity

CI success, branch protection, pull-request reviews, teammate contributions, release publication, and instructor approval should only be claimed when they are actually completed and verifiable in this repository.
