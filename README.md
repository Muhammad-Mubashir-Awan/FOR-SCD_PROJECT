# CodeLens Lite — Software Construction & Development Project

CodeLens Lite is a Python command-line tool for analyzing Python repositories. The prepared project includes repository metrics, code-smell detection, refactoring suggestions, UML/PlantUML diagram generation, and Rename / Extract Method refactorings with undo support.

## Repository status

The repository has been initialized, but the complete application source archive has **not yet been imported**. The project source, tests, CI workflow, diagrams, and case-study artifacts are prepared in the separate submission archive named `CodeLens_Lite_Source_Ready_To_Push.zip`. This README does not claim that those files are already present or that CI has passed.

## Planned local verification

After the source tree is imported:

```bash
python -m pip install -e ".[dev]"
pytest --cov=codelens
black --check .
pylint codelens --fail-under=8.0
```

## Example case study

The prepared report uses `xxh/xxh` as the target repository for analysis and refactoring. Instructor approval for using this repository must be obtained and recorded before submission.

## Team workflow required

1. Import the complete source archive and verify the file tree.
2. Run tests and the CI workflow; fix failures before merging.
3. Protect `main` with required checks and review rules.
4. Use genuine issues and pull requests for substantive changes.
5. Have team members review each other's work from their own GitHub accounts.
6. Create the `v1.0` tag/release only after the imported code is verified.
7. Record instructor approval for the case study.

## Integrity

No CI pass, branch protection, pull-request review, teammate contribution, release, or instructor approval is claimed until it is visible and verifiable in this repository.
