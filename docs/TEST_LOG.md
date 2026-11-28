# Test log

Written by `python -m budgetpilot.bench.testlog build`; do not edit by hand. Each checkpoint folder holds the raw record and an HTML report.

## Checkpoints

| # | Folder | Time (UTC) | Commit | Result | Exit |
|---|---|---|---|---|---|
| 1 | `001_baseline` | 2026-11-27T13:22:47Z | 44e91f6 + changes | 640 passed, 1 failed, 0 errors, 4 skipped (of 645) | 1 |
| 2 | `002_task-1-switches` | 2026-11-27T13:27:16Z | 44e91f6 + changes | 664 passed, 1 failed, 0 errors, 4 skipped (of 669) | 1 |
| 3 | `003_task-2-arm-environments` | 2026-11-27T13:30:56Z | 44e91f6 + changes | 677 passed, 1 failed, 0 errors, 4 skipped (of 682) | 1 |
| 4 | `004_task-3-analysis` | 2026-11-27T13:35:59Z | 44e91f6 + changes | 695 passed, 1 failed, 0 errors, 4 skipped (of 700) | 1 |
| 5 | `005_task-4-ablation-runner` | 2026-11-27T13:40:55Z | 44e91f6 + changes | 706 passed, 1 failed, 0 errors, 4 skipped (of 711) | 1 |
| 6 | `006_task-5-report-and-command` | 2026-11-27T13:52:41Z | 44e91f6 + changes | 715 passed, 1 failed, 0 errors, 4 skipped (of 720) | 1 |
| 7 | `007_task-6-harder-tasks` | 2026-11-27T13:59:07Z | 44e91f6 + changes | 724 passed, 1 failed, 0 errors, 4 skipped (of 729) | 1 |
| 8 | `008_task-9-pdf-generator` | 2026-11-27T14:05:53Z | 44e91f6 + changes | 733 passed, 1 failed, 0 errors, 4 skipped (of 738) | 1 |
| 9 | `009_task-7-isolation-fix` | 2026-11-27T16:39:40Z | 44e91f6 + changes | 740 passed, 1 failed, 0 errors, 4 skipped (of 745) | 1 |
| 10 | `010_task-7-hooks-check` | 2026-11-27T17:19:17Z | 44e91f6 + changes | 742 passed, 1 failed, 0 errors, 4 skipped (of 747) | 1 |
| 11 | `011_api-outage-fix` | 2026-11-28T06:34:01Z | 44e91f6 + changes | 746 passed, 1 failed, 0 errors, 4 skipped (of 751) | 1 |
| 12 | `012_final` | 2026-11-28T06:37:46Z | 44e91f6 + changes | 746 passed, 1 failed, 0 errors, 4 skipped (of 751) | 1 |
| 13 | `013_task-9-pdf` | 2026-11-28T06:40:04Z | 44e91f6 + changes | 747 passed, 1 failed, 0 errors, 4 skipped (of 752) | 1 |

## Experiments

- `ablation_20261127_225302`: valid, 60 blocks
- `ablation_pilot_20261127_212933`: INVALID, 24 blocks
- `ablation_pilot_20261127_221750`: valid, 24 blocks
- `ablation_pilot_solvability_20261127_212202`: single-arm run, no analysis
