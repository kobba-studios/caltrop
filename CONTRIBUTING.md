# Contributing to `caltrop`

## Local Setup

Requires **Python 3.12+** and [`uv`](https://docs.astral.sh/uv/).

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
```

## Verification Checks

```bash
.venv/bin/ruff check src tests
.venv/bin/mypy --strict src tests/test_schemas_and_decimal.py tests/test_cli_and_grading.py tests/test_packaging_isolation.py
.venv/bin/pytest -v tests/test_schemas_and_decimal.py tests/test_cli_and_grading.py tests/test_packaging_isolation.py
uv build
```
