# Ablation Study Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run a 2x2 ablation (scope note x governance gate) of BudgetPilot on real Claude Code sessions, with measured, validated, reproducible results, record and document every test run from start to finish, and deliver one PDF containing every recorded test.

**Architecture:** Two environment switches (`BP_NOTE`, `BP_GATE`) split what `enforce` mode does, so four arms can run. A new module `budgetpilot/bench/ablation.py` reuses `ab.run_one` and adds block-wise ordering, incremental saving, a four-arm analysis with an interaction estimate, manipulation checks and a report. New harder tasks are added to the task file before any ablation run. A test recorder (`budgetpilot/bench/testlog.py`) saves a checkpoint of the full test suite before the first change and after every task, and builds HTML and Markdown reports.

**Tech Stack:** Python 3.12 (project requires >=3.11), pytest, PyYAML, sqlite3, Claude Code headless (`claude -p`).

**Spec:** `docs/superpowers/specs/2026-11-27-ablation-study-design.md` (arms and metrics come from `ABLATION STUDY.pdf`). Read both before starting.

## Global Constraints

- Arms exactly: A `baseline` = `BP_MODE=observe`; B `note` = `BP_MODE=enforce` + `BP_GATE=0`; C `gate` = `BP_MODE=enforce` + `BP_NOTE=0`; D `both` = `BP_MODE=enforce`.
- Default behaviour unchanged: with neither variable set, every hook behaves as today. All existing tests keep passing.
- `budgetpilot/adapters/hook_engine.py` stays standard-library only and fails open.
- Every run: `BP_HITL=0`, fresh fixture copy, fresh session, plan login (no `ANTHROPIC_API_KEY`), default model `haiku`.
- Intervals: paired bootstrap, 5000 resamples, seed 0 (as `ab.analyse`), blocks = (task, repeat).
- A saving counts only if the arm's pass rate did not drop below baseline.
- The PDF's example numbers (10,000 / 7,500 / 9,000 / 6,800, 25% / 10% / 32%) never appear in a generated report.
- Held-out tasks are reported separately and never used to adjust limits, rules, tasks or the note.
- An experiment whose manipulation checks fail is marked INVALID in its report.
- The task file is committed before any ablation run, and its SHA-256 is recorded in each result.
- Every new test has a docstring: first line states what it checks, then a blank line, then `Covers: ID, ID` using ids from `tests/requirements.yaml`. Existing tests are not rewritten.
- A checkpoint is recorded before the first code change (`baseline`) and at the end of every task (`task-N-<name>`); a task is not done while its checkpoint shows a regression against the baseline.
- After every task, and during the pilot and full run, give the user a short test-status update: tests added and suite total, passed/failed/skipped, regressions against the baseline, requirement coverage, link to the checkpoint report, what is next. During real runs: runs done out of total, passes by arm, any manipulation-check failure. The PDF comes only at the end (Task 9).
- Checkpoint folders and reports are committed. Raw per-run transcripts and hook databases stay under `bench_results/` (git-ignored).

## Review Focus

Input classes the spec implies but does not spell out, most likely first. Each has a test in the task that owns the code.

1. `BP_NOTE` / `BP_GATE` set to odd values (`""`, `"False"`, `" 0 "`, `"no"`): only `0`, `false`, `off`, `no` (case-insensitive, trimmed) disable; anything else, including empty, leaves it on. (Task 1)
2. A run that errors, times out or has no transcript inside a block: the block is dropped from every contrast and counted, never averaged in with a missing arm; errors per arm are shown. (Task 3)
3. Stopping or crashing mid-experiment (Ctrl-C, timeout, power loss): finished runs are already on disk, and a resume with a different seed, model, task file or arm list is refused. (Task 4)
4. The user's shell already has `BP_GATE=0` or `BP_NOTE=0` exported: it must not leak into any arm; each arm sets its flags explicitly. (Task 2)
5. Held-out tasks silently pooled into the headline number: they are reported in their own row, and the headline excludes them. (Task 3)

---

### Task 0: Test recorder and requirements list

**Files:**
- Create: `budgetpilot/bench/testlog.py`, `tests/requirements.yaml`, `docs/TESTING.md`
- Create (generated): `docs/results/tests/<NNN>_<label>/{junit.xml,pytest.log,summary.json,report.html}`, `docs/results/tests/index.html`, `docs/TEST_LOG.md`
- Test: `tests/test_testlog.py` (new)

**Interfaces:**
- Produces (standard library plus PyYAML only; run as `python -m budgetpilot.bench.testlog <command>`):
  - `run --label LABEL [--out docs/results/tests] [--requirements tests/requirements.yaml] [-- <extra pytest args>]`: runs `pytest` with `--junitxml`, writes a numbered checkpoint folder (`001_baseline`, `002_...`), builds its report, and exits with pytest's exit code.
  - `build [--out docs/results/tests] [--results docs/results] [--log docs/TEST_LOG.md]`: rebuilds `index.html` and `TEST_LOG.md` from every checkpoint folder and every `ablation_*.json` / `ablation_pilot_*.json` in the results folder.
  - `parse_junit(path: Path) -> List[Dict[str, Any]]`: one dict per test with `id` (`tests/test_x.py::test_name`), `file`, `name`, `outcome` (`passed|failed|error|skipped`), `duration_s`, `message`.
  - `test_purposes(tests_dir: Path) -> Dict[str, Dict[str, Any]]`: key `file::name` -> `{"purpose": str, "covers": List[str]}` read with `ast` (no imports of test modules).
  - `compare(previous: Dict[str, Any], current: Dict[str, Any]) -> Dict[str, List[str]]` with keys `added`, `removed`, `regressed` (was passed, now failed or error), `fixed`.
  - `coverage_matrix(requirements: List[Dict[str, str]], tests: List[Dict[str, Any]]) -> List[Dict[str, Any]]`: per requirement `id`, `text`, `source`, `tests` (ids), `status` (`covered_passing|covered_failing|uncovered`), plus a top-level list of unknown ids found in `Covers:` lines via a second return value `unknown_ids: List[str]` (return `Tuple[List[Dict], List[str]]`).
  - `render_html(summary: Dict, diff: Dict, matrix: List[Dict]) -> str` (self-contained: inline CSS, no external links or scripts) and `render_log(entries: List[Dict]) -> str`.
  - `summary.json` keys: `label`, `seq`, `timestamp_utc`, `git_commit`, `git_dirty`, `python`, `platform`, `pytest_version`, `exit_code`, `counts` (`passed`, `failed`, `error`, `skipped`, `total`), `duration_s`, `tests` (the `parse_junit` dicts plus `purpose` and `covers`).
- `tests/requirements.yaml`: list of `{id, text, source}`. Initial ids (text is one plain sentence each):
  `PDF-ARM-A` baseline arm; `PDF-ARM-B` note-only arm; `PDF-ARM-C` gate-only arm; `PDF-ARM-D` combined arm; `PDF-M-TOKENS` total tokens; `PDF-M-COST` total cost; `PDF-M-SUCCESS` task success rate; `PDF-M-TOOLS` tool calls; `PDF-G-INTERCEPTED` calls intercepted; `PDF-G-MODIFIED` calls blocked or modified; `PDF-G-BUDGET` budget violations prevented; `PDF-G-OVERHEAD` governance overhead; `PDF-NONADD` combined effect not assumed additive; `SPEC-DEFAULTS` default behaviour unchanged; `SPEC-PASSGUARD` saving counts only if pass rate holds; `SPEC-HELDOUT` held-out tasks reported separately; `SPEC-VALID` manipulation checks invalidate a bad experiment; `SPEC-REPRO` seed, commit and task-file hash recorded; `SPEC-RESUME` interrupted runs resume safely; `SPEC-NOLEAK` shell flags do not leak into arms; `SPEC-NOPDFNUMBERS` report contains measured numbers only; `SPEC-TASKS` new tasks solvable and not trivially passing; `SPEC-RECORD` every test run is recorded and documented; `SPEC-EVERYRUN` every real-model run is listed in the report; `SPEC-PDF` the final PDF lists every recorded test.

- [ ] **Step 1: Branch and environment.** On `main`: `git switch -c ablation-study`; `python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"`. Every `pytest` in this plan means `.venv/bin/python -m pytest`. Note CI also installs ripgrep; tests needing `rg` may skip.
- [ ] **Step 2: Write failing tests** in `tests/test_testlog.py` (each with the docstring convention, `Covers: SPEC-RECORD`):
  - `test_parse_junit`: a hand-written JUnit file with one passed, one failed (with a message), one skipped and one error case gives outcomes `passed, failed, skipped, error`, the failure message, and the given durations.
  - `test_test_purposes_reads_docstrings_without_importing`: a temp test file whose docstring is `"Checks X.\n\nCovers: R1, R2"` gives purpose `"Checks X."` and covers `["R1", "R2"]`; a test without a docstring gives `""` and `[]`; a module that would raise on import is still read.
  - `test_compare_checkpoints`: made-up summaries give exact `added`, `removed`, `regressed`, `fixed` lists.
  - `test_coverage_matrix_statuses_and_unknown_ids`: one requirement covered by a passing test, one only by a failing test, one by none, plus a `Covers:` id not in the list -> statuses `covered_passing`, `covered_failing`, `uncovered` and that id in `unknown_ids`.
  - `test_render_html_is_self_contained_and_escapes`: output contains every test id and the totals; contains no `http://` or `https://` and no `<script`; a failure message containing `<script>alert(1)</script>` appears escaped.
  - `test_run_creates_numbered_checkpoints`: against a temp tests folder with one passing and one failing test, two calls to `run` create `001_a` and `002_b`, each with the four files; `exit_code` is non-zero and preserved; `counts == {"passed": 1, "failed": 1, ...}`; the failure message is in `summary.json`.
  - `test_build_indexes_checkpoints_and_experiments`: with two checkpoint folders and one `ablation_x.json` (made-up, with `valid`, `analysis.blocks`) in a temp results folder, `TEST_LOG.md` lists both checkpoints in order and the experiment with its validity and block count, and `index.html` shows a pass-count trend row per checkpoint.
  - `test_requirements_file_is_valid`: `tests/requirements.yaml` loads, ids are unique, each entry has non-empty `text` and `source`.
- [ ] **Step 3: Run** `pytest tests/test_testlog.py -v`. Expected: FAIL (module missing).
- [ ] **Step 4: Implement** `testlog.py`, `tests/requirements.yaml` (ids above) and `docs/TESTING.md` (docstring convention, the two commands, what each report section shows). The HTML report sections, in order: header (label, time, commit, dirty, python, platform), totals and duration, changes since the previous checkpoint and since the baseline, coverage matrix (uncovered rows highlighted), failing and erroring tests with messages, every test (id, outcome, duration, purpose, covers) grouped by file in `<details>` blocks.
- [ ] **Step 5: Run** `pytest tests/test_testlog.py -v`. Expected: PASS.
- [ ] **Step 6: Baseline checkpoint of the existing suite.** `python -m budgetpilot.bench.testlog run --label baseline -- --ignore=tests/test_testlog.py`. Expected: a folder `001_baseline` and a report. Any pre-existing failure is recorded here and is not blamed on later work. Then `python -m budgetpilot.bench.testlog build` and open `docs/results/tests/001_baseline/report.html` to check it reads well.
- [ ] **Step 7: Commit:** `git add budgetpilot/bench/testlog.py tests/test_testlog.py tests/requirements.yaml docs/TESTING.md docs/results/tests docs/TEST_LOG.md && git commit -m "test: recorder for checkpoints, requirement coverage and reports"`.

---

### Task 1: Switches in the hook engine

**Files:**
- Modify: `budgetpilot/core/state.py` (next to `get_mode`, line ~69)
- Modify: `budgetpilot/adapters/hook_engine.py` (note sites at lines ~251 and ~294; gate sites at ~358, ~397, ~535; task creation at ~257)
- Test: `tests/test_ablation_flags.py` (new; uses `tests/hookutil.py` helpers `run_hook`, `start_task`, `task_row`, `db`, `tool_payload`, `make_repo`, and the `repo` / `home` fixture pattern from `tests/test_hooks.py`)

**Interfaces:**
- Produces: `state.note_enabled(mode: str) -> bool` (true when `mode == "enforce"` and `BP_NOTE` is not an off value); `state.gate_acting(mode: str) -> bool` (same rule with `BP_GATE`); `state.flag_on(name: str) -> bool` (env parsing rule from Review Focus 1). Task state JSON gains key `note_tokens_est: int` (estimated tokens of the note sent for that task; 0 when none).
- Consumes: nothing from earlier tasks.

- [ ] **Step 1: Confirm the starting point.** On branch `ablation-study`, clean tree, and `pytest -q` shows the same result as the `001_baseline` checkpoint (Task 0).
- [ ] **Step 2: Write failing tests** in `tests/test_ablation_flags.py`, each running the real hook process and each documented per the docstring convention (`Covers:` ids as noted in brackets):
  - `test_flag_parsing` [SPEC-NOLEAK, SPEC-DEFAULTS]: `state.flag_on` with env values unset, `""`, `"1"`, `"yes"`, `"False"`, `" 0 "`, `"OFF"`, `"no"` returns `True, True, True, True, False, False, False, False` (parametrized, using `monkeypatch.setenv`).
  - `test_default_flags_inject_note_and_act` [SPEC-DEFAULTS, PDF-ARM-D]: no flags; prompt output contains `"BudgetPilot scope="`; a Read of the 900-function file (`read_big` from `test_hooks.py`: copy its two-line definition) returns `permissionDecision == "allow"` with `updatedInput`.
  - `test_note_off_adds_no_context` [PDF-ARM-A, PDF-ARM-C]: `env_extra={"BP_NOTE": "0"}`; `start_task` output is `None`; `task_row(home)["overhead_tokens_est"] == 0` and `["state"]["note_tokens_est"] == 0`; the `SessionStart` fixture payload output is `""` (no contract).
  - `test_note_on_records_note_tokens` [PDF-G-OVERHEAD]: `task_row(home)["state"]["note_tokens_est"] > 0` and equals `task_row(home)["overhead_tokens_est"]` right after the prompt.
  - `test_gate_off_logs_would_and_does_not_act` [PDF-ARM-A, PDF-ARM-B, PDF-G-INTERCEPTED]: `env_extra={"BP_MODE": "enforce", "BP_GATE": "0"}` (pass `mode="enforce"`); the same big Read returns no output; `gate_events` has one row with `verdict == "would_rewrite"`; the note is still injected.
  - `test_gate_off_does_not_trim_bash_output` [PDF-ARM-B, PDF-G-MODIFIED]: reuse the payload from `test_noisy_bash_output_is_trimmed_in_the_same_shape`; with `BP_GATE=0` the PostToolUse output has no `updatedToolOutput`, and `tool_obs.truncated == 0`.
  - `test_note_off_keeps_gate_on` [PDF-ARM-C]: `BP_NOTE=0`; big Read is rewritten as in the default test.
- [ ] **Step 3: Run** `pytest tests/test_ablation_flags.py -v`. Expected: FAIL (`flag_on` missing).
- [ ] **Step 4: Implement** the three helpers in `state.py`, then replace the `mode == "enforce"` checks as follows: the note sites (`on_user_prompt_submit` context block and the contract block in `on_session_start`) use `bp_state.note_enabled(mode)`; the billing `warning` in `on_session_start` stays on `mode == "enforce"` (it is neither note nor gate); `acting` in `on_pre_tool_use`, `enforce` in `on_post_tool_use`, and `enforce=` in both `recovery_flow.on_test_failure` calls use `bp_state.gate_acting(mode)`. In `on_user_prompt_submit`, set `state["note_tokens_est"] = ccgate.est_tokens(context, cpt)` on the dict passed to `create_task` (the `state` value, from `ccgate.init_state(prompt)`).
- [ ] **Step 5: Run** `pytest tests/test_ablation_flags.py tests/test_hooks.py -v`. Expected: all PASS, including every existing hook test.
- [ ] **Step 6: Record checkpoint.** `python -m budgetpilot.bench.testlog run --label task-1-switches` then `python -m budgetpilot.bench.testlog build`. Expected: exit code 0; the report's "since baseline" section shows no regressed tests and lists this task's new tests as added; the coverage matrix shows this task's requirement ids as covered and passing.
- [ ] **Step 7: Commit** (with the user's OK to commit; include `docs/results/tests` and `docs/TEST_LOG.md`): `git add budgetpilot/core/state.py budgetpilot/adapters/hook_engine.py tests/test_ablation_flags.py && git commit -m "feat: BP_NOTE and BP_GATE switches for the ablation study"`.

### Task 2: Arm environments and per-run measures

**Files:**
- Modify: `budgetpilot/bench/ab.py` (`child_env` line ~94, `run_one` line ~175, `hook_stats` line ~140)
- Test: `tests/test_ablation_runner.py` (new)

**Interfaces:**
- Produces: `ab.ARM_ENV: Dict[str, Dict[str, str]]` mapping arm name to the BP_* variables it sets: `baseline` and `observe` -> `{"BP_MODE": "observe"}`; `enforce` and `both` -> `{"BP_MODE": "enforce"}`; `note` -> `{"BP_MODE": "enforce", "BP_GATE": "0"}`; `gate` -> `{"BP_MODE": "enforce", "BP_NOTE": "0"}`. `ab.child_env(arm: str, bp_home: Path) -> Dict[str, str]` (an arm not in the map falls back to `{"BP_MODE": arm}`, as today). `hook_stats` result gains: `tool_calls: int` (rows in `tool_obs`), `tool_calls_denied: int` (`gate_events` with verdict `deny` or `ask`), `hook_latency_ms: float` (sum of `gate_events.latency_ms`; PreToolUse only), `note_tokens_est: int` (sum of `state.note_tokens_est` over `tasks_bp`), `acting_events: int` (`gate_events` with verdict not `allow` and not starting with `would_`), `ctx_over_budget: bool`, `out_over_budget: bool` (any task with `ctx_used_est > ctx_budget` / `out_used > out_budget`). `run_one` stores `arm` flags unchanged and calls `child_env(arm, bp_home)`; when `keep_dir` is given it also copies the session transcript to `<keep_dir>/<task>_<arm>_<repeat>/transcript.jsonl` next to the hook database.
- Consumes: `note_tokens_est` in task state (Task 1).

- [ ] **Step 1: Write failing tests** in `tests/test_ablation_runner.py`:
  - `test_arm_env_for_each_arm` [PDF-ARM-A, PDF-ARM-B, PDF-ARM-C, PDF-ARM-D]: `child_env(arm, tmp)` contains exactly the `ARM_ENV[arm]` BP_* keys plus `BP_HITL=0` and `BP_HOME`, for all six arm names; `child_env("observe")["BP_MODE"] == "observe"` and an unknown name `"x"` gives `BP_MODE=x`.
  - `test_parent_flags_do_not_leak` [SPEC-NOLEAK]: with `monkeypatch.setenv("BP_GATE", "0")` and `("BP_NOTE", "0")`, `child_env("both", tmp)` has neither key.
  - `test_hook_stats_new_fields` [PDF-M-TOOLS, PDF-G-INTERCEPTED, PDF-G-OVERHEAD]: drive real hooks into a temp `BP_HOME` (start a task, one big Read in enforce mode, one `PostToolUse`), then `ab.hook_stats(home)` returns `tool_calls == 1`, `note_tokens_est > 0`, `acting_events == 1`, `hook_latency_ms > 0`, `ctx_over_budget is False`; and with the same calls under `BP_MODE=observe`: `acting_events == 0`, `note_tokens_est == 0`, and the `gate` dict contains a `would_rewrite:*` key.
  - `test_hook_stats_budget_flags` [PDF-G-BUDGET]:
  - `test_run_one_keeps_transcript_and_hook_db` [SPEC-EVERYRUN]: with the fake `claude` and a `keep_dir`, both files exist for the run. Written as part of this task's failing tests.
  - (continued) `test_hook_stats_budget_flags`: after `set_task(home, ctx_used_est=10**6)`, `ctx_over_budget is True`.
- [ ] **Step 2: Run** `pytest tests/test_ablation_runner.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `ARM_ENV`, `child_env(arm, bp_home)` (strip all inherited `BP_*` as now, then apply `ARM_ENV`), and the new `hook_stats` fields (read-only queries on the existing tables; no schema change). `run_one` passes `arm` to `child_env` instead of a mode.
- [ ] **Step 4: Run** `pytest tests/test_ablation_runner.py tests/test_ab.py -v`. Expected: PASS (existing `test_run_one_with_a_fake_claude` still sees `BP_MODE=enforce` for arm `enforce`).
- [ ] **Step 5: Record checkpoint.** `python -m budgetpilot.bench.testlog run --label task-2-arm-environments` then `python -m budgetpilot.bench.testlog build`. Expected: exit code 0; the report's "since baseline" section shows no regressed tests and lists this task's new tests as added; the coverage matrix shows this task's requirement ids as covered and passing.
- [ ] **Step 6: Commit** (include `docs/results/tests` and `docs/TEST_LOG.md`): `git commit -m "feat: arm environments and per-run tool-call, latency and budget measures"`.

### Task 3: Four-arm analysis and manipulation checks

**Files:**
- Create: `budgetpilot/bench/ablation.py`
- Test: `tests/test_ablation_analysis.py` (new)

**Interfaces:**
- Produces: `ABLATION_ARMS = ("baseline", "note", "gate", "both")`; `BASELINE = "baseline"`.
  `analyse_ablation(runs: List[Dict[str, Any]]) -> Dict[str, Any]` with keys: `blocks` (complete blocks), `blocks_dropped`, `arms` (per arm: `runs`, `passed`, `errors`, `mean_billing_units`, `mean_total_tokens`, `mean_cost_usd`, `mean_turns`, `mean_tool_calls`, `mean_hook_latency_ms`, `mean_note_tokens_est`, `savings_total_tokens_pct`, `gate` as `{verdict:rule: count}`, `acting_events`, `tokens_avoided_est`, `tasks_over_budget`), `contrasts` (for `note`, `gate`, `both`: `mean_change_pct`, `ci_low_pct`, `ci_high_pct`, `verdict`, each for scope `"main"` (non-held-out tasks), `"held_out"`, and `"all"`), `interaction` (`mean_pct`, `ci_low_pct`, `ci_high_pct`, `verdict`, same three scopes), `per_task`.
  `manipulation_checks(runs) -> List[Dict[str, Any]]` each `{"name": str, "ok": bool, "detail": str}`; `experiment_valid(checks) -> bool`.
  Definitions: total tokens = `in_tok + cache_w + cache_r + out_tok`; change for a block = `(arm - baseline) / baseline` on billing units; interaction for a block = `(both - note - gate + baseline) / baseline`; an arm's verdict follows `ab.analyse`'s four verdicts (including "not a saving: the pass rate is lower"); interaction verdict is `"sub-additive: combined saving is smaller than the sum"` when the interval is above zero, `"super-additive: combined saving is larger than the sum"` when below, else `"no evidence of interaction: the 95% interval includes zero"`.
  Manipulation checks (names fixed): `note_off_in_baseline_and_gate` (every run in those arms has `hooks.note_tokens_est == 0`); `note_on_in_note_and_both` (every run has `> 0`); `gate_inactive_in_baseline_and_note` (`hooks.acting_events == 0` and `trimmed_tokens_est == 0`); `no_hook_errors`; `usage_matches_transcript` (largest `usage_discrepancy` is 0); `blocks_complete` (no dropped blocks); `equal_arm_runs` (same run count per arm).
- Consumes: run dicts as produced by `ab.run_one` with the Task 2 `hooks` fields; `ab.bootstrap_ci` via `budgetpilot.bench.analysis.bootstrap_ci`.

- [ ] **Step 1: Write failing tests** in `tests/test_ablation_analysis.py` with a helper `run(task, arm, repeat, units, passed=True, held_out=False, **hooks)` building run dicts (include `in_tok`, `cache_w`, `cache_r`, `out_tok`, `ref_usd`, `turns`, `error: None`, `pair_id=f"x:{task}:{repeat}"`, and a `hooks` dict with the Task 2 fields, defaults consistent with each arm):
  - `test_contrasts_and_interaction_exact` [PDF-M-TOKENS, PDF-NONADD, PDF-ARM-B, PDF-ARM-C, PDF-ARM-D]: 4 tasks, all blocks `baseline=1000, note=800, gate=950, both=760` -> `mean_change_pct` `-20.0`, `-5.0`, `-24.0` for note, gate, both; interaction `mean_pct == 1.0`; interaction verdict starts `"sub-additive"` (identical blocks make the interval a point above zero; allow that case).
  - `test_super_additive_and_no_evidence` [PDF-NONADD]: `both=700` gives interaction `-4.0` and verdict starting `"super-additive"`; blocks with alternating `+/-` noise whose interval includes zero give `"no evidence of interaction"`.
  - `test_pass_rate_guard` [SPEC-PASSGUARD, PDF-M-SUCCESS]: `gate` arm fails 1 of 4 tasks while cheaper -> its verdict starts `"not a saving"`.
  - `test_incomplete_and_failed_blocks_are_dropped_and_counted` [SPEC-VALID]: one block missing the `gate` arm and one block where `note` has `billing_units=None, error="timed out"` -> `blocks_dropped == 2`, `blocks == N-2`, `arms["note"]["errors"] == 1`, and `blocks_complete` check fails.
  - `test_zero_or_missing_baseline_units_do_not_divide` [SPEC-VALID]: a baseline run with `billing_units=0` drops its block, no exception.
  - `test_held_out_reported_separately` [SPEC-HELDOUT]: two held-out tasks with a different effect leave the `"main"` figures unchanged and appear under `"held_out"`; `"all"` includes both.
  - `test_total_tokens_and_savings_column` [PDF-M-TOKENS, PDF-M-COST]: `savings_total_tokens_pct` for each arm equals `100 * (arm_total - baseline_total) / baseline_total` on the made-up token fields (assert one exact value).
  - `test_gate_behaviour_counts` [PDF-G-INTERCEPTED, PDF-G-MODIFIED, PDF-G-BUDGET, PDF-G-OVERHEAD, PDF-M-TOOLS]: summed `gate` counts and `tokens_avoided_est` per arm from the runs' `hooks`.
  - `test_manipulation_checks_pass_and_fail` [SPEC-VALID]: a consistent set passes all seven; for each check, mutate one run (note tokens in baseline, acting event in `note`, discrepancy 5, hook error flag, uneven arm counts) and assert exactly that check fails and `experiment_valid` is `False`.
- [ ] **Step 2: Run** `pytest tests/test_ablation_analysis.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `analyse_ablation`, `manipulation_checks`, `experiment_valid`. Group runs by `pair_id`; a block is complete when all four arms are present with non-null, non-zero-baseline `billing_units`; per-arm stats cover all runs of the arm, contrasts only complete blocks.
- [ ] **Step 4: Run** `pytest tests/test_ablation_analysis.py -v`. Expected: PASS.
- [ ] **Step 5: Record checkpoint.** `python -m budgetpilot.bench.testlog run --label task-3-analysis` then `python -m budgetpilot.bench.testlog build`. Expected: exit code 0; the report's "since baseline" section shows no regressed tests and lists this task's new tests as added; the coverage matrix shows this task's requirement ids as covered and passing.
- [ ] **Step 6: Commit** (include `docs/results/tests` and `docs/TEST_LOG.md`): `git commit -m "feat: four-arm ablation analysis, interaction estimate and manipulation checks"`.

### Task 4: Ablation runner

**Files:**
- Modify: `budgetpilot/bench/ablation.py`
- Test: `tests/test_ablation_runner.py` (extend)

**Interfaces:**
- Produces: `run_ablation(tasks: List[Dict[str, Any]], claude: str, repeats: int, model: str = "haiku", arms: Optional[List[str]] = None, fixture: Optional[Path] = None, seed: int = 0, timeout: int = 600, out_dir: Path = Path("bench_results"), resume: Optional[Path] = None, out: Callable[[str], None] = print, runner: Optional[Callable[..., Dict[str, Any]]] = None, tasks_path: Optional[Path] = None) -> Dict[str, Any]`. `arms` defaults to `ABLATION_ARMS`; `--arms baseline` alone is allowed (used by the pilot's solvability check; analysis is skipped when fewer than the four arms ran). Plan: one block per (task, repeat); arm order inside each block shuffled with `random.Random(seed)`; block order shuffled too. After every run, append one JSON line to `<out_dir>/<experiment>.runs.jsonl`; each real run is called with `keep_dir=<out_dir>/<experiment>_runs` so its transcript and hook database are kept. The result dict holds `experiment`, `model`, `repeats`, `arms`, `seed`, `tasks`, `provenance` (`git_commit`, `git_dirty: bool`, `task_file_sha256`, `claude_version`, `allowed_tools`, `python`), `runs`, `analysis`, `checks`, `valid`, `scope_limits`, `billing` (as `ab.run_experiment`). With `resume=<path to a .runs.jsonl>`, runs already recorded for the same `(task_id, repeat, arm)` are loaded and skipped; the first line of the jsonl is a header with `seed`, `model`, `arms`, `repeats`, `task_ids`, `task_file_sha256`, and a resume whose header differs raises `ValueError`.
- Consumes: `ab.run_one(claude, task, arm, repeat, fixture, model, timeout)`, `analyse_ablation`, `manipulation_checks` (Task 3).

- [ ] **Step 1: Write failing tests** (fake `runner` returning Task 3 style run dicts):
  - `test_every_block_has_all_four_arms_in_random_reproducible_order` [SPEC-REPRO]: 3 tasks x 2 repeats -> 24 calls; each block's arms are a permutation of the four; same seed gives the same sequence, another seed a different one; arms are not always in `ABLATION_ARMS` order.
  - `test_runs_are_saved_after_each_run` [SPEC-RESUME, SPEC-EVERYRUN]: the fake runner asserts the jsonl has exactly `calls_so_far` run lines (plus the header) before each call.
  - `test_crash_keeps_finished_runs_and_resume_completes` [SPEC-RESUME]: runner raises on call 5; the jsonl holds 4 runs; `run_ablation(..., resume=jsonl)` with a working runner makes only the remaining calls and returns all runs.
  - `test_resume_with_different_settings_is_refused` [SPEC-RESUME, SPEC-REPRO]: different seed, model, arm list, or task file hash each raise `ValueError` mentioning the field.
  - `test_provenance_recorded` [SPEC-REPRO]: result has a 40-hex `git_commit`, a 64-hex `task_file_sha256`, and `claude_version`.
  - `test_single_arm_run_skips_analysis` [SPEC-TASKS]: `arms=["baseline"]` returns runs and no `analysis`.
  - `test_with_a_fake_claude_each_arm_gets_its_flags` [PDF-ARM-A, PDF-ARM-B, PDF-ARM-C, PDF-ARM-D, SPEC-EVERYRUN]: the shell stub from `test_run_one_with_a_fake_claude` extended to append `BP_MODE`, `BP_NOTE`, `BP_GATE` to a file per call; after a one-task, one-repeat run through the real `ab.run_one`, the four calls show exactly the `ARM_ENV` values and no other BP flags.
- [ ] **Step 2: Run** `pytest tests/test_ablation_runner.py -v`. Expected: new tests FAIL.
- [ ] **Step 3: Implement** `run_ablation`. Use `git rev-parse HEAD` and `git status --porcelain` for provenance (fall back to `"unknown"` / `False` outside a git checkout).
- [ ] **Step 4: Run** `pytest tests/test_ablation_runner.py tests/test_ab.py -v`. Expected: PASS.
- [ ] **Step 5: Record checkpoint.** `python -m budgetpilot.bench.testlog run --label task-4-ablation-runner` then `python -m budgetpilot.bench.testlog build`. Expected: exit code 0; the report's "since baseline" section shows no regressed tests and lists this task's new tests as added; the coverage matrix shows this task's requirement ids as covered and passing.
- [ ] **Step 6: Commit** (include `docs/results/tests` and `docs/TEST_LOG.md`): `git commit -m "feat: ablation runner with block order, incremental saving and resume"`.

### Task 5: Report and command

**Files:**
- Modify: `budgetpilot/bench/ablation.py` (add `render_ablation`, `write_ablation_outputs`, `main_ablation`); `budgetpilot/cli.py` (subparser near line 2229, dispatch near line 2629); `CHANGELOG.md`
- Test: `tests/test_ablation_report.py` (new)

**Interfaces:**
- Produces: `render_ablation(result: Dict[str, Any]) -> str`; `write_ablation_outputs(result, out_dir: Path, report_md: Optional[Path]) -> Dict[str, str]` (JSON to `out_dir/<experiment>.json`, Markdown to `report_md`, default `docs/ABLATION.md`); `main_ablation(command: str, ...) -> int` with commands `run` and `report`. CLI: `bp ab ablate [--model haiku] [--repeats N] [--task ID ...] [--arms a,b] [--seed 0] [--timeout 600] [--out DIR] [--report-md PATH] [--resume PATH] [--yes]` and `bp ab ablate-report JSON [--report-md PATH]`.
- Report sections, in order: INVALID banner when `valid` is false; Result (headline contrasts and interaction for the main tasks, with intervals and verdicts); PDF-format table `| Arm | Total tokens | Savings vs baseline |` plus billing units, cost, pass rate, tool calls per arm; "What this tells us" lines generated from the measured verdicts (note alone, gate alone, combined, interaction); Gate behaviour (intercepted/rewritten/denied/would-be counts, tokens avoided, tasks over budget, note tokens, hook latency); Held-out tasks (own row); Per task; Manipulation checks (pass/fail list); Setup (model, seeds, commit, task file hash, Claude version, blocks); Every run (appendix table, one row per run), Caveats. Dollar figures only when `ab.ab_policy(result)["show_dollars"]`, otherwise cost columns read "not billed per token". Caveats text includes: arm A still runs the hooks; one model; synthetic repositories; headless runs with `BP_HITL=0`; hook latency covers PreToolUse only; billing units and cost are API-equivalent.
- Consumes: Task 3 and 4 functions; `ab.ab_policy`, `ab._n`.

- [ ] **Step 1: Write failing tests:**
  - `test_report_has_pdf_table_sections_and_measured_numbers` [PDF-M-TOKENS, PDF-M-COST, PDF-M-SUCCESS, PDF-M-TOOLS, PDF-G-INTERCEPTED, PDF-G-MODIFIED, PDF-G-BUDGET, PDF-G-OVERHEAD, PDF-NONADD, SPEC-NOPDFNUMBERS]: from a made-up valid result (reuse the Task 3 helper), the text contains `"| Arm | Total tokens | Savings vs baseline |"`, all four arm names, `"Interaction"`, `"Manipulation checks"`, `"## Caveats"`, the exact `-20.0%` main contrast; it does not contain `"hypothetical"` or the PDF numbers `"7,500"` and `"6,800"`.
  - `test_invalid_experiment_banner` [SPEC-VALID]: a result with a failing check starts with a line containing `"INVALID"`.
  - `test_no_dollar_figures_for_plan_billing` [PDF-M-COST]: with `billing.mode == "plan"` the report has no `$` character.
  - `test_held_out_row_is_separate` [SPEC-HELDOUT]: the headline contrast ignores held-out tasks and a `Held-out` section appears.
  - `test_report_command_rebuilds_the_same_markdown` [SPEC-REPRO]: `main_ablation("report", report_json=..., report_md=...)` reproduces the file byte for byte, as `test_experiment_order_is_random_but_reproducible_and_report_is_written` does for `bp ab`.
  - `test_report_lists_every_run` [SPEC-EVERYRUN]: for a made-up result with 24 runs, the "Every run" appendix has 24 rows, each with task, arm, repeat, pass/fail, billing units, total tokens, tool calls, acting gate events, wall time, and error text where present.
  - `test_ablate_needs_confirmation_and_states_run_count` [SPEC-TASKS]: without `--yes` and without a TTY the command prints the number of sessions (`tasks x repeats x arms`) and the plan-quota warning, returns 1, and starts nothing (model after `test_cli_needs_confirmation` in `tests/test_ab.py`).
- [ ] **Step 2: Run** `pytest tests/test_ablation_report.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the three functions and the CLI wiring; the confirmation text names the session count and warns it uses plan quota. Add a CHANGELOG entry describing the switches and the command.
- [ ] **Step 4: Run** the whole suite: `pytest -q`. Expected: PASS (same skips as Task 1 Step 1).
- [ ] **Step 5: Record checkpoint.** `python -m budgetpilot.bench.testlog run --label task-5-report-and-command` then `python -m budgetpilot.bench.testlog build`. Expected: exit code 0; the report's "since baseline" section shows no regressed tests and lists this task's new tests as added; the coverage matrix shows this task's requirement ids as covered and passing.
- [ ] **Step 6: Commit** (include `docs/results/tests` and `docs/TEST_LOG.md`): `git commit -m "feat: ablation report and bp ab ablate command"`.

### Task 6: Harder tasks, written down before any ablation run

**Files:**
- Modify: `bench/ab_tasks.yaml`
- Create: `bench/fixture_hidden/test_t9_*.py` ... `test_t12_*.py`; new files under `bench/fixture_repo/shop/` and `bench/fixture_repo/tests/` (new files only; do not edit existing fixture files, so t1 to t8 behave as before); `tests/fixtures/ab_solutions/t9_*.patch` ... `t12_*.patch` (reference solutions)
- Test: `tests/test_ab.py` (extend)

**Interfaces:**
- Produces: tasks `t9` to `t12` in `ab_tasks.yaml` with the existing schema (`id, prompt, base_commit, verify_command, expected_scope, hidden_test, held_out, smoke`); at least two of them `held_out: true`; none `smoke`.
- Consumes: `ab.load_tasks`, `ab.select_tasks`, `ab.prepare_workdir`, `ab.verify`.

Each new task must be a request a user could plausibly make, with a prompt that does not mention BudgetPilot, limits or the gate. Properties to cover, one task each (specifics are the implementer's call, noted in the task file as comments):
- `t9`: a bug whose file is not named in the prompt and is found only by searching (the 3,155-line `catalog.py` makes a broad search expensive).
- `t10`: a change across several files where running the whole test suite is the natural way to confirm (full-suite temptation; `expected_scope: 3`).
- `t11`: a change after which a naive `pytest -v` run prints several thousand characters (add a passing parametrized visible test file of 300+ cases in a new file).
- `t12`: a multi-file rename or constant extraction at `expected_scope: 3`, held out.

- [ ] **Step 1: Write failing tests** in `tests/test_ab.py`:
  - `test_new_tasks_are_solvable_and_not_trivially_passing` [SPEC-TASKS]: for each task id in `t9..t12`, on a fresh `prepare_workdir`, `ab.verify` is `False`; after `git apply tests/fixtures/ab_solutions/<id>.patch` it is `True`; the visible `tests` still pass afterwards.
  - `test_task_file_shape` [SPEC-TASKS, SPEC-HELDOUT]: at least 12 tasks, at least 4 held out in total (t7, t8 plus two new), `t9..t12` not `smoke`, every prompt free of the words `BudgetPilot`, `gate`, `scope`, `budget`.
  - In `tests/test_testlog.py` (documented, `Covers: SPEC-RECORD`): `test_every_requirement_is_covered_by_a_test`: using `test_purposes(tests/)` and `tests/requirements.yaml`, every requirement id appears in at least one test's `Covers:` line and no `Covers:` id is unknown.
  - Existing `test_fixture_passes_its_visible_tests_and_fails_every_hidden_test` must keep passing for all tasks, and `test_shipped_tasks_and_fixture` still asserts scopes `{1,2,3}`.
- [ ] **Step 2: Run** `pytest tests/test_ab.py -v`. Expected: FAIL (tasks missing).
- [ ] **Step 3: Implement** the tasks, fixture additions, hidden tests and reference patches.
- [ ] **Step 4: Run** `pytest tests/test_ab.py -v`. Expected: PASS.
- [ ] **Step 5: Freeze.** Commit, then record `git rev-parse HEAD` and `sha256sum bench/ab_tasks.yaml` in the commit body. From here until the full run ends, tasks, fixture and hidden tests change only to fix a defect found in the pilot, and each such change is noted in the report's Setup section.
- [ ] **Step 6: Record checkpoint.** `python -m budgetpilot.bench.testlog run --label task-6-harder-tasks` then `python -m budgetpilot.bench.testlog build`. Expected: exit code 0; the report's "since baseline" section shows no regressed tests and lists this task's new tests as added; the coverage matrix shows this task's requirement ids as covered and passing.
- [ ] **Step 7: Commit** (include `docs/results/tests` and `docs/TEST_LOG.md`): `git commit -m "bench: four harder tasks for the ablation study"`.

### Task 7: Pilot (real model)

**Files:**
- Create: `docs/results/ablation_pilot_<experiment>.json` and `docs/results/ablation_pilot_<experiment>.md` (copied from the command's outputs)

Needs the `claude` executable and the user's plan quota. Tell the user the session counts and get a yes before each command; the command also asks.

- [ ] **Step 1: Solvability check.** `bp ab ablate --arms baseline --task t9_... --task t10_... --task t11_... --task t12_... --repeats 3 --report-md /dev/null` (new tasks, baseline arm only, 12 sessions). Expected: each new task passes in at least 2 of 3; a task that passes 0 of 3 is a defect to fix (Task 6 rules) or drop, and the user is told.
- [ ] **Step 2: Pilot.** `bp ab ablate --repeats 3 --seed 0` with one `--task` flag for each of `t1_discount`, `t2_cart_quantity`, `t3_sku_case`, `t4_eu_tax`, `t5_out_of_stock`, `t6_rename_format_money`, `t7_slugify`, `t8_report_count` (96 sessions, about 25 minutes). Expected: the run finishes, `valid` is true. If a manipulation check fails, stop and diagnose with the systematic-debugging skill before spending more quota.
- [ ] **Step 3: Review with the user.** Show: manipulation checks, pass rates by arm, whether the gate acted in arms C and D and how often, the widths of the intervals. Decide together whether the full run is worth running as designed or the tasks need changing first.
- [ ] **Step 4: Record and commit.** Copy the pilot JSON, JSONL and report to `docs/results/` as `ablation_pilot_<experiment>.*`, run `python -m budgetpilot.bench.testlog build` so `docs/TEST_LOG.md` and the index list the pilot, then commit (pilot results are never pooled with the full run).

### Task 8: Full run and write-up

**Files:**
- Create: `docs/ABLATION.md` (written by the command), `docs/results/ablation_<experiment>.json`
- Modify: `README.md` and `docs/RESULTS.md` only with wording the user approves

- [ ] **Step 1: Full run.** `bp ab ablate --repeats 5 --seed 1 --yes` after the user confirms the count (12 tasks x 5 x 4 = 240 sessions). Use `--resume` if it is interrupted.
- [ ] **Step 2: Check validity.** Open `docs/ABLATION.md`. If the INVALID banner is present, do not interpret; diagnose first.
- [ ] **Step 3: Verify the PDF checklist** in the spec line by line against the report: arms, total tokens, cost, success rate, tool calls, calls intercepted, blocked or modified, budget violations prevented, governance overhead, and the four interpretation lines. Fix gaps in the generator (Task 5), not in the Markdown.
- [ ] **Step 4: Present** the result to the user in plain words, including any result that disagrees with the first A/B test. Propose README wording only from the measured intervals and wait for approval before editing README or RESULTS.md.
- [ ] **Step 5: Final checkpoint and index.** `python -m budgetpilot.bench.testlog run --label final`, then `build`. Expected: exit code 0, no regressions against the baseline, every requirement in the coverage matrix covered and passing, the pilot and full experiments listed. Show the user `docs/results/tests/index.html`. The PDF of every recorded test comes next (Task 9), and publishing the index as a private page is offered once afterwards.
- [ ] **Step 6: Commit:** `git commit -m "docs: ablation study results and test record"`.

### Task 9: Final PDF of every recorded test

**Files:**
- Modify: `budgetpilot/bench/testlog.py`
- Test: `tests/test_testlog.py` (extend)
- Create (generated): `docs/ABLATION_TEST_RECORD.html`, `docs/ABLATION_TEST_RECORD.pdf`

**Interfaces:**
- Produces: `render_record_html(checkpoints: List[Dict[str, Any]], experiments: List[Dict[str, Any]], matrix: List[Dict[str, Any]]) -> str` (print-styled, self-contained, no collapsed sections); `html_to_pdf(html_path: Path, pdf_path: Path) -> bool` (uses the executable named by `BP_CHROME_BIN`, else `google-chrome`, `chromium`, `chromium-browser` from PATH, run headless with `--print-to-pdf`; returns `False` and prints how to print the HTML by hand when no browser is found); CLI `python -m budgetpilot.bench.testlog pdf [--out docs/ABLATION_TEST_RECORD.pdf]`.
- PDF contents, in order: cover (study title, date, commit, branch, python, platform, number of checkpoints and experiments); contents list; summary (final totals, trend table of passed/failed/skipped per checkpoint, regressions ever seen and how they were resolved); requirement coverage matrix; **every test**, one row per test across the whole record (id, purpose, covers, and a column per checkpoint showing `P`, `F`, `E`, `S` or `-` for not yet present, plus the final duration), grouped by file, with the first checkpoint each test appeared in; failures and errors seen at any checkpoint, with messages; checkpoint log (label, time, commit, counts); experiments (pilot and full: headline contrasts, manipulation checks, the "Every run" table); environment and how to reproduce (commands and seeds).
- Consumes: checkpoint `summary.json` files, experiment JSON files, `coverage_matrix` (Task 0).

- [ ] **Step 1: Write failing tests** (documented; `Covers: SPEC-PDF`):
  - `test_record_html_lists_every_test_with_history`: three made-up checkpoints where one test is added in the second and one fails in the third and is fixed in the fourth: the output has exactly one row per distinct test id, a column per checkpoint, the expected `P`/`F`/`-` marks, and the first-appeared label.
  - `test_record_html_has_all_sections_and_every_run_row`: contains the cover, contents, summary trend, coverage matrix, failures-seen, checkpoint log and experiments sections, and an "Every run" row for each run of a made-up experiment.
  - `test_html_to_pdf_calls_the_browser_headless`: with `BP_CHROME_BIN` pointing at a stub script that records its arguments and writes a file, the call includes `--headless` and `--print-to-pdf=<path>` and returns `True`.
  - `test_html_to_pdf_without_a_browser_keeps_the_html_and_says_so`: with no browser on PATH and `BP_CHROME_BIN` unset it returns `False`, prints a hint, and the HTML file exists.
- [ ] **Step 2: Run** `pytest tests/test_testlog.py -v`. Expected: new tests FAIL.
- [ ] **Step 3: Implement** the two functions and the `pdf` command (it first runs `build`, reads all checkpoints in `docs/results/tests` and experiments in `docs/results`, writes the HTML, converts it). Print CSS: A4, page numbers in the footer, repeated table headers, rows never split across pages, outcomes shown by letter and colour so a black-and-white print still reads.
- [ ] **Step 4: Run** `pytest tests/test_testlog.py -v`. Expected: PASS.
- [ ] **Step 5: Generate and check the real PDF.** After Task 8's final checkpoint: `python -m budgetpilot.bench.testlog pdf`. Open `docs/ABLATION_TEST_RECORD.pdf` page by page with the Read tool. Check: the total number of test rows equals the final checkpoint's total; the first page matches the cover data; a failed-then-fixed test (if any) shows its history; tables are not cut off at the page edge; the experiment pages show the real pilot and full results. Fix the generator, not the PDF, and regenerate.
- [ ] **Step 6: Final checkpoint** (the generator tests are new tests): `python -m budgetpilot.bench.testlog run --label task-9-pdf`, `build`, then regenerate the PDF so it includes this checkpoint.
- [ ] **Step 7: Commit:** `git add docs/ABLATION_TEST_RECORD.* docs/results/tests docs/TEST_LOG.md budgetpilot/bench/testlog.py tests/test_testlog.py && git commit -m "docs: PDF record of every test"`.

---

## Self-review

- **Spec coverage:** arms (Task 2), switches (1), metrics incl. tool calls and latency (2, 3), interaction and pass-rate guard (3), PDF table and checklist (5, 8), held-out (3, 5, 6), tasks frozen before runs (6), tests 1 to 5 of the spec's Testing section: unit (1 to 5), manipulation checks (3), fake `claude` (4), pilot (7), full run with provenance (4, 8). Non-goals respected: defaults unchanged, no tuning.
- **PDF:** Task 9 builds `docs/ABLATION_TEST_RECORD.pdf` from the checkpoints and experiments, with every test as a row and a column per checkpoint, and checks it page by page.
- **Recording:** Task 0 (recorder, requirements, baseline), a checkpoint step at the end of Tasks 1 to 6, the every-run appendix (Task 5), kept transcripts (Tasks 2 and 4), experiment records indexed (Tasks 7 and 8), final checkpoint and index (Task 8). Requirement coverage is itself tested (Task 6).
- **Types:** `ARM_ENV` / `child_env(arm, bp_home)` (Task 2) are used by Task 4; `hooks.note_tokens_est`, `acting_events`, `trimmed_tokens_est`, `tool_calls`, `hook_latency_ms` (Task 2) are read by Task 3 checks; result keys `analysis`, `checks`, `valid`, `provenance` (Task 4) are read by Task 5.
- **Open assumption:** `hooks.trimmed_tokens_est` already exists in `ab.hook_stats` (verified). Hook latency covers PreToolUse only (the only hook that records it); stated in the report caveats.
