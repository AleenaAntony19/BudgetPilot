# Testing and the test record

BudgetPilot's tests run with `pytest` from a checkout with the project installed (`pip install -e ".[dev]"`).
The ablation study adds a recorder that saves every test run as a checkpoint and builds reports from them.

## Documenting a test

Every test written for the ablation study has a docstring: one line saying what it checks, a blank line, then
`Covers:` and the requirement ids it supports, taken from `tests/requirements.yaml`:

```python
def test_gate_off_logs_would_and_does_not_act():
    """With the gate off, a rewrite is logged as would_rewrite and nothing is changed.

    Covers: PDF-ARM-B, PDF-G-INTERCEPTED
    """
```

Older tests are recorded by name and outcome, and by their docstring where they have one. They are not rewritten.

## Commands

```bash
python -m budgetpilot.bench.testlog run --label task-1-switches [-- <extra pytest args>]
python -m budgetpilot.bench.testlog build
```

- `run` runs the whole suite and saves `docs/results/tests/<NNN>_<label>/` with `junit.xml` (raw record), `pytest.log`,
  `summary.json` and `report.html`. It exits with pytest's own exit code. Checkpoints are numbered in order; the first
  one (`001_baseline`) is the reference every later one is compared with.
- `build` rebuilds `docs/results/tests/index.html` and `docs/TEST_LOG.md` from every checkpoint folder and every
  `ablation_*.json` experiment result in `docs/results/`.

## What a checkpoint report shows

1. Header: label, time (UTC), commit (and whether there were uncommitted changes), Python, pytest and platform.
2. Totals: passed, failed, errors, skipped, duration, pytest exit code.
3. Changes since the previous checkpoint and since the baseline: tests added, removed, newly failing, newly passing.
4. Requirement coverage: each requirement, whether a passing test covers it, only failing tests, or none (highlighted).
5. Failing and erroring tests with their messages.
6. Every test, grouped by file: outcome (`P` passed, `F` failed, `E` error, `S` skipped), duration, purpose, requirements covered.

Reports are single HTML files with no external links or scripts, so they open anywhere and print cleanly.
