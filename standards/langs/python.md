# Coding standards: Python

## Checks and commands
- Static checks: ruff check . ; ruff format --check . (when the repo configures ruff).
- Types: mypy or pyright, whichever the repo configures.
- Boundaries and dead code: import-linter, vulture (when configured).
- Security: bandit (MEDIUM or HIGH severity with MEDIUM or HIGH confidence is a FAIL). Never add nosec or edit .bandit to hide a finding.
- Full tests: pytest -q. Coverage threshold: [tool.coverage.report] fail_under. Do not lower it.
- Targeted test example: uv run pytest tests/test_parser.py
- Property-based tests: Hypothesis.
- Optional, FACTORY_MUTATION=1: mutmut run (needs [tool.mutmut]).
- Commands run through uv run or poetry run when the repo has uv.lock or poetry.lock.

## Build, config and suppression rules
- Build and dependency files: pyproject.toml, setup.py, setup.cfg, requirements files, uv.lock, poetry.lock.
- Test config files (ask before edit): conftest.py, pytest.ini, tox.ini.
- Lint config files (Config: allowed <file> required): ruff.toml, .ruff.toml, pyproject.toml lint sections.
- Suppressions blocked without task approval: noqa, type: ignore, complexipy ignore, nosec.

## Acceptance test location (only the verifier writes these)
- tests/acceptance/

- Approved config task recommendation: enable Ruff reliability groups S, B, BLE, TRY, RET, and ASYNC (never enable ANN rules).
- Default type checker: pyright (when pyrightconfig.json or [tool.pyright] is configured, or when pyright is installed and the project configures no ty or mypy). Use ty check only when the project explicitly configures [tool.ty], ty.toml, or .ty.toml (never pass --error=all). Use mypy when the project explicitly configures mypy. Keep strict mypy as a second gate only on projects that configure ty and explicitly configure strict mypy.
- Error handling: no bare except clauses, no swallowed exceptions, and propagate or wrap errors with clear context.
