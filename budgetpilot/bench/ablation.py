"""
Ablation study of BudgetPilot: scope note x governance gate, four arms.

    baseline  observe mode: hooks measure, nothing acts, no note
    note      the note only (BP_GATE=0)
    gate      the gate only (BP_NOTE=0)
    both      enforce mode: note and gate

This module holds the analysis (contrasts against baseline, the interaction, a pass-rate guard,
held-out reporting) and the manipulation checks that decide whether an experiment is valid.
Sessions are run by `ab.run_one`; the arm environments are `ab.ARM_ENV`.
"""

import functools
import hashlib
import json
import platform
import random
import shutil
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from budgetpilot.bench import ab, testlog
from budgetpilot.bench.analysis import bootstrap_ci

ABLATION_ARMS = ("baseline", "note", "gate", "both")
BASELINE = "baseline"
TREATMENTS = ("note", "gate", "both")
SCOPES = ("main", "held_out", "all")
N_RESAMPLES = 5000
SEED = 0


# ------------------------------------------------------------------ helpers
def _usable(run: Dict[str, Any]) -> bool:
    return run.get("billing_units") is not None and not run.get("error")


def _mean(values: List[float]) -> Optional[float]:
    return sum(values) / len(values) if values else None


def _pct(fraction: Optional[float]) -> Optional[float]:
    return None if fraction is None else round(100 * fraction, 1) + 0.0


def _group(runs: List[Dict[str, Any]]) -> Dict[str, Dict[str, Dict[str, Any]]]:
    """pair_id -> {arm: run}. A repeated (block, arm) keeps the last run."""
    grouped: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for run in runs:
        grouped.setdefault(run["pair_id"], {})[run["arm"]] = run
    return grouped


def _complete(by_arm: Dict[str, Dict[str, Any]]) -> bool:
    return all(arm in by_arm and _usable(by_arm[arm]) for arm in ABLATION_ARMS) and \
        by_arm[BASELINE]["billing_units"] > 0


def _change(block: Dict[str, Dict[str, Any]], arm: str) -> float:
    base = block[BASELINE]["billing_units"]
    return (block[arm]["billing_units"] - base) / base


def _interaction(block: Dict[str, Dict[str, Any]]) -> float:
    """(both - note - gate + baseline) / baseline: zero when the two components simply add up."""
    units = {arm: block[arm]["billing_units"] for arm in ABLATION_ARMS}
    return (units["both"] - units["note"] - units["gate"] + units["baseline"]) / units["baseline"]


def _interval(values: List[float]) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    if not values:
        return None, None, None
    return bootstrap_ci(values, n_resamples=N_RESAMPLES, seed=SEED)


def _contrast_verdict(treatment: str, n: int, low: Optional[float], high: Optional[float],
                      passed_arm: int, passed_base: int) -> str:
    if n < 2:
        return "inconclusive: fewer than two complete blocks"
    if passed_arm < passed_base:
        return f"not a saving: the pass rate is lower with {treatment} than at baseline"
    if high < 0:
        return "saving: the whole 95% interval is below zero and the pass rate did not drop"
    if low > 0:
        return f"no saving: {treatment} increased cost (the whole 95% interval is above zero)"
    return "inconclusive: the 95% interval includes zero"


def _interaction_verdict(n: int, low: Optional[float], high: Optional[float]) -> str:
    if n < 2:
        return "inconclusive: fewer than two complete blocks"
    if low > 0:
        return "sub-additive: combined saving is smaller than the sum"
    if high < 0:
        return "super-additive: combined saving is larger than the sum"
    return "no evidence of interaction: the 95% interval includes zero"


# ------------------------------------------------------------------ analysis
def _arm_stats(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    measured = [r for r in rows if _usable(r)]
    hooks = [r.get("hooks") or {} for r in rows]
    measured_hooks = [r.get("hooks") or {} for r in measured]

    def mean_of(values: List[Any], digits: int) -> Optional[float]:
        m = _mean([v for v in values if v is not None])
        return None if m is None else round(m, digits)

    gate: Dict[str, int] = {}
    for h in hooks:
        for key, count in (h.get("gate") or {}).items():
            gate[key] = gate.get(key, 0) + count
    return {
        "runs": len(rows), "passed": sum(1 for r in rows if r.get("passed")),
        "errors": sum(1 for r in rows if r.get("error")),
        "mean_billing_units": mean_of([r["billing_units"] for r in measured], 1),
        "mean_total_tokens": mean_of([sum(r.get(k) or 0 for k in ("in_tok", "cache_w", "cache_r", "out_tok"))
                                      for r in measured], 1),
        "mean_cost_usd": mean_of([r.get("ref_usd") for r in measured], 6),
        "mean_turns": mean_of([r.get("turns") for r in measured], 1),
        # from the transcript when present (hooks can double or drop their own logs); older results fall back to hooks
        "mean_tool_calls": mean_of([r["tool_calls_attempted"] if r.get("tool_calls_attempted") is not None
                                    else (r.get("hooks") or {}).get("tool_calls") for r in measured], 1),
        "mean_hook_latency_ms": mean_of([h.get("hook_latency_ms") for h in measured_hooks], 1),
        "mean_note_tokens_est": mean_of([h.get("note_tokens_est") for h in measured_hooks], 1),
        "gate": gate,
        "acting_events": sum(h.get("acting_events") or 0 for h in hooks),
        "tokens_avoided_est": sum(h.get("avoided_tokens_est") or 0 for h in hooks),
        "tasks_over_budget": sum(1 for h in hooks if h.get("ctx_over_budget") or h.get("out_over_budget")),
        "savings_total_tokens_pct": None,
    }


def analyse_ablation(runs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Arm statistics, contrasts against baseline, the interaction and a per-task view.

    A block is one (task, repeat): the four arms ran on the same task. Contrasts use only complete blocks
    (all four arms measured, no error, baseline units above zero). Arm statistics cover every run of the arm.
    """
    grouped = _group(runs)
    complete = {pid: b for pid, b in grouped.items() if _complete(b)}
    held = {pid: any(r.get("held_out") for r in b.values()) for pid, b in grouped.items()}
    in_scope = {
        "main": [b for pid, b in complete.items() if not held[pid]],
        "held_out": [b for pid, b in complete.items() if held[pid]],
        "all": list(complete.values()),
    }

    arms = {arm: _arm_stats([r for r in runs if r["arm"] == arm]) for arm in ABLATION_ARMS}
    base_total = arms[BASELINE]["mean_total_tokens"]
    for arm, stats in arms.items():
        total = stats["mean_total_tokens"]
        if base_total and total is not None:
            stats["savings_total_tokens_pct"] = 0.0 if arm == BASELINE else round(
                100 * (total - base_total) / base_total, 1)

    contrasts: Dict[str, Dict[str, Any]] = {}
    for arm in TREATMENTS:
        contrasts[arm] = {}
        for scope, blocks in in_scope.items():
            mean, low, high = _interval([_change(b, arm) for b in blocks])
            contrasts[arm][scope] = {
                "blocks": len(blocks), "mean_change_pct": _pct(mean), "ci_low_pct": _pct(low),
                "ci_high_pct": _pct(high),
                "verdict": _contrast_verdict(arm, len(blocks), low, high,
                                             sum(1 for b in blocks if b[arm]["passed"]),
                                             sum(1 for b in blocks if b[BASELINE]["passed"])),
            }
    interaction: Dict[str, Any] = {}
    for scope, blocks in in_scope.items():
        mean, low, high = _interval([_interaction(b) for b in blocks])
        interaction[scope] = {"blocks": len(blocks), "mean_pct": _pct(mean), "ci_low_pct": _pct(low),
                              "ci_high_pct": _pct(high), "verdict": _interaction_verdict(len(blocks), low, high)}

    per_task: Dict[str, Any] = {}
    for task in sorted({r["task_id"] for r in runs}):
        rows = [r for r in runs if r["task_id"] == task]
        blocks = [b for pid, b in complete.items() if b[BASELINE]["task_id"] == task]
        per_task[task] = {
            "held_out": any(r.get("held_out") for r in rows), "blocks": len(blocks),
            "arms": {arm: {"runs": len([r for r in rows if r["arm"] == arm]),
                           "passed": sum(1 for r in rows if r["arm"] == arm and r.get("passed")),
                           "mean_billing_units": _mean([r["billing_units"] for r in rows
                                                        if r["arm"] == arm and _usable(r)])}
                     for arm in ABLATION_ARMS},
            "change_pct": {arm: _pct(_mean([_change(b, arm) for b in blocks])) for arm in TREATMENTS},
        }
    return {
        "baseline": BASELINE, "blocks": len(complete), "blocks_dropped": len(grouped) - len(complete),
        "scope_blocks": {scope: len(blocks) for scope, blocks in in_scope.items()},
        "arms": arms, "contrasts": contrasts, "interaction": interaction, "per_task": per_task,
    }


# ------------------------------------------------------------------ manipulation checks
def _label(run: Dict[str, Any]) -> str:
    return f"{run['task_id']}:{run['repeat']}:{run['arm']}"


def _check(name: str, offenders: List[str], checked: int, what: str) -> Dict[str, Any]:
    if not offenders:
        return {"name": name, "ok": True, "detail": f"{what}: {checked} runs checked"}
    shown = ", ".join(offenders[:5]) + (f" (+{len(offenders) - 5} more)" if len(offenders) > 5 else "")
    return {"name": name, "ok": False, "detail": f"{what}: {len(offenders)} of {checked} runs fail: {shown}"}


def manipulation_checks(runs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Did each arm really run as designed? An experiment where any check fails is not valid."""
    def values(arms: Tuple[str, ...], key: str) -> List[Tuple[Dict[str, Any], Any]]:
        out = []
        for run in runs:
            hooks = run.get("hooks")
            if run["arm"] in arms and hooks is not None and key in hooks:
                out.append((run, hooks[key]))
        return out

    checks = []
    pairs = values(("baseline", "gate"), "note_tokens_est")
    checks.append(_check("note_off_in_baseline_and_gate", [_label(r) for r, v in pairs if v != 0], len(pairs),
                         "no note tokens where the note is off"))
    pairs = values(("note", "both"), "note_tokens_est")
    checks.append(_check("note_on_in_note_and_both", [_label(r) for r, v in pairs if not v > 0], len(pairs),
                         "note tokens present where the note is on"))
    quiet = [r for r in runs if r["arm"] in ("baseline", "note") and r.get("hooks") is not None]
    offenders = [_label(r) for r in quiet
                 if (r["hooks"].get("acting_events") or 0) != 0 or (r["hooks"].get("trimmed_tokens_est") or 0) != 0]
    checks.append(_check("gate_inactive_in_baseline_and_note", offenders, len(quiet),
                         "no acting gate events or trimming where the gate is off"))
    with_hooks = [r for r in runs if r.get("hooks") is not None]
    checks.append(_check("no_hook_errors", [_label(r) for r in with_hooks if r["hooks"].get("hook_errors")],
                         len(with_hooks), "no hook errors logged"))
    fires = [r for r in runs if (r.get("hooks") or {}).get("gate_events_total") is not None
             and r.get("tool_calls_attempted") is not None]
    checks.append(_check("hooks_fire_once", [_label(r) for r in fires if r["hooks"]["gate_events_total"]
                                             != r["tool_calls_attempted"] - (r.get("tool_calls_rejected") or 0)],
                         len(fires), "one gate event per tool call that reached the hooks (no hook fired twice or "
                         "went missing; calls Claude Code rejects as invalid never reach them)"))
    discrepancies = [(r, max((abs(v) for v in (r.get("usage_discrepancy") or {}).values()), default=0))
                     for r in runs]
    checks.append(_check("usage_matches_transcript", [_label(r) for r, d in discrepancies if d != 0],
                         len(discrepancies), "transcript totals equal Claude Code's reported usage"))
    grouped = _group(runs)
    dropped = [pid for pid, b in grouped.items() if not _complete(b)]
    checks.append({"name": "blocks_complete", "ok": not dropped,
                   "detail": f"{len(dropped)} block(s) incomplete or with an errored run" if dropped
                   else f"all {len(grouped)} blocks complete"})
    counts = {arm: sum(1 for r in runs if r["arm"] == arm) for arm in ABLATION_ARMS}
    checks.append({"name": "equal_arm_runs", "ok": len(set(counts.values())) == 1,
                   "detail": "runs per arm: " + ", ".join(f"{a} {n}" for a, n in counts.items())})
    return checks


def experiment_valid(checks: List[Dict[str, Any]]) -> bool:
    return all(c["ok"] for c in checks)


# ------------------------------------------------------------------ running
def build_plan(tasks: List[Dict[str, Any]], repeats: int, arms: List[str],
               seed: int) -> List[Tuple[Dict[str, Any], int, str]]:
    """Blocks of one (task, repeat) each, in seeded random order; the arms of a block back to back, also shuffled."""
    rng = random.Random(seed)
    blocks = [(task, repeat) for task in tasks for repeat in range(repeats)]
    rng.shuffle(blocks)
    plan = []
    for task, repeat in blocks:
        order = list(arms)
        rng.shuffle(order)
        plan += [(task, repeat, arm) for arm in order]
    return plan


def _sha256(path: Path) -> str:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return "unknown"


def _provenance(claude: str, tasks_path: Path) -> Dict[str, Any]:
    root = ab.REPO_ROOT
    ignored = tuple(testlog.DIRTY_IGNORE) + ("docs/results", "bench_results")
    status = testlog._git(root, "status", "--porcelain", "--", ".", *[f":(exclude){p}" for p in ignored])
    return {"git_commit": testlog._git(root, "rev-parse", "HEAD") or "unknown", "git_dirty": bool(status),
            "task_file_sha256": _sha256(tasks_path), "claude_version": ab._claude_version(claude),
            "allowed_tools": ab.ALLOWED_TOOLS, "python": platform.python_version()}


def _append(path: Path, entry: Dict[str, Any]) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")
        handle.flush()


def _read_record(path: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    header: Dict[str, Any] = {}
    runs: List[Dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        if entry.get("type") == "header":
            header = entry
        elif entry.get("type") == "run":
            runs.append(entry["run"])
    return header, runs


def _run_key(run: Dict[str, Any]) -> str:
    return f"{run['task_id']}:{run['arm']}:{run['repeat']}"


def _read_voided(path: Path) -> List[Dict[str, Any]]:
    side = path.with_name(path.name[:-len(".runs.jsonl")] + ".voided.jsonl")
    if not side.exists():
        return []
    return [json.loads(line) for line in side.read_text(encoding="utf-8").splitlines() if line.strip()]


def void_runs(path: Path, keys: List[str], reason: str) -> List[str]:
    """Take runs (`task:arm:repeat`) out of a `.runs.jsonl` so a resume does them again.

    Nothing is deleted: each run moves to `<experiment>.voided.jsonl` with the reason, and its saved session
    folder moves to `<experiment>_voided/`. Use it for runs the experiment itself did not cause, such as a
    network outage, and say why in `reason`.
    """
    path = Path(path)
    header, runs = _read_record(path)
    missing = [k for k in keys if k not in {_run_key(r) for r in runs}]
    if missing:
        raise ValueError(f"no such run in {path.name}: {missing}")
    experiment = path.name[:-len(".runs.jsonl")]
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S")
    keep = [r for r in runs if _run_key(r) not in keys]
    for run in runs:
        if _run_key(run) in keys:
            _append(path.with_name(f"{experiment}.voided.jsonl"), {"reason": reason, "voided_at": stamp, "run": run})
            source = path.parent / f"{experiment}_runs" / f"{run['task_id']}_{run['arm']}_{run['repeat']}"
            if source.is_dir():
                target = path.parent / f"{experiment}_voided" / source.name
                target.parent.mkdir(exist_ok=True)
                shutil.move(str(source), str(target))
    path.write_text("".join(json.dumps(e) + "\n" for e in [header] + [{"type": "run", "run": r} for r in keep]),
                    encoding="utf-8")
    return list(keys)


def run_ablation(tasks: List[Dict[str, Any]], claude: str, repeats: int, model: str = "haiku",
                 arms: Optional[List[str]] = None, fixture: Optional[Path] = None, seed: int = 0, timeout: int = 600,
                 out_dir: Path = Path("bench_results"), resume: Optional[Path] = None,
                 out: Callable[[str], None] = print, runner: Optional[Callable[..., Dict[str, Any]]] = None,
                 tasks_path: Optional[Path] = None) -> Dict[str, Any]:
    """Run the ablation. Every finished run is appended to `<out_dir>/<experiment>.runs.jsonl` at once.

    `resume` is a `.runs.jsonl` from an interrupted run of the same settings; runs already recorded are kept
    and skipped. With fewer than the four arms (a solvability check) no analysis is made.
    """
    arms = list(arms or ABLATION_ARMS)
    bad = [a for a in arms if a not in ABLATION_ARMS]
    if bad:
        raise ValueError(f"unknown arm(s) {bad}; the ablation arms are {list(ABLATION_ARMS)}")
    fixture = Path(fixture) if fixture else ab.DEFAULT_FIXTURE
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tasks_path = Path(tasks_path) if tasks_path else ab.DEFAULT_TASKS
    settings = {"seed": seed, "model": model, "arms": arms, "repeats": repeats,
                "task_ids": [t["id"] for t in tasks], "task_file_sha256": _sha256(tasks_path)}

    finished: List[Dict[str, Any]] = []
    if resume:
        path = Path(resume)
        if not path.name.endswith(".runs.jsonl"):
            raise ValueError(f"cannot resume from {path.name}: expected a .runs.jsonl record")
        experiment = path.name[:-len(".runs.jsonl")]
        header, finished = _read_record(path)
        for field, value in settings.items():
            if header.get(field) != value:
                raise ValueError(f"cannot resume: {field} differs (recorded {header.get(field)!r}, now {value!r})")
    else:
        base = time.strftime("ablation_%Y%m%d_%H%M%S")
        experiment, n = base, 1
        while (out_dir / f"{experiment}.runs.jsonl").exists():
            n += 1
            experiment = f"{base}_{n}"
        path = out_dir / f"{experiment}.runs.jsonl"
        _append(path, {"type": "header", "experiment": experiment, **settings})

    runner = runner or functools.partial(ab.run_one, keep_dir=out_dir / f"{experiment}_runs")
    done_keys = {(r["task_id"], r["repeat"], r["arm"]) for r in finished}
    plan = build_plan(tasks, repeats, arms, seed)
    todo = [(t, rep, arm) for t, rep, arm in plan if (t["id"], rep, arm) not in done_keys]
    runs = list(finished)
    out(f"{experiment}: {len(todo)} runs to do of {len(plan)} ({len(tasks)} tasks x {repeats} repeats x "
        f"{len(arms)} arms), model {model}" + (f", {len(finished)} already recorded" if finished else ""))
    for index, (task, repeat, arm) in enumerate(todo, start=1):
        run = runner(claude, task, arm, repeat, fixture, model, timeout)
        run["pair_id"] = f"{experiment}:{task['id']}:{repeat}"
        run["run_id"] = f"{run['pair_id']}:{arm}"
        _append(path, {"type": "run", "run": run})
        runs.append(run)
        status = "error: " + str(run["error"])[:60] if run.get("error") else ("pass" if run.get("passed") else "FAIL")
        out(f"  [{len(finished) + index}/{len(plan)}] {task['id']:<24} {arm:<8} rep {repeat}  {status:<6} "
            f"{run.get('billing_units') or 0:>10,.0f} units  {run.get('turns') or 0:>3} turns  "
            f"{run.get('wall_s') or 0:.0f}s")

    result: Dict[str, Any] = {
        "experiment": experiment, "model": model, "repeats": repeats, "arms": arms, "seed": seed,
        "tasks": [{k: v for k, v in t.items() if not k.startswith("_")} for t in tasks],
        "provenance": _provenance(claude, tasks_path), "runs": runs,
        "scope_limits": ab._scope_limits(), "billing": ab.run_billing(),
    }
    voided = _read_voided(path)
    if voided:
        result["voided"] = voided
    if set(arms) == set(ABLATION_ARMS):
        result["analysis"] = analyse_ablation(runs)
        result["checks"] = manipulation_checks(runs)
        result["valid"] = experiment_valid(result["checks"])
    return result


# ------------------------------------------------------------------ report
ARM_LABEL = {"baseline": "A: baseline", "note": "B: note", "gate": "C: gate", "both": "D: both"}
CONTRAST_LABEL = {"note": "Scope note alone (B)", "gate": "Governance gate alone (C)", "both": "Note and gate together (D)"}


def _pc(value: Optional[float]) -> str:
    return "–" if value is None else f"{value:+.1f}%"


def _interval_text(row: Dict[str, Any], mean_key: str) -> str:
    if row[mean_key] is None:
        return "no complete blocks"
    return f"{_pc(row[mean_key])} (95% interval {_pc(row['ci_low_pct'])} to {_pc(row['ci_high_pct'])})"


def _cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _contrast_table(a: Dict[str, Any], scope: str) -> List[str]:
    lines = ["| Comparison with baseline | Blocks | Change in billing units | 95% interval | Verdict |",
             "|---|---|---|---|---|"]
    for arm in TREATMENTS:
        row = a["contrasts"][arm][scope]
        lines.append(f"| {CONTRAST_LABEL[arm]} | {row['blocks']} | {_pc(row['mean_change_pct'])} | "
                     f"{_pc(row['ci_low_pct'])} to {_pc(row['ci_high_pct'])} | {row['verdict']} |"
                     if row["mean_change_pct"] is not None else
                     f"| {CONTRAST_LABEL[arm]} | {row['blocks']} | – | – | {row['verdict']} |")
    row = a["interaction"][scope]
    lines.append(f"| Interaction (D − B − C + A) | {row['blocks']} | {_pc(row['mean_pct'])} | "
                 f"{_pc(row['ci_low_pct'])} to {_pc(row['ci_high_pct'])} | {row['verdict']} |"
                 if row["mean_pct"] is not None else f"| Interaction (D − B − C + A) | {row['blocks']} | – | – | "
                 f"{row['verdict']} |")
    return lines


def _run_tokens(run: Dict[str, Any]) -> int:
    return sum(run.get(k) or 0 for k in ("in_tok", "cache_w", "cache_r", "out_tok"))


def render_ablation(result: Dict[str, Any]) -> str:
    """The ablation report as Markdown. Numbers come only from the recorded runs; nothing is invented."""
    if "analysis" not in result:
        raise ValueError("no analysis in this result: an ablation report needs all four arms")
    a, policy = result["analysis"], ab.ab_policy(result)
    arms_stats, checks = a["arms"], result.get("checks", [])
    prov = result.get("provenance") or {}
    lines: List[str] = []
    if result.get("annotation"):
        lines += [f"> **Note:** {result['annotation']}", ""]
    failed = [c["name"] for c in checks if not c["ok"]]
    if not result.get("valid", True):
        lines += [f"> **INVALID experiment: manipulation checks failed ({', '.join(failed)}). "
                  "Do not interpret the results below.**", ""]
    lines += [
        "# BudgetPilot ablation study: scope note x governance gate", "",
        f"Experiment `{result['experiment']}`. Written by `bp ab ablate`; do not edit by hand. "
        f"Raw data: `docs/results/{result['experiment']}.json` (when archived) or `bench_results/`.", "",
        "## Result", "",
        f"Main tasks only: {a['scope_blocks']['main']} complete blocks (one block = one task and repeat, run in all "
        f"four arms). Held-out tasks are reported in their own section.", "",
    ]
    lines += _contrast_table(a, "main")
    lines += ["", "A negative change means fewer billing units than baseline. A saving only counts if the pass rate "
              "did not drop. The interaction is zero when the two components simply add up; above zero the combined "
              "saving is smaller than the sum, below zero it is larger.", "", "## Arms", "",
              "| Arm | Total tokens | Savings vs baseline |", "|---|---|---|"]
    for arm in ABLATION_ARMS:
        saving = arms_stats[arm]["savings_total_tokens_pct"]
        lines.append(f"| {ARM_LABEL[arm]} | {ab._n(arms_stats[arm]['mean_total_tokens'])} | "
                     f"{'–' if saving is None else ('0.0%' if arm == BASELINE else f'{saving:+.1f}%')} |")
    lines += ["", "Total tokens are the mean per run of input + cache writes + cache reads + output.", "",
              f"| Arm | Passed | Mean {policy['units_label']} | Mean cost | Mean turns | Mean tool calls |",
              "|---|---|---|---|---|---|"]
    for arm in ABLATION_ARMS:
        s = arms_stats[arm]
        cost = (f"${s['mean_cost_usd']:.4f}" if s["mean_cost_usd"] is not None else "–") if policy["show_dollars"] \
            else "not billed per token"
        lines.append(f"| {ARM_LABEL[arm]} | {s['passed']}/{s['runs']} | {ab._n(s['mean_billing_units'])} | {cost} | "
                     f"{ab._n(s['mean_turns'], 1)} | {ab._n(s['mean_tool_calls'], 1)} |")
    if policy["show_dollars"]:
        lines += ["", f"Cost is an {policy['dollars_label']}."]

    lines += ["", "## What this tells us", ""]
    for arm in TREATMENTS:
        row = a["contrasts"][arm]["main"]
        what = {"note": "Scope note alone", "gate": "Governance gate alone", "both": "Note and gate together"}[arm]
        lines.append(f"- {what} ({ARM_LABEL[arm][0]}): {_interval_text(row, 'mean_change_pct')} billing units against "
                     f"baseline; {row['verdict']}." if row["mean_change_pct"] is not None
                     else f"- {what} ({ARM_LABEL[arm][0]}): no complete blocks to compare.")
    inter = a["interaction"]["main"]
    lines.append(f"- Interaction: {_interval_text(inter, 'mean_pct')}; {inter['verdict']}." if inter["mean_pct"] is not None
                 else "- Interaction: no complete blocks to estimate it.")

    lines += ["", "## Gate behaviour", "",
              "| Arm | Acting events | Gate events | Tokens avoided (est.) | Tasks over budget | Note tokens per run (est.) | "
              "Hook latency per run (ms, PreToolUse only) |", "|---|---|---|---|---|---|---|"]
    for arm in ABLATION_ARMS:
        s = arms_stats[arm]
        events = ", ".join(f"{k} x{v}" for k, v in sorted(s["gate"].items())) or "none"
        lines.append(f"| {ARM_LABEL[arm]} | {s['acting_events']} | {events} | {ab._n(s['tokens_avoided_est'])} | "
                     f"{s['tasks_over_budget']} | {ab._n(s['mean_note_tokens_est'], 1)} | "
                     f"{ab._n(s['mean_hook_latency_ms'], 1)} |")
    lines += ["", "Acting events are calls the gate rewrote, denied or sent to a dialog. Events named `would_...` are "
              "calls it logged but left alone because the gate was off for that arm."]

    lines += ["", "## Held-out tasks", ""]
    if a["scope_blocks"]["held_out"]:
        lines += _contrast_table(a, "held_out")
    else:
        lines.append("None in this experiment.")

    lines += ["", "## Per task", "", "| Task | Held out | Blocks | Note | Gate | Both | Passed (baseline / note / gate / both) |",
              "|---|---|---|---|---|---|---|"]
    for task, row in a["per_task"].items():
        passed = " / ".join(f"{row['arms'][arm]['passed']}/{row['arms'][arm]['runs']}" for arm in ABLATION_ARMS)
        lines.append(f"| {task} | {'yes' if row['held_out'] else 'no'} | {row['blocks']} | "
                     + " | ".join(_pc(row["change_pct"][arm]) for arm in TREATMENTS) + f" | {passed} |")

    lines += ["", "## Manipulation checks", ""]
    for c in checks:
        lines.append(f"- [{'x' if c['ok'] else ' '}] {'' if c['ok'] else '**FAILED** '}`{c['name']}`: {c['detail']}")

    billing = result.get("billing")
    lines += ["", "## Setup", "", "| Item | Value |", "|---|---|",
              f"| Host | {prov.get('claude_version', 'unknown')}, headless (`claude -p`), `--permission-mode acceptEdits` |",
              f"| Model | `{result['model']}` in every arm, default effort, a fresh session per run |",
              "| Arms | `baseline` = observe mode (hooks measure, never act, no note); `note` = note only (`BP_GATE=0`); "
              "`gate` = gate only (`BP_NOTE=0`); `both` = enforce mode; `BP_HITL=0` in all |",
              f"| Runs | {len(result['runs'])} = {len(result['tasks'])} tasks x {result['repeats']} repeats x "
              f"{len(result['arms'])} arms, blocks and arms in random order (seed {result['seed']}) |",
              f"| Blocks | {a['blocks']} complete, {a['blocks_dropped']} dropped |",
              "| Repository | `bench/fixture_repo` (synthetic) |",
              "| Success | a hidden test per task, copied in after the agent stops |",
              f"| Allowed tools | `{prov.get('allowed_tools', ab.ALLOWED_TOOLS)}` |",
              "| Billing | " + (f"{policy['billing_mode']} ({policy['billing_confidence']} confidence)" if billing
                                 else "not recorded") + " |",
              f"| Cost measure | {policy['units_label']} from the session transcript |",
              f"| Code commit | `{prov.get('git_commit', 'unknown')}`"
              f"{' (with uncommitted changes)' if prov.get('git_dirty') else ''} |",
              f"| Task file SHA-256 | `{prov.get('task_file_sha256', 'unknown')}` |"]

    order = {arm: i for i, arm in enumerate(ABLATION_ARMS)}
    if result.get("voided"):
        lines += ["", "## Voided runs", "",
                  "These runs are not in any figure above. Each was set aside for a reason that is not the experiment's "
                  "own, then run again; the original is kept in the saved record.", "",
                  "| Task | Arm | Repeat | Reason | What it showed |", "|---|---|---|---|---|"]
        for entry in result["voided"]:
            run = entry["run"]
            shown = "error: " + str(run["error"])[:60] if run.get("error") else (
                "pass" if run.get("passed") else "FAIL")
            lines.append(f"| {run['task_id']} | {run['arm']} | {run['repeat']} | {_cell(entry['reason'])} | {shown} |")
    lines += ["", "## Every run", "", "| Task | Arm | Repeat | Result | Billing units | Total tokens | Tool calls | "
              "Acting gate events | Wall (s) | Error |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(result["runs"], key=lambda r: (r["task_id"], r["repeat"], order.get(r["arm"], 9))):
        hooks = r.get("hooks") or {}
        outcome = "error" if r.get("error") else ("pass" if r.get("passed") else "FAIL")
        lines.append(f"| {r['task_id']} | {r['arm']} | {r['repeat']} | {outcome} | {ab._n(r.get('billing_units'))} | "
                     f"{ab._n(_run_tokens(r))} | {ab._n(hooks.get('tool_calls'))} | {ab._n(hooks.get('acting_events'))} | "
                     f"{ab._n(r.get('wall_s'))} | {_cell(r.get('error') or '')} |")

    lines += ["", "## Caveats", "",
              "- The baseline arm still runs the hooks in observe mode, so it measures the effect of BudgetPilot's "
              "interventions, not of installing it.",
              "- One model and one set of synthetic repositories. Results on real repositories or other models can differ.",
              "- Headless runs with `BP_HITL=0`: the human-in-the-loop recovery path is not exercised.",
              "- Hook latency is PreToolUse only: the other hooks do not record their own timing.",
              "- Billing units and cost are API-equivalent weights, not what a plan is charged.",
              "- Repeats of one task are not independent; read the per-task table for the spread.",
              "- A difference smaller than the interval cannot be told from zero: an interval that includes zero means "
              "no detectable effect, not no effect.",
              "- Held-out tasks were not used to choose or adjust anything."]
    return "\n".join(lines) + "\n"


def write_ablation_outputs(result: Dict[str, Any], out_dir: Path, report_md: Optional[Path]) -> Dict[str, str]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{result['experiment']}.json"
    json_path.write_text(json.dumps(result, indent=1), encoding="utf-8")
    written = {"json": str(json_path)}
    if report_md is not None:
        Path(report_md).parent.mkdir(parents=True, exist_ok=True)
        Path(report_md).write_text(render_ablation(result), encoding="utf-8")
        written["markdown"] = str(report_md)
    return written


def _recompute(result: Dict[str, Any]) -> Dict[str, Any]:
    """Re-derive the analysis and checks from the saved runs, so a report always reflects the current code."""
    if set(result.get("arms", [])) == set(ABLATION_ARMS):
        result["analysis"] = analyse_ablation(result["runs"])
        result["checks"] = manipulation_checks(result["runs"])
        result["valid"] = experiment_valid(result["checks"])
    return result


# ------------------------------------------------------------------ command
def main_ablation(command: str, tasks_path: Optional[str] = None, fixture: Optional[str] = None,
                  repeats: Optional[int] = None, model: str = "haiku", task_ids: Optional[List[str]] = None,
                  arms: Optional[List[str]] = None, out_dir: Optional[str] = None, report_md: Optional[str] = None,
                  seed: int = 0, timeout: int = 600, resume: Optional[str] = None, report_json: Optional[str] = None,
                  yes: bool = False, out: Callable[[str], None] = print) -> int:
    import os
    import sys

    default_md = ab.REPO_ROOT / "docs" / "ABLATION.md" if (ab.REPO_ROOT / "docs").is_dir() else None
    md_path = Path(report_md) if report_md else default_md
    if command == "report":
        result = _recompute(json.loads(Path(report_json).read_text(encoding="utf-8")))
        text = render_ablation(result)
        if md_path:
            md_path.write_text(text, encoding="utf-8")
            out(f"Wrote {md_path}")
        else:
            out(text)
        return 0

    from budgetpilot.cc_cli import find_claude

    claude = find_claude()
    if not claude:
        out("The `claude` executable was not found. Install Claude Code or set BP_CLAUDE_BIN.")
        return 1
    tasks = ab.select_tasks(ab.load_tasks(Path(tasks_path) if tasks_path else None), ids=task_ids)
    if not tasks:
        out("No tasks selected.")
        return 1
    repeats = repeats or 5
    arm_list = arms or list(ABLATION_ARMS)
    total = len(tasks) * repeats * len(arm_list)
    out(f"This starts {total} real Claude Code sessions with model '{model}' and uses your plan's quota "
        f"({len(tasks)} tasks x {repeats} repeats x {len(arm_list)} arms).")
    if os.environ.get("ANTHROPIC_API_KEY"):
        out("Note: ANTHROPIC_API_KEY is set in this shell; it is removed for the test sessions so the plan login is used.")
    if not yes:
        if not sys.stdin.isatty() or input("Proceed? [y/N] ").strip().lower() not in ("y", "yes"):
            out("Not confirmed. Re-run with --yes.")
            return 1
    result = run_ablation(tasks, claude, repeats=repeats, model=model, arms=arm_list,
                          fixture=Path(fixture) if fixture else None, seed=seed, timeout=timeout,
                          out_dir=Path(out_dir) if out_dir else Path("bench_results"),
                          resume=Path(resume) if resume else None, out=out,
                          tasks_path=Path(tasks_path) if tasks_path else None)
    if "analysis" not in result:
        written = write_ablation_outputs(result, Path(out_dir) if out_dir else Path("bench_results"), None)
        out(f"{len(result['runs'])} runs finished; with fewer than four arms there is no analysis. "
            f"Saved: {written['json']}")
        passed = {}
        for r in result["runs"]:
            passed.setdefault(r["task_id"], [0, 0])
            passed[r["task_id"]][0] += bool(r.get("passed"))
            passed[r["task_id"]][1] += 1
        for task, (p, n) in passed.items():
            out(f"  {task}: passed {p}/{n}")
        return 0
    written = write_ablation_outputs(result, Path(out_dir) if out_dir else Path("bench_results"), md_path)
    a = result["analysis"]
    out("")
    out(f"Experiment {'VALID' if result['valid'] else 'INVALID: ' + ', '.join(c['name'] for c in result['checks'] if not c['ok'])}")
    for arm in TREATMENTS:
        row = a["contrasts"][arm]["main"]
        out(f"  {CONTRAST_LABEL[arm]}: {_pc(row['mean_change_pct'])} ({row['verdict']})")
    out(f"  Interaction: {_pc(a['interaction']['main']['mean_pct'])} ({a['interaction']['main']['verdict']})")
    for kind, path in written.items():
        out(f"  {kind}: {path}")
    return 0
