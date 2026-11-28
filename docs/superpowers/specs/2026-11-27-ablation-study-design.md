# Ablation study: scope note vs governance gate

Status: draft for approval. Source of the arms and metrics: `ABLATION STUDY.pdf`.

## Intent and why

The first paired test ([RESULTS.md](../../RESULTS.md)) found BudgetPilot used 15.5% fewer billing units with enforce on than with observe, and that the gate changed only 4 calls. The saving probably came from the short note BudgetPilot adds to the prompt, not from the gate. That test cannot say which, because enforce switches both on together.

This study separates the two so the project can say, with numbers, what each part contributes, whether they add up, and whether either costs correctness.

Audience for the result: whoever decides which parts of BudgetPilot to keep and what to claim in the README.

## The two components

- **Note** (component A in the PDF): the text added to the model's context in enforce mode. It is the output contract (`CONTRACT_TEXT`, once per session) plus the per-task scope line (`scope_context`), both in `budgetpilot/adapters/hook_engine.py`. Estimated about 47 tokens. Treated as one component, as in the PDF.
- **Gate** (component B): everything else enforce does. PreToolUse rewrites, denials and dialogs; output trimming; edit-size caps; identical-retry blocking; recovery routing; and the messages those produce for the model (budget summaries, recovery notes). My call: those messages belong to the gate because the gate triggers them.

## Arms

| Arm | Name | Note | Gate | How it runs |
|---|---|---|---|---|
| A | baseline | off | off | `BP_MODE=observe` (exists today) |
| B | note | on | off | `BP_MODE=enforce`, `BP_GATE=0` |
| C | gate | off | on | `BP_MODE=enforce`, `BP_NOTE=0` |
| D | both | on | on | `BP_MODE=enforce` (exists today) |

With the gate off, it still evaluates each call and logs what it would have done (`would_rewrite`, `would_deny`), as observe mode does today. That gives "calls that would have been intercepted" in arms A and B.

Caveat the PDF does not state: arm A still runs the hook processes, so it measures the effect of BudgetPilot's interventions, not of installing it.

## Goals

1. Effect of each component alone and together on billing units, with a 95% interval, against baseline.
2. An interaction estimate: I = D - B - C + A (billing units, relative). Not additive when its interval excludes zero.
3. A pass-rate guard: a saving counts only if the pass rate did not drop.
4. Gate behaviour: calls intercepted, rewritten, denied, estimated tokens avoided, and overhead (note tokens and hook latency).
5. A task set on which the gate has something to do, fixed before any ablation run.

## Metrics (from the PDF)

| Metric | Source |
|---|---|
| Total tokens, billing units | session transcript (exists) |
| Total cost | API-equivalent estimate, `ref_usd` (exists); plan sessions have no real dollars |
| Task success | hidden test (exists) |
| Tool calls per run | new: count from the hook tool log or transcript |
| Calls intercepted / rewritten / denied | `gate_events` (exists) |
| Budget violations prevented | denials + rewrites, with estimated tokens avoided (exists) |
| Governance overhead | note tokens (exists) and hook latency per run (new) |

## PDF conformance checklist (everything in `ABLATION STUDY.pdf` is followed)

- Arms A, B, C, D exactly as the PDF defines them (see Arms; arm A caveat disclosed).
- Metrics: total tokens (reported raw as input + cache + output, next to billing units, because the PDF's table is in tokens), total cost, task success rate, tool calls.
- Gate-specific: calls intercepted, calls blocked or modified, budget violations prevented, governance overhead. "Budget violations prevented" is reported as denials plus rewrites, with estimated tokens avoided, and the number of tasks that exceeded their context or output budget in each arm.
- Report table in the PDF's format (Arm, Total tokens, Savings vs baseline), measured numbers only. The PDF's example numbers are hypothetical and appear nowhere.
- Interpretation lines from the PDF (note alone, gate alone, combined, non-additivity), each stated from the measured intervals.

## Testing

1. **Unit tests** (written first): the four flag combinations in the hook engine, checking what is added to the model's context and which gate outcomes act or are only logged; the interaction and savings maths on made-up numbers; four-arm analysis and report; default behaviour unchanged when no new variable is set.
2. **Manipulation checks** (run on every experiment, reported in the report, and the experiment is marked invalid if any fails): arm A and arm C add zero note tokens; arm B has zero acting gate events and only `would_*` events; arm C and arm D have the note absent or present as designed; no hook errors; transcript token totals match `claude -p` usage.
3. **Harness test with a fake `claude`**: the runner already accepts a runner function; a four-arm run with a stub proves ordering, per-run flags, saving after each run, and the report end to end without spending anything.
4. **Pilot with the real model**, then review before the full run. Pilot (the 8 existing tasks in all four arms, plus the 4 new tasks in the baseline arm only) checks that every new task passes in the baseline arm and that the gate fires somewhere on at least some of them.
5. **Full run**, with the seed, the task file hash and the code commit recorded in the result so it can be reproduced.

## Recording and reports (added at the user's request)

Every test run, from before the first change to the final run, is recorded and documented.

- **Checkpoints.** A small recorder runs the test suite and saves a numbered checkpoint under `docs/results/tests/`: raw JUnit XML, the pytest log, a JSON summary (counts, duration, commit, whether the tree was dirty, Python and platform) and a self-contained HTML report. One checkpoint is taken before any code changes (the baseline) and one at the end of every plan task.
- **Every test documented.** Each new test carries a one-line purpose and a `Covers:` line naming requirement ids from `tests/requirements.yaml` (the PDF's arms, metrics and gate measures, plus this spec's rules). The report lists every test with its outcome, duration and purpose. Existing tests are recorded by name and outcome, and by their docstring where they have one; they are not rewritten.
- **Coverage matrix.** Requirement id -> tests -> outcome. A requirement with no test, or only failing tests, is flagged. A test checks that every requirement id is covered by at least one test.
- **Changes between checkpoints.** Tests added, removed, newly failing and newly passing, against the previous checkpoint and against the baseline.
- **Experiment records.** Every real-model run (pilot and full) is listed row by row in its report (task, arm, repeat, passed, billing units, tokens, tool calls, gate events, wall time). Raw per-run transcripts and hook databases are kept under `bench_results/` (not committed); the committed record is the JSON, the JSONL and the report.
- **Final PDF.** When everything is finished, one PDF (`docs/ABLATION_TEST_RECORD.pdf`) contains every recorded test: one row per test with its purpose, the requirements it covers and its outcome at every checkpoint, plus the coverage matrix, every failure seen along the way, the checkpoint log and both experiments with their every-run tables. It is built from the saved data by headless Chrome (already installed), and checked page by page.
- **Index.** `docs/TEST_LOG.md` and `docs/results/tests/index.html` list all checkpoints and experiments in time order, with a pass-count trend. At the end the user can ask for the index to be published as a private page.

## Non-goals

- No change to default behaviour: with no new variable set, the hooks behave as now.
- No splitting the note into contract and scope line.
- No tuning of scope limits or gate rules from these results.
- No claim beyond one model (Claude Haiku 5.5), synthetic repositories and headless runs.
- No fifth "hooks off" arm to measure the cost of installing. Hook latency is recorded instead.

## Anti-goals

- A result that favours the gate because tasks were written to trigger it. Mitigation: the task spec is committed before any ablation run; at least two new tasks are held out; every new task must be one a user could plausibly ask; tasks are kept or dropped by the baseline arm's pilot behaviour only, never by gate or note results.
- A saving reported alongside a lower pass rate.
- Hypothetical or example numbers in any report.

## Approaches considered

1. Switches plus the existing harness, existing 7 tasks only. Smallest. The gate barely fires on those tasks, so arm C would probably equal baseline and tell us little about the gate.
2. Switches plus the existing harness, plus harder tasks and more repeats. **Chosen.** Reasons above.
3. A separate ablation script. Rejected: duplicates the harness, ledger and verification.

## Design

1. **Switches.** `BP_NOTE` and `BP_GATE`, read next to the mode checks in `hook_engine.py` (note at the two `mode == "enforce"` context sites; gate at the acting/enforce sites). Default on. `BP_GATE=0` runs the gate on the observe path.
2. **Runner.** `bp ab ablate` (same harness, arms from the table), random arm order inside each (task, repeat) block, a fresh fixture copy and session per run, `BP_HITL=0`, model chosen by flag (default `haiku`). Each run record stores its note and gate flags.
3. **Analysis.** Per arm: pass rate, mean billing units, turns, output tokens, tool calls, hook latency. Contrasts B, C, D against A, and the interaction, each as a paired bootstrap interval over blocks (the existing `bootstrap_ci`). Per-task breakdown and a table in the PDF's format ("Savings vs baseline") filled with measured numbers only.
4. **Report.** Written by the command to `docs/ABLATION.md` and a raw JSON file in `docs/results/`, like RESULTS.md. Not hand-edited.
5. **Tasks.** Keep t1 to t8 (t7 and t8 are already held out). Add at least 4 harder tasks, at least 2 of them held out, covering for example: a bug in the large file that must be located without being named; a task that tempts a full test-suite run; noisy test failures; a cross-file change at scope 3. May need more fixture files. Each must pass in the baseline arm during the pilot, otherwise it measures nothing.

## How many runs

Measured in the first test: the paired relative difference had a standard deviation of about 7.4% over 6 pairs (a rough figure), and a run cost about $0.005 API-equivalent and 14 s. A 95% interval half-width is about 1.96 x SD / sqrt(pairs). Planning SD at 10% because harder tasks vary more:

| Stage | Runs | Blocks (pairs per contrast) | Half-width, one effect | Half-width, interaction |
|---|---|---|---|---|
| Pilot | 8 existing tasks x 3 repeats x 4 arms = 96 (plus 4 new tasks x 3 repeats in the baseline arm only = 12, to check they are solvable) | 24 | about 4.0 points | about 5.7 points |
| Full | 12 tasks x 5 repeats x 4 arms = 240 | 60 | about 2.5 points | about 3.6 points |

Reading it: the pilot can show a note effect near 15% but not a gate effect of 5% or less. The full run can resolve differences of about 3 points for one component and about 4 for the interaction. Cost is not the limit: 240 runs is about $1 at the first test's rate, a few dollars if harder tasks run 3 to 5 times longer. Time is: about 1 hour at 14 s per run, perhaps 4 hours if runs take a minute. Minimum for any result worth reading: 6 blocks per contrast gives a 5-point half-width at best and cannot support the interaction.

## Constraints

- Plan login, no `ANTHROPIC_API_KEY` in test sessions (already enforced by `child_env`).
- Held-out tasks are reported separately and never used to adjust anything.
- Results are labelled with the billing mode of each session, as the rest of BudgetPilot does.

## Left to the builder

- Exact tool-call count source and hook latency capture.
- Whether the experiment writes results incrementally. If it only writes at the end, a crash loses all runs; add saving after each run.
- Names of the new tasks and what fixture files they need.
- Whether to also resample by task, since repeats of one task are not independent (report the per-task table either way).
- Unit tests: flag combinations in the hook engine; the interaction maths on made-up numbers; analysis with four arms.
