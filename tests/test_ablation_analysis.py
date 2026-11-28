"""Four-arm ablation analysis: contrasts against baseline, the interaction, guards and manipulation checks."""

import copy

import pytest

from budgetpilot.bench import ablation

ARMS = ("baseline", "note", "gate", "both")
ARM_HOOKS = {
    "baseline": {"note_tokens_est": 0, "acting_events": 0},
    "note": {"note_tokens_est": 47, "acting_events": 0},
    "gate": {"note_tokens_est": 0, "acting_events": 3},
    "both": {"note_tokens_est": 47, "acting_events": 3},
}
UNITS = {"baseline": 1000, "note": 800, "gate": 950, "both": 760}


def run(task, arm, repeat, units, passed=True, held_out=False, **overrides):
    hooks = {"gate": {}, "overhead_tokens_est": 0, "avoided_tokens_est": 0, "trimmed_tokens_est": 0,
             "hook_errors": False, "tool_calls": 5, "gate_events_total": 5, "tool_calls_denied": 0, "hook_latency_ms": 20.0,
             "ctx_over_budget": False, "out_over_budget": False, **ARM_HOOKS[arm]}
    top = {k: overrides.pop(k) for k in list(overrides) if k in ("in_tok", "cache_w", "cache_r", "out_tok", "ref_usd",
                                                                 "turns", "error", "usage_discrepancy",
                                                                 "tool_calls_attempted")}
    hooks.update(overrides)
    return {"task_id": task, "arm": arm, "repeat": repeat, "passed": passed, "billing_units": units,
            "held_out": held_out, "in_tok": 10, "cache_w": 20, "cache_r": 70, "out_tok": 10, "ref_usd": 0.001,
            "turns": 5, "tool_calls_attempted": 5, "error": None, "wall_s": 10.0, "usage_discrepancy": {"in_tok": 0, "out_tok": 0},
            "pair_id": f"x:{task}:{repeat}", "hooks": hooks, **top}


def blocks(tasks, units=UNITS, held_out=False):
    return [run(t, arm, 0, units[arm], held_out=held_out) for t in tasks for arm in ARMS]


def test_contrasts_and_interaction_exact():
    """Each arm's change against baseline and the interaction are exact on blocks with known numbers.

    Covers: PDF-M-TOKENS, PDF-NONADD, PDF-ARM-B, PDF-ARM-C, PDF-ARM-D
    """
    a = ablation.analyse_ablation(blocks(["t1", "t2", "t3", "t4"]))
    main = {arm: a["contrasts"][arm]["main"] for arm in ("note", "gate", "both")}
    assert [main[arm]["mean_change_pct"] for arm in ("note", "gate", "both")] == [-20.0, -5.0, -24.0]
    assert a["interaction"]["main"]["mean_pct"] == 1.0
    assert a["interaction"]["main"]["verdict"].startswith("sub-additive")
    assert a["blocks"] == 4 and a["blocks_dropped"] == 0
    assert main["note"]["verdict"].startswith("saving")


def test_super_additive_and_no_evidence():
    """A combined saving larger than the sum reads super-additive; noise around zero reads no evidence.

    Covers: PDF-NONADD
    """
    a = ablation.analyse_ablation(blocks(["t1", "t2", "t3"], {**UNITS, "both": 710}))
    assert a["interaction"]["main"]["mean_pct"] == -4.0
    assert a["interaction"]["main"]["verdict"].startswith("super-additive")

    noisy = []
    for i in range(6):
        noisy += [run(f"t{i}", arm, 0, {**UNITS, "both": 650 if i % 2 else 850}[arm]) for arm in ARMS]
    b = ablation.analyse_ablation(noisy)["interaction"]["main"]
    assert b["ci_low_pct"] < 0 < b["ci_high_pct"] and b["verdict"].startswith("no evidence of interaction")


def test_pass_rate_guard():
    """An arm that is cheaper but passes fewer tasks than baseline is not called a saving.

    Covers: SPEC-PASSGUARD, PDF-M-SUCCESS
    """
    runs = blocks(["t1", "t2", "t3", "t4"])
    next(r for r in runs if r["task_id"] == "t1" and r["arm"] == "gate")["passed"] = False
    a = ablation.analyse_ablation(runs)
    assert a["contrasts"]["gate"]["main"]["verdict"].startswith("not a saving")
    assert a["contrasts"]["note"]["main"]["verdict"].startswith("saving")
    assert a["arms"]["gate"]["passed"] == 3 and a["arms"]["baseline"]["passed"] == 4


def test_incomplete_and_failed_blocks_are_dropped_and_counted():
    """A block missing an arm, or with an errored or unmeasured run, is left out of every contrast and counted.

    Covers: SPEC-VALID
    """
    runs = blocks(["t1", "t2", "t3", "t4", "t5"])
    runs.remove(next(r for r in runs if r["task_id"] == "t4" and r["arm"] == "gate"))
    broken = next(r for r in runs if r["task_id"] == "t5" and r["arm"] == "note")
    broken.update(billing_units=None, error="timed out")
    a = ablation.analyse_ablation(runs)
    assert a["blocks_dropped"] == 2 and a["blocks"] == 3
    assert a["arms"]["note"]["errors"] == 1
    check = {c["name"]: c for c in ablation.manipulation_checks(runs)}["blocks_complete"]
    assert check["ok"] is False and "2" in check["detail"]


def test_an_errored_run_that_still_has_units_is_dropped():
    """A run that timed out after producing a transcript still has units, but its block is left out.

    Covers: SPEC-VALID
    """
    runs = blocks(["t1", "t2", "t3"])
    next(r for r in runs if r["task_id"] == "t2" and r["arm"] == "gate").update(error="timed out after 600s")
    a = ablation.analyse_ablation(runs)
    assert a["blocks"] == 2 and a["blocks_dropped"] == 1 and a["arms"]["gate"]["errors"] == 1


def test_zero_or_missing_baseline_units_do_not_divide():
    """A baseline run with zero billing units drops its block instead of dividing by zero.

    Covers: SPEC-VALID
    """
    runs = blocks(["t1", "t2", "t3"])
    next(r for r in runs if r["task_id"] == "t2" and r["arm"] == "baseline")["billing_units"] = 0
    a = ablation.analyse_ablation(runs)
    assert a["blocks"] == 2 and a["blocks_dropped"] == 1
    assert a["contrasts"]["note"]["main"]["mean_change_pct"] == -20.0


def test_held_out_reported_separately():
    """Held-out tasks leave the main figures unchanged, appear on their own, and are included only under all.

    Covers: SPEC-HELDOUT
    """
    held = {**UNITS, "note": 900, "gate": 1000, "both": 900}
    runs = blocks(["t1", "t2"]) + blocks(["h1", "h2"], held, held_out=True)
    a = ablation.analyse_ablation(runs)
    note = a["contrasts"]["note"]
    assert (note["main"]["mean_change_pct"], note["held_out"]["mean_change_pct"], note["all"]["mean_change_pct"]) == (
        -20.0, -10.0, -15.0)
    assert a["scope_blocks"] == {"main": 2, "held_out": 2, "all": 4}
    assert a["per_task"]["h1"]["held_out"] is True and a["per_task"]["t1"]["held_out"] is False


def test_total_tokens_and_savings_column():
    """Mean total tokens, mean cost and the savings against baseline come out exact for made-up token counts.

    Covers: PDF-M-TOKENS, PDF-M-COST
    """
    runs = blocks(["t1", "t2"])
    for r in runs:
        if r["arm"] == "baseline":
            r.update(in_tok=100, cache_w=200, cache_r=700, out_tok=100, ref_usd=0.01)
        if r["arm"] == "note":
            r.update(in_tok=80, cache_w=100, cache_r=560, out_tok=60, ref_usd=0.008)
    arms = ablation.analyse_ablation(runs)["arms"]
    assert arms["baseline"]["mean_total_tokens"] == 1100.0 and arms["note"]["mean_total_tokens"] == 800.0
    assert arms["baseline"]["savings_total_tokens_pct"] == 0.0
    assert arms["note"]["savings_total_tokens_pct"] == round(100 * (800 - 1100) / 1100, 1) == -27.3
    assert arms["baseline"]["mean_cost_usd"] == 0.01 and arms["note"]["mean_cost_usd"] == 0.008


def test_gate_behaviour_counts():
    """Gate events, tokens avoided, acting events, tool calls, latency, note tokens and budget overruns are summed per arm.

    Covers: PDF-G-INTERCEPTED, PDF-G-MODIFIED, PDF-G-BUDGET, PDF-G-OVERHEAD, PDF-M-TOOLS
    """
    runs = blocks(["t1", "t2", "t3", "t4"])
    for r in runs:
        if r["arm"] == "both":
            r["hooks"].update(gate={"rewrite:read_window": 2, "deny:bash_full_suite": 1}, avoided_tokens_est=100,
                              hook_latency_ms=30.0)
            r["tool_calls_attempted"] = 7
    next(r for r in runs if r["arm"] == "both" and r["task_id"] == "t1")["hooks"]["ctx_over_budget"] = True
    arms = ablation.analyse_ablation(runs)["arms"]
    both = arms["both"]
    assert both["gate"] == {"rewrite:read_window": 8, "deny:bash_full_suite": 4}
    assert (both["tokens_avoided_est"], both["acting_events"], both["tasks_over_budget"]) == (400, 12, 1)
    assert (both["mean_tool_calls"], both["mean_hook_latency_ms"], both["mean_note_tokens_est"]) == (7.0, 30.0, 47.0)
    assert arms["baseline"]["gate"] == {} and arms["baseline"]["mean_tool_calls"] == 5.0


MUTATIONS = [
    ("note_off_in_baseline_and_gate", lambda rs: rs[0]["hooks"].update(note_tokens_est=5)),
    ("note_on_in_note_and_both", lambda rs: rs[1]["hooks"].update(note_tokens_est=0)),
    ("gate_inactive_in_baseline_and_note", lambda rs: rs[1]["hooks"].update(acting_events=1)),
    ("gate_inactive_in_baseline_and_note", lambda rs: rs[0]["hooks"].update(trimmed_tokens_est=9)),
    ("no_hook_errors", lambda rs: rs[2]["hooks"].update(hook_errors=True)),
    ("hooks_fire_once", lambda rs: rs[2]["hooks"].update(gate_events_total=10)),   # every hook fired twice
    ("hooks_fire_once", lambda rs: rs[3]["hooks"].update(gate_events_total=4)),    # a hook call went missing
    ("usage_matches_transcript", lambda rs: rs[3].update(usage_discrepancy={"in_tok": 5})),
    ("blocks_complete", lambda rs: rs[1].update(billing_units=None, error="timed out")),
    ("equal_arm_runs", lambda rs: rs.append(copy.deepcopy(rs[2]))),
]


def test_manipulation_checks_all_pass_on_a_consistent_set():
    """A consistent experiment passes all eight checks and is valid.

    Covers: SPEC-VALID
    """
    checks = ablation.manipulation_checks(blocks(["t1", "t2"]))
    assert [c["name"] for c in checks] == [
        "note_off_in_baseline_and_gate", "note_on_in_note_and_both", "gate_inactive_in_baseline_and_note",
        "no_hook_errors", "hooks_fire_once", "usage_matches_transcript", "blocks_complete", "equal_arm_runs"]
    assert all(c["ok"] for c in checks) and ablation.experiment_valid(checks) is True


@pytest.mark.parametrize("failing, mutate", MUTATIONS, ids=[m[0] + f"-{i}" for i, m in enumerate(MUTATIONS)])
def test_manipulation_checks_fail_exactly_the_broken_one(failing, mutate):
    """Breaking one thing about one run makes exactly the matching check fail and the experiment invalid.

    Covers: SPEC-VALID
    """
    runs = blocks(["t1", "t2"])
    mutate(runs)
    checks = ablation.manipulation_checks(runs)
    assert {c["name"] for c in checks if not c["ok"]} == {failing}
    assert ablation.experiment_valid(checks) is False


def test_tool_calls_come_from_the_transcript_not_the_hooks():
    """The mean tool-call figure uses the transcript's count, so doubled hook logs cannot inflate it.

    Covers: PDF-M-TOOLS, SPEC-ISOLATED
    """
    runs = blocks(["t1", "t2"])
    for r in runs:
        r["hooks"]["tool_calls"] = 99          # what a double-firing hook would have logged
    arms = ablation.analyse_ablation(runs)["arms"]
    assert arms["baseline"]["mean_tool_calls"] == 5.0
    old = blocks(["t1"])
    for r in old:
        r.pop("tool_calls_attempted")          # results saved before the transcript count existed
    assert ablation.analyse_ablation(old)["arms"]["baseline"]["mean_tool_calls"] == 5.0


def test_a_call_rejected_before_the_hooks_is_not_a_missing_hook():
    """A tool call that failed input validation has no gate event, which is fine; a duplicate event is still caught.

    Covers: SPEC-ISOLATED, SPEC-VALID
    """
    runs = blocks(["t1", "t2"])
    runs[1].update(tool_calls_attempted=5, tool_calls_rejected=1)
    runs[1]["hooks"]["gate_events_total"] = 4
    assert {c["name"]: c["ok"] for c in ablation.manipulation_checks(runs)}["hooks_fire_once"] is True
    runs[1]["hooks"]["gate_events_total"] = 5        # one event too many for the 4 calls that reached the hooks
    assert {c["name"]: c["ok"] for c in ablation.manipulation_checks(runs)}["hooks_fire_once"] is False
    runs[1]["hooks"]["gate_events_total"] = 3        # one went missing
    assert {c["name"]: c["ok"] for c in ablation.manipulation_checks(runs)}["hooks_fire_once"] is False
