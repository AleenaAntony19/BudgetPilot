# BudgetPilot ablation study: scope note x governance gate

Experiment `ablation_20261127_225302`. Written by `bp ab ablate`; do not edit by hand. Raw data: `docs/results/ablation_20261127_225302.json` (when archived) or `bench_results/`.

## Result

Main tasks only: 40 complete blocks (one block = one task and repeat, run in all four arms). Held-out tasks are reported in their own section.

| Comparison with baseline | Blocks | Change in billing units | 95% interval | Verdict |
|---|---|---|---|---|
| Scope note alone (B) | 40 | -9.5% | -16.5% to -1.9% | saving: the whole 95% interval is below zero and the pass rate did not drop |
| Governance gate alone (C) | 40 | +5.8% | -0.3% to +12.3% | inconclusive: the 95% interval includes zero |
| Note and gate together (D) | 40 | -6.2% | -14.3% to +2.7% | inconclusive: the 95% interval includes zero |
| Interaction (D − B − C + A) | 40 | -2.5% | -9.7% to +5.4% | no evidence of interaction: the 95% interval includes zero |

A negative change means fewer billing units than baseline. A saving only counts if the pass rate did not drop. The interaction is zero when the two components simply add up; above zero the combined saving is smaller than the sum, below zero it is larger.

## Arms

| Arm | Total tokens | Savings vs baseline |
|---|---|---|
| A: baseline | 160,896 | 0.0% |
| B: note | 127,764 | -20.6% |
| C: gate | 168,161 | +4.5% |
| D: both | 130,614 | -18.8% |

Total tokens are the mean per run of input + cache writes + cache reads + output.

| Arm | Passed | Mean billing units (relative weighting, not dollars) | Mean cost | Mean turns | Mean tool calls |
|---|---|---|---|---|---|
| A: baseline | 60/60 | 59,644 | not billed per token | 6.5 | 10.1 |
| B: note | 60/60 | 55,167 | not billed per token | 5.0 | 8.1 |
| C: gate | 60/60 | 62,058 | not billed per token | 6.8 | 10.5 |
| D: both | 60/60 | 53,988 | not billed per token | 5.2 | 7.7 |

## What this tells us

- Scope note alone (B): -9.5% (95% interval -16.5% to -1.9%) billing units against baseline; saving: the whole 95% interval is below zero and the pass rate did not drop.
- Governance gate alone (C): +5.8% (95% interval -0.3% to +12.3%) billing units against baseline; inconclusive: the 95% interval includes zero.
- Note and gate together (D): -6.2% (95% interval -14.3% to +2.7%) billing units against baseline; inconclusive: the 95% interval includes zero.
- Interaction: -2.5% (95% interval -9.7% to +5.4%); no evidence of interaction: the 95% interval includes zero.

## Gate behaviour

| Arm | Acting events | Gate events | Tokens avoided (est.) | Tasks over budget | Note tokens per run (est.) | Hook latency per run (ms, PreToolUse only) |
|---|---|---|---|---|---|---|
| A: baseline | 0 | would_context:bash_ok x3, would_deny:bash_cat_large x6, would_deny:bash_full_suite x12, would_deny:bash_grep_recursive x17, would_deny:bash_ls_recursive x3, would_deny:budget_reached x5, would_rewrite:grep_head_limit x61 | 0 | 5 | 0.0 | 31.8 |
| B: note | 0 | would_context:bash_ok x4, would_deny:bash_ls_recursive x1, would_deny:budget_reached x4, would_rewrite:grep_head_limit x34 | 0 | 5 | 43.8 | 24.8 |
| C: gate | 101 | context:bash_ok x4, deny:bash_cat_large x3, deny:bash_full_suite x3, deny:bash_grep_recursive x13, deny:bash_ls_recursive x5, deny:budget_reached x4, deny:glob_repo_wide x1, rewrite:grep_head_limit x68 | 2,590 | 9 | 0.0 | 64.9 |
| D: both | 45 | context:bash_ok x3, context:edit_ok x1, deny:budget_reached x5, rewrite:grep_head_limit x36 | 0 | 5 | 43.8 | 51.9 |

Acting events are calls the gate rewrote, denied or sent to a dialog. Events named `would_...` are calls it logged but left alone because the gate was off for that arm.

## Held-out tasks

| Comparison with baseline | Blocks | Change in billing units | 95% interval | Verdict |
|---|---|---|---|---|
| Scope note alone (B) | 20 | -5.4% | -14.3% to +3.5% | inconclusive: the 95% interval includes zero |
| Governance gate alone (C) | 20 | +6.1% | -4.8% to +16.9% | inconclusive: the 95% interval includes zero |
| Note and gate together (D) | 20 | -14.6% | -22.8% to -4.8% | saving: the whole 95% interval is below zero and the pass rate did not drop |
| Interaction (D − B − C + A) | 20 | -15.2% | -32.3% to -1.9% | super-additive: combined saving is larger than the sum |

## Per task

| Task | Held out | Blocks | Note | Gate | Both | Passed (baseline / note / gate / both) |
|---|---|---|---|---|---|---|
| t10_loyalty_discount | no | 5 | -7.8% | +8.0% | -7.8% | 5/5 / 5/5 / 5/5 / 5/5 |
| t11_catalog_search | yes | 5 | +10.5% | +3.7% | -13.9% | 5/5 / 5/5 / 5/5 / 5/5 |
| t12_rename_items | yes | 5 | +1.6% | +6.8% | -4.3% | 5/5 / 5/5 / 5/5 / 5/5 |
| t1_discount | no | 5 | -12.6% | +4.1% | -12.3% | 5/5 / 5/5 / 5/5 / 5/5 |
| t2_cart_quantity | no | 5 | -10.6% | +3.8% | -7.8% | 5/5 / 5/5 / 5/5 / 5/5 |
| t3_sku_case | no | 5 | +24.8% | +1.6% | +43.7% | 5/5 / 5/5 / 5/5 / 5/5 |
| t4_eu_tax | no | 5 | -35.4% | +14.8% | -31.8% | 5/5 / 5/5 / 5/5 / 5/5 |
| t5_out_of_stock | no | 5 | -27.7% | +16.1% | -28.1% | 5/5 / 5/5 / 5/5 / 5/5 |
| t6_rename_format_money | no | 5 | -9.7% | -5.2% | -8.5% | 5/5 / 5/5 / 5/5 / 5/5 |
| t7_slugify | yes | 5 | -8.5% | +5.8% | -13.0% | 5/5 / 5/5 / 5/5 / 5/5 |
| t8_report_count | yes | 5 | -25.4% | +8.0% | -27.1% | 5/5 / 5/5 / 5/5 / 5/5 |
| t9_free_delivery | no | 5 | +3.0% | +2.9% | +3.0% | 5/5 / 5/5 / 5/5 / 5/5 |

## Manipulation checks

- [x] `note_off_in_baseline_and_gate`: no note tokens where the note is off: 120 runs checked
- [x] `note_on_in_note_and_both`: note tokens present where the note is on: 120 runs checked
- [x] `gate_inactive_in_baseline_and_note`: no acting gate events or trimming where the gate is off: 120 runs checked
- [x] `no_hook_errors`: no hook errors logged: 240 runs checked
- [x] `hooks_fire_once`: one gate event per tool call that reached the hooks (no hook fired twice or went missing; calls Claude Code rejects as invalid never reach them): 240 runs checked
- [x] `usage_matches_transcript`: transcript totals equal Claude Code's reported usage: 240 runs checked
- [x] `blocks_complete`: all 60 blocks complete
- [x] `equal_arm_runs`: runs per arm: baseline 60, note 60, gate 60, both 60

## Setup

| Item | Value |
|---|---|
| Host | 2.1.332 (Claude Code), headless (`claude -p`), `--permission-mode acceptEdits` |
| Model | `haiku` in every arm, default effort, a fresh session per run |
| Arms | `baseline` = observe mode (hooks measure, never act, no note); `note` = note only (`BP_GATE=0`); `gate` = gate only (`BP_NOTE=0`); `both` = enforce mode; `BP_HITL=0` in all |
| Runs | 240 = 12 tasks x 5 repeats x 4 arms, blocks and arms in random order (seed 1) |
| Blocks | 60 complete, 0 dropped |
| Repository | `bench/fixture_repo` (synthetic) |
| Success | a hidden test per task, copied in after the agent stops |
| Allowed tools | `Read,Edit,Write,Grep,Glob,Bash(pytest *),Bash(python -m pytest *)` |
| Billing | unknown (low confidence) |
| Cost measure | billing units (relative weighting, not dollars) from the session transcript |
| Code commit | `44e91f6ce349dacad72040eb62ca1dedb23ec9d0` (with uncommitted changes) |
| Task file SHA-256 | `fb0d480eecc7c4215cfd94588a26382f2fb8947f0e659b85d092ce51811ff94f` |

## Voided runs

These runs are not in any figure above. Each was set aside for a reason that is not the experiment's own, then run again; the original is kept in the saved record.

| Task | Arm | Repeat | Reason | What it showed |
|---|---|---|---|---|
| t8_report_count | gate | 1 | network outage (ENOTFOUND): the session never reached the model | FAIL |
| t2_cart_quantity | baseline | 3 | network outage (ENOTFOUND): the session never reached the model | FAIL |
| t2_cart_quantity | note | 3 | network outage (ENOTFOUND): the session never reached the model | FAIL |
| t2_cart_quantity | gate | 3 | network outage (ENOTFOUND): the session never reached the model | FAIL |
| t2_cart_quantity | both | 3 | network outage (ENOTFOUND): the session never reached the model | FAIL |
| t7_slugify | baseline | 1 | connection dropped and retried mid-session: transcript usage no longer matches Claude Code's reported usage | pass |
| t7_slugify | gate | 3 | one gate event missing for a Glob call that ran in parallel with a Grep: hooks_fire_once failed, cause not established | pass |

## Every run

| Task | Arm | Repeat | Result | Billing units | Total tokens | Tool calls | Acting gate events | Wall (s) | Error |
|---|---|---|---|---|---|---|---|---|---|
| t10_loyalty_discount | baseline | 0 | pass | 75,036 | 171,679 | 10 | 0 | 28 |  |
| t10_loyalty_discount | note | 0 | pass | 95,483 | 207,889 | 11 | 0 | 54 |  |
| t10_loyalty_discount | gate | 0 | pass | 100,363 | 225,416 | 12 | 0 | 36 |  |
| t10_loyalty_discount | both | 0 | pass | 113,613 | 388,469 | 13 | 0 | 46 |  |
| t10_loyalty_discount | baseline | 1 | pass | 118,128 | 296,714 | 16 | 0 | 86 |  |
| t10_loyalty_discount | note | 1 | pass | 88,596 | 235,578 | 12 | 0 | 33 |  |
| t10_loyalty_discount | gate | 1 | pass | 102,445 | 244,552 | 13 | 0 | 41 |  |
| t10_loyalty_discount | both | 1 | pass | 77,392 | 172,280 | 10 | 0 | 29 |  |
| t10_loyalty_discount | baseline | 2 | pass | 117,498 | 315,563 | 9 | 0 | 47 |  |
| t10_loyalty_discount | note | 2 | pass | 76,578 | 173,897 | 9 | 0 | 31 |  |
| t10_loyalty_discount | gate | 2 | pass | 120,652 | 370,828 | 20 | 1 | 47 |  |
| t10_loyalty_discount | both | 2 | pass | 73,535 | 175,181 | 10 | 0 | 32 |  |
| t10_loyalty_discount | baseline | 3 | pass | 95,803 | 243,283 | 18 | 0 | 39 |  |
| t10_loyalty_discount | note | 3 | pass | 97,281 | 238,008 | 18 | 0 | 48 |  |
| t10_loyalty_discount | gate | 3 | pass | 101,656 | 242,590 | 10 | 0 | 41 |  |
| t10_loyalty_discount | both | 3 | pass | 76,919 | 172,311 | 9 | 0 | 29 |  |
| t10_loyalty_discount | baseline | 4 | pass | 97,416 | 241,639 | 14 | 0 | 38 |  |
| t10_loyalty_discount | note | 4 | pass | 89,890 | 212,144 | 13 | 0 | 39 |  |
| t10_loyalty_discount | gate | 4 | pass | 107,869 | 276,509 | 18 | 0 | 41 |  |
| t10_loyalty_discount | both | 4 | pass | 98,380 | 293,089 | 19 | 2 | 37 |  |
| t11_catalog_search | baseline | 0 | pass | 91,224 | 290,685 | 12 | 0 | 29 |  |
| t11_catalog_search | note | 0 | pass | 66,918 | 218,314 | 10 | 0 | 21 |  |
| t11_catalog_search | gate | 0 | pass | 67,395 | 216,116 | 10 | 1 | 26 |  |
| t11_catalog_search | both | 0 | pass | 71,268 | 243,055 | 10 | 1 | 23 |  |
| t11_catalog_search | baseline | 1 | pass | 82,085 | 255,005 | 10 | 0 | 58 |  |
| t11_catalog_search | note | 1 | pass | 111,970 | 198,379 | 7 | 0 | 49 |  |
| t11_catalog_search | gate | 1 | pass | 132,061 | 316,777 | 8 | 0 | 23 |  |
| t11_catalog_search | both | 1 | pass | 49,710 | 116,892 | 4 | 0 | 16 |  |
| t11_catalog_search | baseline | 2 | pass | 88,180 | 257,507 | 11 | 0 | 30 |  |
| t11_catalog_search | note | 2 | pass | 122,908 | 280,553 | 7 | 0 | 20 |  |
| t11_catalog_search | gate | 2 | pass | 78,440 | 245,712 | 9 | 0 | 30 |  |
| t11_catalog_search | both | 2 | pass | 70,125 | 216,992 | 9 | 0 | 32 |  |
| t11_catalog_search | baseline | 3 | pass | 90,827 | 342,840 | 13 | 0 | 38 |  |
| t11_catalog_search | note | 3 | pass | 95,418 | 341,808 | 15 | 0 | 35 |  |
| t11_catalog_search | gate | 3 | pass | 126,587 | 281,656 | 8 | 0 | 34 |  |
| t11_catalog_search | both | 3 | pass | 139,823 | 346,987 | 10 | 0 | 27 |  |
| t11_catalog_search | baseline | 4 | pass | 127,381 | 262,509 | 8 | 0 | 22 |  |
| t11_catalog_search | note | 4 | pass | 125,039 | 262,258 | 8 | 0 | 24 |  |
| t11_catalog_search | gate | 4 | pass | 70,421 | 241,711 | 10 | 1 | 31 |  |
| t11_catalog_search | both | 4 | pass | 74,038 | 247,322 | 12 | 1 | 28 |  |
| t12_rename_items | baseline | 0 | pass | 57,068 | 122,176 | 13 | 0 | 22 |  |
| t12_rename_items | note | 0 | pass | 62,844 | 153,152 | 16 | 0 | 21 |  |
| t12_rename_items | gate | 0 | pass | 62,612 | 148,632 | 16 | 2 | 21 |  |
| t12_rename_items | both | 0 | pass | 55,251 | 123,498 | 12 | 1 | 26 |  |
| t12_rename_items | baseline | 1 | pass | 59,068 | 147,412 | 9 | 0 | 19 |  |
| t12_rename_items | note | 1 | pass | 57,559 | 169,216 | 8 | 0 | 19 |  |
| t12_rename_items | gate | 1 | pass | 78,194 | 253,645 | 15 | 2 | 34 |  |
| t12_rename_items | both | 1 | pass | 53,452 | 119,016 | 15 | 1 | 21 |  |
| t12_rename_items | baseline | 2 | pass | 60,180 | 165,781 | 12 | 0 | 22 |  |
| t12_rename_items | note | 2 | pass | 69,840 | 201,462 | 17 | 0 | 56 |  |
| t12_rename_items | gate | 2 | pass | 60,418 | 163,653 | 9 | 0 | 24 |  |
| t12_rename_items | both | 2 | pass | 64,935 | 173,308 | 13 | 1 | 23 |  |
| t12_rename_items | baseline | 3 | pass | 73,364 | 241,820 | 12 | 0 | 26 |  |
| t12_rename_items | note | 3 | pass | 74,803 | 252,665 | 15 | 0 | 25 |  |
| t12_rename_items | gate | 3 | pass | 52,326 | 119,326 | 12 | 2 | 20 |  |
| t12_rename_items | both | 3 | pass | 60,572 | 173,345 | 9 | 2 | 18 |  |
| t12_rename_items | baseline | 4 | pass | 60,336 | 143,944 | 17 | 0 | 21 |  |
| t12_rename_items | note | 4 | pass | 49,656 | 116,868 | 11 | 0 | 18 |  |
| t12_rename_items | gate | 4 | pass | 72,548 | 209,659 | 13 | 1 | 32 |  |
| t12_rename_items | both | 4 | pass | 60,812 | 169,810 | 8 | 1 | 20 |  |
| t1_discount | baseline | 0 | pass | 35,462 | 83,294 | 3 | 0 | 10 |  |
| t1_discount | note | 0 | pass | 29,004 | 62,427 | 2 | 0 | 16 |  |
| t1_discount | gate | 0 | pass | 38,834 | 106,774 | 3 | 1 | 19 |  |
| t1_discount | both | 0 | pass | 28,633 | 62,324 | 2 | 0 | 7 |  |
| t1_discount | baseline | 1 | pass | 32,416 | 61,401 | 2 | 0 | 9 |  |
| t1_discount | note | 1 | pass | 29,594 | 62,606 | 2 | 0 | 20 |  |
| t1_discount | gate | 1 | pass | 33,830 | 83,868 | 3 | 1 | 11 |  |
| t1_discount | both | 1 | pass | 29,467 | 61,098 | 2 | 0 | 7 |  |
| t1_discount | baseline | 2 | pass | 32,086 | 62,882 | 2 | 0 | 10 |  |
| t1_discount | note | 2 | pass | 28,497 | 62,267 | 2 | 0 | 7 |  |
| t1_discount | gate | 2 | pass | 38,465 | 107,575 | 3 | 1 | 20 |  |
| t1_discount | both | 2 | pass | 29,760 | 62,630 | 2 | 0 | 8 |  |
| t1_discount | baseline | 3 | pass | 36,505 | 84,328 | 3 | 0 | 12 |  |
| t1_discount | note | 3 | pass | 28,641 | 62,314 | 2 | 0 | 8 |  |
| t1_discount | gate | 3 | pass | 30,812 | 62,389 | 2 | 0 | 9 |  |
| t1_discount | both | 3 | pass | 28,814 | 62,383 | 2 | 0 | 14 |  |
| t1_discount | baseline | 4 | pass | 31,286 | 62,544 | 2 | 0 | 9 |  |
| t1_discount | note | 4 | pass | 30,209 | 61,345 | 2 | 0 | 7 |  |
| t1_discount | gate | 4 | pass | 31,988 | 62,952 | 3 | 1 | 19 |  |
| t1_discount | both | 4 | pass | 29,727 | 62,622 | 2 | 0 | 8 |  |
| t2_cart_quantity | baseline | 0 | pass | 47,425 | 136,392 | 7 | 0 | 17 |  |
| t2_cart_quantity | note | 0 | pass | 37,430 | 86,826 | 6 | 0 | 11 |  |
| t2_cart_quantity | gate | 0 | pass | 53,753 | 161,879 | 8 | 2 | 18 |  |
| t2_cart_quantity | both | 0 | pass | 37,927 | 87,031 | 6 | 0 | 12 |  |
| t2_cart_quantity | baseline | 1 | pass | 46,698 | 133,878 | 6 | 0 | 16 |  |
| t2_cart_quantity | note | 1 | pass | 50,451 | 159,108 | 8 | 0 | 15 |  |
| t2_cart_quantity | gate | 1 | pass | 50,291 | 157,492 | 8 | 2 | 19 |  |
| t2_cart_quantity | both | 1 | pass | 45,379 | 133,961 | 8 | 1 | 16 |  |
| t2_cart_quantity | baseline | 2 | pass | 49,318 | 157,734 | 7 | 0 | 31 |  |
| t2_cart_quantity | note | 2 | pass | 40,591 | 109,927 | 7 | 0 | 25 |  |
| t2_cart_quantity | gate | 2 | pass | 53,365 | 159,114 | 7 | 2 | 19 |  |
| t2_cart_quantity | both | 2 | pass | 47,068 | 136,666 | 8 | 1 | 16 |  |
| t2_cart_quantity | baseline | 3 | pass | 40,778 | 108,863 | 6 | 0 | 12 |  |
| t2_cart_quantity | note | 3 | pass | 45,608 | 134,489 | 7 | 0 | 14 |  |
| t2_cart_quantity | gate | 3 | pass | 43,046 | 111,001 | 7 | 1 | 12 |  |
| t2_cart_quantity | both | 3 | pass | 41,657 | 110,051 | 6 | 1 | 13 |  |
| t2_cart_quantity | baseline | 4 | pass | 58,576 | 187,683 | 8 | 0 | 36 |  |
| t2_cart_quantity | note | 4 | pass | 38,683 | 88,529 | 6 | 0 | 12 |  |
| t2_cart_quantity | gate | 4 | pass | 49,265 | 134,450 | 6 | 2 | 17 |  |
| t2_cart_quantity | both | 4 | pass | 50,488 | 158,498 | 8 | 2 | 18 |  |
| t3_sku_case | baseline | 0 | pass | 70,476 | 243,203 | 11 | 0 | 27 |  |
| t3_sku_case | note | 0 | pass | 96,363 | 124,267 | 2 | 0 | 17 |  |
| t3_sku_case | gate | 0 | pass | 52,832 | 158,526 | 7 | 4 | 19 |  |
| t3_sku_case | both | 0 | pass | 101,572 | 176,499 | 2 | 2 | 29 |  |
| t3_sku_case | baseline | 1 | pass | 110,412 | 231,290 | 4 | 0 | 15 |  |
| t3_sku_case | note | 1 | pass | 96,113 | 124,193 | 2 | 0 | 12 |  |
| t3_sku_case | gate | 1 | pass | 113,342 | 231,087 | 2 | 2 | 17 |  |
| t3_sku_case | both | 1 | pass | 100,960 | 176,361 | 2 | 1 | 15 |  |
| t3_sku_case | baseline | 2 | pass | 63,903 | 238,422 | 6 | 0 | 28 |  |
| t3_sku_case | note | 2 | pass | 59,922 | 162,239 | 5 | 0 | 15 |  |
| t3_sku_case | gate | 2 | pass | 53,213 | 158,474 | 8 | 5 | 18 |  |
| t3_sku_case | both | 2 | pass | 102,924 | 177,233 | 2 | 2 | 12 |  |
| t3_sku_case | baseline | 3 | pass | 66,900 | 223,132 | 9 | 0 | 23 |  |
| t3_sku_case | note | 3 | pass | 101,616 | 176,478 | 2 | 0 | 12 |  |
| t3_sku_case | gate | 3 | pass | 52,374 | 157,928 | 6 | 6 | 18 |  |
| t3_sku_case | both | 3 | pass | 103,281 | 177,333 | 2 | 2 | 12 |  |
| t3_sku_case | baseline | 4 | pass | 62,242 | 215,724 | 5 | 0 | 22 |  |
| t3_sku_case | note | 4 | pass | 96,142 | 124,158 | 2 | 0 | 24 |  |
| t3_sku_case | gate | 4 | pass | 105,091 | 177,332 | 2 | 2 | 13 |  |
| t3_sku_case | both | 4 | pass | 104,278 | 177,662 | 2 | 2 | 16 |  |
| t4_eu_tax | baseline | 0 | pass | 61,013 | 167,439 | 10 | 0 | 23 |  |
| t4_eu_tax | note | 0 | pass | 34,445 | 64,781 | 5 | 0 | 9 |  |
| t4_eu_tax | gate | 0 | pass | 57,043 | 163,375 | 12 | 2 | 21 |  |
| t4_eu_tax | both | 0 | pass | 33,715 | 64,644 | 5 | 0 | 16 |  |
| t4_eu_tax | baseline | 1 | pass | 57,075 | 186,236 | 8 | 0 | 21 |  |
| t4_eu_tax | note | 1 | pass | 33,534 | 64,588 | 5 | 0 | 10 |  |
| t4_eu_tax | gate | 1 | pass | 56,294 | 160,351 | 12 | 3 | 27 |  |
| t4_eu_tax | both | 1 | pass | 41,017 | 111,070 | 5 | 0 | 19 |  |
| t4_eu_tax | baseline | 2 | pass | 55,173 | 139,927 | 9 | 0 | 18 |  |
| t4_eu_tax | note | 2 | pass | 34,529 | 64,929 | 5 | 0 | 12 |  |
| t4_eu_tax | gate | 2 | pass | 66,298 | 215,147 | 10 | 2 | 24 |  |
| t4_eu_tax | both | 2 | pass | 38,368 | 87,703 | 4 | 0 | 28 |  |
| t4_eu_tax | baseline | 3 | pass | 44,162 | 90,059 | 6 | 0 | 15 |  |
| t4_eu_tax | note | 3 | pass | 33,438 | 64,536 | 5 | 0 | 9 |  |
| t4_eu_tax | gate | 3 | pass | 65,508 | 235,132 | 11 | 1 | 29 |  |
| t4_eu_tax | both | 3 | pass | 34,445 | 64,986 | 5 | 0 | 10 |  |
| t4_eu_tax | baseline | 4 | pass | 50,643 | 114,620 | 9 | 0 | 18 |  |
| t4_eu_tax | note | 4 | pass | 35,302 | 65,198 | 5 | 0 | 10 |  |
| t4_eu_tax | gate | 4 | pass | 57,475 | 185,047 | 7 | 3 | 21 |  |
| t4_eu_tax | both | 4 | pass | 33,607 | 64,599 | 5 | 0 | 9 |  |
| t5_out_of_stock | baseline | 0 | pass | 62,527 | 189,486 | 7 | 0 | 29 |  |
| t5_out_of_stock | note | 0 | pass | 36,381 | 65,050 | 5 | 0 | 10 |  |
| t5_out_of_stock | gate | 0 | pass | 79,787 | 268,151 | 9 | 2 | 30 |  |
| t5_out_of_stock | both | 0 | pass | 36,089 | 64,918 | 5 | 0 | 24 |  |
| t5_out_of_stock | baseline | 1 | pass | 49,530 | 113,581 | 5 | 0 | 18 |  |
| t5_out_of_stock | note | 1 | pass | 40,135 | 88,408 | 5 | 0 | 20 |  |
| t5_out_of_stock | gate | 1 | pass | 79,877 | 294,470 | 11 | 4 | 30 |  |
| t5_out_of_stock | both | 1 | pass | 39,206 | 88,037 | 5 | 0 | 12 |  |
| t5_out_of_stock | baseline | 2 | pass | 60,969 | 166,198 | 10 | 0 | 28 |  |
| t5_out_of_stock | note | 2 | pass | 40,917 | 88,655 | 5 | 0 | 18 |  |
| t5_out_of_stock | gate | 2 | pass | 64,231 | 189,460 | 10 | 2 | 29 |  |
| t5_out_of_stock | both | 2 | pass | 43,111 | 111,503 | 5 | 0 | 15 |  |
| t5_out_of_stock | baseline | 3 | pass | 50,294 | 136,401 | 6 | 0 | 23 |  |
| t5_out_of_stock | note | 3 | pass | 39,611 | 88,168 | 5 | 0 | 17 |  |
| t5_out_of_stock | gate | 3 | pass | 51,042 | 135,136 | 6 | 1 | 40 |  |
| t5_out_of_stock | both | 3 | pass | 39,900 | 88,284 | 5 | 0 | 13 |  |
| t5_out_of_stock | baseline | 4 | pass | 59,414 | 163,646 | 8 | 0 | 23 |  |
| t5_out_of_stock | note | 4 | pass | 45,460 | 112,231 | 5 | 0 | 15 |  |
| t5_out_of_stock | gate | 4 | pass | 50,323 | 134,446 | 7 | 2 | 17 |  |
| t5_out_of_stock | both | 4 | pass | 43,034 | 111,167 | 6 | 0 | 13 |  |
| t6_rename_format_money | baseline | 0 | pass | 65,069 | 167,861 | 19 | 0 | 23 |  |
| t6_rename_format_money | note | 0 | pass | 60,746 | 147,262 | 18 | 0 | 21 |  |
| t6_rename_format_money | gate | 0 | pass | 72,387 | 199,904 | 19 | 2 | 26 |  |
| t6_rename_format_money | both | 0 | pass | 65,982 | 168,721 | 19 | 3 | 24 |  |
| t6_rename_format_money | baseline | 1 | pass | 67,596 | 170,434 | 20 | 0 | 24 |  |
| t6_rename_format_money | note | 1 | pass | 58,233 | 146,037 | 18 | 0 | 20 |  |
| t6_rename_format_money | gate | 1 | pass | 59,794 | 146,110 | 18 | 2 | 33 |  |
| t6_rename_format_money | both | 1 | pass | 60,024 | 166,064 | 14 | 2 | 25 |  |
| t6_rename_format_money | baseline | 2 | pass | 67,430 | 168,995 | 19 | 0 | 22 |  |
| t6_rename_format_money | note | 2 | pass | 59,056 | 146,620 | 18 | 0 | 19 |  |
| t6_rename_format_money | gate | 2 | pass | 60,332 | 142,957 | 18 | 2 | 24 |  |
| t6_rename_format_money | both | 2 | pass | 58,414 | 146,122 | 18 | 2 | 26 |  |
| t6_rename_format_money | baseline | 3 | pass | 73,730 | 204,667 | 19 | 0 | 27 |  |
| t6_rename_format_money | note | 3 | pass | 63,423 | 172,522 | 18 | 0 | 22 |  |
| t6_rename_format_money | gate | 3 | pass | 63,745 | 167,398 | 18 | 1 | 21 |  |
| t6_rename_format_money | both | 3 | pass | 61,899 | 169,224 | 19 | 3 | 21 |  |
| t6_rename_format_money | baseline | 4 | pass | 59,685 | 142,282 | 18 | 0 | 20 |  |
| t6_rename_format_money | note | 4 | pass | 58,637 | 146,166 | 18 | 0 | 20 |  |
| t6_rename_format_money | gate | 4 | pass | 58,689 | 145,440 | 18 | 2 | 33 |  |
| t6_rename_format_money | both | 4 | pass | 57,660 | 145,733 | 18 | 2 | 20 |  |
| t7_slugify | baseline | 0 | pass | 37,774 | 105,971 | 4 | 0 | 12 |  |
| t7_slugify | note | 0 | pass | 31,658 | 63,192 | 2 | 0 | 9 |  |
| t7_slugify | gate | 0 | pass | 38,835 | 86,462 | 5 | 3 | 12 |  |
| t7_slugify | both | 0 | pass | 34,163 | 85,084 | 2 | 1 | 11 |  |
| t7_slugify | baseline | 1 | pass | 34,402 | 84,033 | 3 | 0 | 10 |  |
| t7_slugify | note | 1 | pass | 35,085 | 85,580 | 2 | 0 | 11 |  |
| t7_slugify | gate | 1 | pass | 39,222 | 107,024 | 4 | 3 | 12 |  |
| t7_slugify | both | 1 | pass | 29,877 | 62,698 | 2 | 0 | 12 |  |
| t7_slugify | baseline | 2 | pass | 34,991 | 84,340 | 4 | 0 | 20 |  |
| t7_slugify | note | 2 | pass | 29,079 | 62,467 | 2 | 0 | 6 |  |
| t7_slugify | gate | 2 | pass | 36,660 | 85,010 | 3 | 2 | 11 |  |
| t7_slugify | both | 2 | pass | 31,521 | 63,144 | 2 | 0 | 12 |  |
| t7_slugify | baseline | 3 | pass | 37,535 | 104,407 | 4 | 0 | 12 |  |
| t7_slugify | note | 3 | pass | 29,633 | 62,563 | 2 | 0 | 7 |  |
| t7_slugify | gate | 3 | pass | 33,603 | 61,927 | 3 | 1 | 9 |  |
| t7_slugify | both | 3 | pass | 29,090 | 62,493 | 2 | 0 | 8 |  |
| t7_slugify | baseline | 4 | pass | 32,369 | 63,084 | 3 | 0 | 10 |  |
| t7_slugify | note | 4 | pass | 35,547 | 84,314 | 2 | 0 | 11 |  |
| t7_slugify | gate | 4 | pass | 38,157 | 86,285 | 3 | 1 | 18 |  |
| t7_slugify | both | 4 | pass | 29,202 | 62,484 | 2 | 0 | 8 |  |
| t8_report_count | baseline | 0 | pass | 51,461 | 138,164 | 6 | 0 | 20 |  |
| t8_report_count | note | 0 | pass | 33,798 | 64,624 | 4 | 0 | 9 |  |
| t8_report_count | gate | 0 | pass | 59,161 | 208,025 | 7 | 2 | 22 |  |
| t8_report_count | both | 0 | pass | 33,020 | 64,484 | 4 | 0 | 9 |  |
| t8_report_count | baseline | 1 | pass | 55,504 | 162,259 | 6 | 0 | 29 |  |
| t8_report_count | note | 1 | pass | 34,471 | 65,976 | 4 | 0 | 13 |  |
| t8_report_count | gate | 1 | pass | 49,394 | 134,881 | 6 | 3 | 24 |  |
| t8_report_count | both | 1 | pass | 34,616 | 63,389 | 4 | 0 | 12 |  |
| t8_report_count | baseline | 2 | pass | 42,882 | 110,376 | 6 | 0 | 15 |  |
| t8_report_count | note | 2 | pass | 33,962 | 64,659 | 4 | 0 | 9 |  |
| t8_report_count | gate | 2 | pass | 43,900 | 110,564 | 5 | 2 | 15 |  |
| t8_report_count | both | 2 | pass | 33,546 | 64,634 | 4 | 0 | 15 |  |
| t8_report_count | baseline | 3 | pass | 47,254 | 135,119 | 5 | 0 | 16 |  |
| t8_report_count | note | 3 | pass | 37,097 | 87,663 | 4 | 0 | 11 |  |
| t8_report_count | gate | 3 | pass | 47,197 | 134,373 | 5 | 2 | 33 |  |
| t8_report_count | both | 3 | pass | 34,488 | 64,916 | 4 | 0 | 9 |  |
| t8_report_count | baseline | 4 | pass | 38,656 | 87,624 | 5 | 0 | 15 |  |
| t8_report_count | note | 4 | pass | 33,897 | 64,650 | 4 | 0 | 9 |  |
| t8_report_count | gate | 4 | pass | 51,790 | 137,359 | 8 | 2 | 17 |  |
| t8_report_count | both | 4 | pass | 33,577 | 64,633 | 4 | 0 | 8 |  |
| t9_free_delivery | baseline | 0 | pass | 46,539 | 136,075 | 8 | 0 | 19 |  |
| t9_free_delivery | note | 0 | pass | 40,482 | 109,234 | 7 | 0 | 12 |  |
| t9_free_delivery | gate | 0 | pass | 40,668 | 109,079 | 7 | 2 | 13 |  |
| t9_free_delivery | both | 0 | pass | 39,060 | 108,322 | 3 | 1 | 17 |  |
| t9_free_delivery | baseline | 1 | pass | 37,304 | 86,085 | 5 | 0 | 12 |  |
| t9_free_delivery | note | 1 | pass | 41,847 | 109,331 | 5 | 0 | 19 |  |
| t9_free_delivery | gate | 1 | pass | 41,166 | 109,519 | 7 | 2 | 13 |  |
| t9_free_delivery | both | 1 | pass | 42,288 | 109,118 | 6 | 1 | 12 |  |
| t9_free_delivery | baseline | 2 | pass | 37,850 | 86,914 | 7 | 0 | 11 |  |
| t9_free_delivery | note | 2 | pass | 40,075 | 109,135 | 7 | 0 | 12 |  |
| t9_free_delivery | gate | 2 | pass | 37,618 | 86,293 | 5 | 0 | 12 |  |
| t9_free_delivery | both | 2 | pass | 40,386 | 109,373 | 7 | 2 | 16 |  |
| t9_free_delivery | baseline | 3 | pass | 40,717 | 109,080 | 7 | 0 | 13 |  |
| t9_free_delivery | note | 3 | pass | 39,661 | 108,305 | 6 | 0 | 13 |  |
| t9_free_delivery | gate | 3 | pass | 48,075 | 154,020 | 8 | 1 | 18 |  |
| t9_free_delivery | both | 3 | pass | 40,713 | 110,063 | 7 | 1 | 14 |  |
| t9_free_delivery | baseline | 4 | pass | 41,004 | 109,075 | 7 | 0 | 13 |  |
| t9_free_delivery | note | 4 | pass | 46,242 | 135,663 | 8 | 0 | 14 |  |
| t9_free_delivery | gate | 4 | pass | 40,691 | 108,686 | 7 | 2 | 18 |  |
| t9_free_delivery | both | 4 | pass | 45,487 | 135,333 | 8 | 3 | 25 |  |

## Caveats

- The baseline arm still runs the hooks in observe mode, so it measures the effect of BudgetPilot's interventions, not of installing it.
- One model and one set of synthetic repositories. Results on real repositories or other models can differ.
- Headless runs with `BP_HITL=0`: the human-in-the-loop recovery path is not exercised.
- Hook latency is PreToolUse only: the other hooks do not record their own timing.
- Billing units and cost are API-equivalent weights, not what a plan is charged.
- Repeats of one task are not independent; read the per-task table for the spread.
- A difference smaller than the interval cannot be told from zero: an interval that includes zero means no detectable effect, not no effect.
- Held-out tasks were not used to choose or adjust anything.
