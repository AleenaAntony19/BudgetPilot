"""Ablation arms: the environment each arm runs with, and what is measured about each run's hooks."""

import json
import shutil

import pytest

from budgetpilot.bench import ab
from tests.hookutil import TRANSCRIPT, fixture, make_repo, run_hook, set_task, start_task, tool_payload

NO_FILE_PROMPT = "Fix the failing addition test."

EXPECTED_ARM_ENV = {
    "baseline": {"BP_MODE": "observe"},
    "observe": {"BP_MODE": "observe"},
    "enforce": {"BP_MODE": "enforce"},
    "both": {"BP_MODE": "enforce"},
    "note": {"BP_MODE": "enforce", "BP_GATE": "0"},
    "gate": {"BP_MODE": "enforce", "BP_NOTE": "0"},
}


@pytest.fixture
def repo(tmp_path):
    return make_repo(tmp_path / "repo")


@pytest.fixture
def home(tmp_path):
    path = tmp_path / "bp_home"
    path.mkdir()
    return path


@pytest.fixture(autouse=True)
def _no_api_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def read_big(repo):
    return tool_payload(repo, "PreToolUse", "Read", {"file_path": str(repo / "pkg" / "big.py")}, "toolu_r1")


def drive_hooks(repo, home, mode):
    """One task: the prompt, an unbounded Read of a long file, and that Read's result."""
    start_task(repo, home, NO_FILE_PROMPT, mode=mode)
    set_task(home, scope=1)
    run_hook(read_big(repo), home, mode=mode)
    run_hook(fixture("PostToolUse__Read__no_limit", repo), home, mode=mode)


@pytest.mark.parametrize("arm", sorted(EXPECTED_ARM_ENV))
def test_arm_env_for_each_arm(arm, tmp_path):
    """Each arm runs with exactly its own BudgetPilot variables plus headless mode and its own home folder.

    Covers: PDF-ARM-A, PDF-ARM-B, PDF-ARM-C, PDF-ARM-D
    """
    env = ab.child_env(arm, tmp_path)
    bp_keys = {k: v for k, v in env.items() if k.startswith("BP_")}
    assert bp_keys == {**EXPECTED_ARM_ENV[arm], "BP_HITL": "0", "BP_HOME": str(tmp_path)}
    assert ab.ARM_ENV[arm] == EXPECTED_ARM_ENV[arm]


def test_unknown_arm_name_is_used_as_the_mode(tmp_path):
    """An arm name outside the table is used as the mode, as before the ablation study.

    Covers: SPEC-DEFAULTS
    """
    assert ab.child_env("x", tmp_path)["BP_MODE"] == "x"


def test_parent_flags_do_not_leak(tmp_path, monkeypatch):
    """BP_NOTE, BP_GATE and BP_MODE exported in the user's shell never reach an arm that did not set them.

    Covers: SPEC-NOLEAK
    """
    for name, value in (("BP_GATE", "0"), ("BP_NOTE", "0"), ("BP_MODE", "off")):
        monkeypatch.setenv(name, value)
    for arm in ("baseline", "both"):
        env = ab.child_env(arm, tmp_path)
        assert "BP_GATE" not in env and "BP_NOTE" not in env
        assert env["BP_MODE"] == EXPECTED_ARM_ENV[arm]["BP_MODE"]


def test_hook_stats_new_fields_when_the_gate_acts(repo, home):
    """Tool calls, note tokens, acting events and hook latency are recorded for an enforce run.

    Covers: PDF-M-TOOLS, PDF-G-INTERCEPTED, PDF-G-OVERHEAD
    """
    drive_hooks(repo, home, "enforce")
    stats = ab.hook_stats(home)
    assert stats["tool_calls"] == 1 and stats["tool_calls_denied"] == 0
    assert stats["note_tokens_est"] > 0 and stats["acting_events"] == 1
    assert stats["hook_latency_ms"] > 0
    assert stats["ctx_over_budget"] is False and stats["out_over_budget"] is False
    assert stats["gate"] == {"rewrite:read_window": 1}


def test_hook_stats_new_fields_when_only_observing(repo, home):
    """In observe mode nothing acts and no note is sent, but the gate still logs what it would have done.

    Covers: PDF-G-INTERCEPTED, PDF-ARM-A
    """
    drive_hooks(repo, home, "observe")
    stats = ab.hook_stats(home)
    assert stats["acting_events"] == 0 and stats["note_tokens_est"] == 0
    assert stats["gate"] == {"would_rewrite:read_window": 1}
    assert stats["tool_calls"] == 1


def test_hook_stats_budget_flags(repo, home):
    """A task whose context or output use passes its budget is flagged.

    Covers: PDF-G-BUDGET
    """
    start_task(repo, home, NO_FILE_PROMPT)
    assert (ab.hook_stats(home)["ctx_over_budget"], ab.hook_stats(home)["out_over_budget"]) == (False, False)
    set_task(home, ctx_used_est=10 ** 6)
    assert (ab.hook_stats(home)["ctx_over_budget"], ab.hook_stats(home)["out_over_budget"]) == (True, False)
    set_task(home, out_used=10 ** 6)
    assert ab.hook_stats(home)["out_over_budget"] is True


def test_hook_stats_on_an_empty_home_has_every_field(tmp_path):
    """A run whose hooks never wrote a database still reports every field, all empty.

    Covers: SPEC-EVERYRUN
    """
    stats = ab.hook_stats(tmp_path)
    assert (stats["tool_calls"], stats["tool_calls_denied"], stats["acting_events"], stats["note_tokens_est"]) == (0, 0, 0, 0)
    assert stats["hook_latency_ms"] == 0 and stats["ctx_over_budget"] is False and stats["out_over_budget"] is False


def test_run_one_keeps_transcript_and_hook_home(tmp_path, monkeypatch):
    """With a keep folder, each run's session transcript and hook home are saved for audit.

    Covers: SPEC-EVERYRUN
    """
    config = tmp_path / "claude_config"
    (config / "projects" / "p").mkdir(parents=True)
    shutil.copy(TRANSCRIPT, config / "projects" / "p" / "fake-session.jsonl")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    fake = tmp_path / "claude"
    fake.write_text('#!/bin/sh\nenv > "$BP_HOME/env.txt"\n'
                    'echo \'{"session_id": "fake-session", "total_cost_usd": 0.01, "num_turns": 3, "usage": {}}\'\n')
    fake.chmod(0o755)
    keep = tmp_path / "keep"
    task = ab.select_tasks(ab.load_tasks(), ids=["t1_discount"])[0]
    ab.run_one(str(fake), task, "gate", 2, ab.DEFAULT_FIXTURE, "haiku", 60, keep_dir=keep)
    folder = keep / "t1_discount_gate_2"
    assert (folder / "transcript.jsonl").read_bytes() == TRANSCRIPT.read_bytes()
    assert "BP_NOTE=0" in (folder / "env.txt").read_text()


# ============================================================ run_ablation: order, saving, resume, provenance
import json  # noqa: E402
import re  # noqa: E402

from budgetpilot.bench import ablation  # noqa: E402

FAKE_UNITS = {"baseline": 1000, "note": 800, "gate": 950, "both": 760}
FAKE_HOOKS = {
    "baseline": {"note_tokens_est": 0, "acting_events": 0}, "note": {"note_tokens_est": 47, "acting_events": 0},
    "gate": {"note_tokens_est": 0, "acting_events": 2}, "both": {"note_tokens_est": 47, "acting_events": 2},
}
NO_CLAUDE = "/nonexistent/claude"


def fake_runner(calls, fail_on=None, on_call=None):
    """A runner that records its calls and returns a plausible run, or raises on the Nth call."""
    def runner(claude, task, arm, repeat, fixture, model, timeout):
        if on_call:
            on_call(len(calls))
        if fail_on is not None and len(calls) + 1 == fail_on:
            raise RuntimeError("simulated crash")
        calls.append((task["id"], repeat, arm))
        return {"task_id": task["id"], "arm": arm, "repeat": repeat, "passed": True, "billing_units": FAKE_UNITS[arm],
                "turns": 3, "in_tok": 1, "cache_w": 1, "cache_r": 1, "out_tok": 1, "ref_usd": 0.001, "wall_s": 1.0,
                "error": None, "held_out": False,
                "hooks": {"gate": {}, "hook_errors": False, "trimmed_tokens_est": 0, **FAKE_HOOKS[arm]}}
    return runner


def three_tasks():
    return ab.load_tasks()[:3]


def go(tmp_path, runner, **kwargs):
    kwargs.setdefault("repeats", 2)
    kwargs.setdefault("tasks", three_tasks())
    return ablation.run_ablation(claude=NO_CLAUDE, out_dir=tmp_path / "out", out=lambda _: None, runner=runner, **kwargs)


def jsonl_of(tmp_path):
    [path] = (tmp_path / "out").glob("*.runs.jsonl")
    return path, [json.loads(line) for line in path.read_text().splitlines()]


def test_every_block_has_all_four_arms_in_random_reproducible_order(tmp_path):
    """Each (task, repeat) block runs all four arms back to back in a seeded random order, and so does the block order.

    Covers: SPEC-REPRO
    """
    sequences = {}
    for seed, sub in ((3, "a"), (3, "b"), (4, "c")):
        calls = []
        go(tmp_path / sub, fake_runner(calls), seed=seed)
        sequences[(seed, sub)] = calls
    first = sequences[(3, "a")]
    assert len(first) == 24
    blocks = [first[i:i + 4] for i in range(0, 24, 4)]
    for block in blocks:
        assert len({(task, repeat) for task, repeat, _ in block}) == 1
        assert sorted(arm for _, _, arm in block) == sorted(ablation.ABLATION_ARMS)
    assert any([arm for _, _, arm in block] != list(ablation.ABLATION_ARMS) for block in blocks)
    assert sequences[(3, "b")] == first and sequences[(4, "c")] != first


def test_runs_are_saved_after_each_run(tmp_path):
    """The record file holds a header and exactly the runs finished so far before every new run starts.

    Covers: SPEC-RESUME, SPEC-EVERYRUN
    """
    calls = []

    def check(count):
        [path] = (tmp_path / "out").glob("*.runs.jsonl")
        lines = [json.loads(line) for line in path.read_text().splitlines()]
        assert lines[0]["type"] == "header" and [x["type"] for x in lines[1:]] == ["run"] * count

    go(tmp_path, fake_runner(calls, on_call=check))
    assert len(calls) == 24
    assert len(jsonl_of(tmp_path)[1]) == 25


def test_crash_keeps_finished_runs_and_resume_completes(tmp_path):
    """A crash on the fifth run keeps the first four on disk, and a resume runs only the rest.

    Covers: SPEC-RESUME
    """
    with pytest.raises(RuntimeError, match="simulated crash"):
        go(tmp_path, fake_runner([], fail_on=5))
    path, lines = jsonl_of(tmp_path)
    assert [x["type"] for x in lines] == ["header"] + ["run"] * 4
    calls = []
    result = go(tmp_path, fake_runner(calls), resume=path)
    assert len(calls) == 20 and len(result["runs"]) == 24
    keys = {(r["task_id"], r["repeat"], r["arm"]) for r in result["runs"]}
    assert len(keys) == 24
    assert result["experiment"] == path.name[:-len(".runs.jsonl")]


@pytest.mark.parametrize("field, change", [("seed", {"seed": 9}), ("model", {"model": "sonnet"}),
                                           ("arms", {"arms": ["baseline", "note"]}), ("repeats", {"repeats": 1}),
                                           ("task_file_sha256", None)])
def test_resume_with_different_settings_is_refused(tmp_path, field, change):
    """Resuming with another seed, model, arm list, repeat count or task file is refused, naming the field.

    Covers: SPEC-RESUME, SPEC-REPRO
    """
    go(tmp_path, fake_runner([]), tasks=three_tasks()[:1], repeats=2)
    path, _ = jsonl_of(tmp_path)
    kwargs = dict(change or {})
    if change is None:
        edited = tmp_path / "tasks_edited.yaml"
        edited.write_text(ab.DEFAULT_TASKS.read_text() + "\n# edited\n")
        kwargs["tasks_path"] = edited
    kwargs = {"tasks": three_tasks()[:1], "repeats": 2, **kwargs}
    with pytest.raises(ValueError, match=field):
        go(tmp_path, fake_runner([]), resume=path, **kwargs)


def test_provenance_recorded(tmp_path):
    """The result records the code commit, the task file hash, the Claude version and the settings it ran with.

    Covers: SPEC-REPRO
    """
    result = go(tmp_path, fake_runner([]), tasks=three_tasks()[:1], repeats=1, seed=7)
    p = result["provenance"]
    assert re.fullmatch(r"[0-9a-f]{40}", p["git_commit"]) and isinstance(p["git_dirty"], bool)
    assert re.fullmatch(r"[0-9a-f]{64}", p["task_file_sha256"])
    assert p["claude_version"] == "unknown" and p["allowed_tools"] == ab.ALLOWED_TOOLS and p["python"]
    assert (result["seed"], result["model"], result["repeats"], result["arms"]) == (
        7, "haiku", 1, list(ablation.ABLATION_ARMS))
    assert result["valid"] is True and result["analysis"]["blocks"] == 1


def test_single_arm_run_skips_analysis(tmp_path):
    """A baseline-only run (used to check new tasks are solvable) returns its runs without an analysis.

    Covers: SPEC-TASKS
    """
    calls = []
    result = go(tmp_path, fake_runner(calls), arms=["baseline"], repeats=3)
    assert len(result["runs"]) == 9 and {r["arm"] for r in result["runs"]} == {"baseline"}
    assert "analysis" not in result and "checks" not in result
    with pytest.raises(ValueError, match="arm"):
        go(tmp_path / "x", fake_runner([]), arms=["baseline", "nonsense"])


def test_with_a_fake_claude_each_arm_gets_its_flags(tmp_path, monkeypatch):
    """Through the real per-run path, the four arms reach Claude with exactly their own BudgetPilot flags.

    Covers: PDF-ARM-A, PDF-ARM-B, PDF-ARM-C, PDF-ARM-D, SPEC-EVERYRUN
    """
    config = tmp_path / "claude_config"
    (config / "projects" / "p").mkdir(parents=True)
    shutil.copy(TRANSCRIPT, config / "projects" / "p" / "fake-session.jsonl")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    log = tmp_path / "calls.txt"
    monkeypatch.setenv("ABLATION_CALLS", str(log))
    monkeypatch.setenv("BP_GATE", "0")  # the user's shell: must not reach the arms that did not set it
    fake = tmp_path / "claude"
    # only real session calls (-p) are logged; the `--version` probe for provenance runs in the parent's environment
    fake.write_text('#!/bin/sh\n[ "$1" = "-p" ] && echo "mode=$BP_MODE note=${BP_NOTE-unset} gate=${BP_GATE-unset}" '
                    '>> "$ABLATION_CALLS"\n'
                    'echo \'{"session_id": "fake-session", "num_turns": 3, "usage": {}}\'\n')
    fake.chmod(0o755)
    task = ab.select_tasks(ab.load_tasks(), ids=["t1_discount"])[0]
    result = ablation.run_ablation([task], str(fake), repeats=1, out_dir=tmp_path / "out", out=lambda _: None)
    assert sorted(log.read_text().splitlines()) == sorted([
        "mode=observe note=unset gate=unset", "mode=enforce note=unset gate=0",
        "mode=enforce note=0 gate=unset", "mode=enforce note=unset gate=unset"])
    kept = sorted(p.name for p in (tmp_path / "out" / f"{result['experiment']}_runs").iterdir())
    assert kept == [f"t1_discount_{arm}_0" for arm in sorted(ablation.ABLATION_ARMS)]
    assert all((tmp_path / "out" / f"{result['experiment']}_runs" / name / "transcript.jsonl").is_file() for name in kept)


# ============================================================ isolation from the user's own settings
def test_sessions_load_only_project_and_local_settings(tmp_path):
    """The headless command skips user-level settings, so the user's global hooks and plugins cannot alter an arm.

    Covers: SPEC-ISOLATED
    """
    stub = tmp_path / "claude"
    stub.write_text('#!/bin/sh\nfor a in "$@"; do echo "$a"; done > "%s"\necho \'{"session_id": "x"}\'\n' % (tmp_path / "args.txt"))
    stub.chmod(0o755)
    ab.run_claude(str(stub), "fix it", tmp_path, {"PATH": "/usr/bin:/bin"}, "haiku", 30)
    args = (tmp_path / "args.txt").read_text().splitlines()
    assert args[args.index("--setting-sources") + 1] == "project,local"
    assert "--model" in args and args[args.index("--model") + 1] == "haiku"


def test_run_one_counts_tool_calls_from_the_transcript(tmp_path, monkeypatch):
    """Tool calls are counted from the session transcript, which no hook can inflate, drop or double.

    Covers: PDF-M-TOOLS
    """
    config = tmp_path / "claude_config"
    (config / "projects" / "p").mkdir(parents=True)
    shutil.copy(TRANSCRIPT, config / "projects" / "p" / "fake-session.jsonl")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    fake = tmp_path / "claude"
    fake.write_text('#!/bin/sh\necho \'{"session_id": "fake-session", "num_turns": 3, "usage": {}}\'\n')
    fake.chmod(0o755)
    rows = [json.loads(line) for line in TRANSCRIPT.read_text().splitlines() if line.strip()]
    ids = [block.get("id") for row in rows if row.get("type") == "assistant"
           for block in (row["message"].get("content") or []) if isinstance(block, dict) and block.get("type") == "tool_use"]
    expected = len({i for i in ids if i}) + sum(1 for i in ids if not i)   # the anonymised fixture has no ids
    task = ab.select_tasks(ab.load_tasks(), ids=["t1_discount"])[0]
    run = ab.run_one(str(fake), task, "both", 0, ab.DEFAULT_FIXTURE, "haiku", 60)
    assert expected > 0 and run["tool_calls_attempted"] == expected


def test_hook_stats_counts_every_gate_event(repo, home):
    """The total number of gate events, allowed calls included, is recorded so it can be checked against tool calls.

    Covers: PDF-G-INTERCEPTED, SPEC-ISOLATED
    """
    drive_hooks(repo, home, "enforce")
    stats = ab.hook_stats(home)
    assert stats["gate_events_total"] == 1 and ab.hook_stats(home / "nothing")["gate_events_total"] == 0


def test_calls_rejected_by_input_validation_are_counted_apart(tmp_path, monkeypatch):
    """A call Claude Code rejects as invalid (a mistyped path) never reaches the hooks, so it is counted separately.

    Covers: SPEC-ISOLATED
    """
    def assistant(*blocks):
        return {"type": "assistant", "message": {"id": "m", "content": list(blocks), "usage": {}}}

    def use(i):
        return {"type": "tool_use", "id": i, "name": "Edit", "input": {}}

    def result(i, text, error=True):
        return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": i, "is_error": error,
                                                          "content": text}]}}

    rows = [assistant(use("a")), assistant(use("a"), use("b")), assistant(use("c")),
            result("c", "<tool_use_error>File does not exist.</tool_use_error>"),
            result("b", "This command requires approval"), result("a", "ok", error=False)]
    config = tmp_path / "claude_config"
    (config / "projects" / "p").mkdir(parents=True)
    (config / "projects" / "p" / "fake-session.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    fake = tmp_path / "claude"
    fake.write_text('#!/bin/sh\necho \'{"session_id": "fake-session", "num_turns": 3, "usage": {}}\'\n')
    fake.chmod(0o755)
    task = ab.select_tasks(ab.load_tasks(), ids=["t1_discount"])[0]
    run = ab.run_one(str(fake), task, "both", 0, ab.DEFAULT_FIXTURE, "haiku", 60)
    assert run["tool_calls_attempted"] == 3      # a, b, c; the streamed repeat of a is not counted twice
    assert run["tool_calls_rejected"] == 1       # only the validation error; an approval prompt still reached the hooks


def test_voiding_moves_runs_to_a_sidecar_and_a_resume_redoes_them(tmp_path):
    """Voided runs leave the record with their reason kept beside it, and a resume runs just those again.

    Covers: SPEC-VALID, SPEC-EVERYRUN
    """
    import json
    from pathlib import Path

    from budgetpilot.bench import ablation

    tasks = [{"id": "t1", "prompt": "x"}, {"id": "t2", "prompt": "y"}]
    calls = []

    def runner(claude, task, arm, repeat, fixture, model, timeout):
        calls.append((task["id"], arm, repeat))
        return {"task_id": task["id"], "arm": arm, "repeat": repeat, "passed": True, "billing_units": 10.0,
                "error": None, "hooks": {}}

    first = ablation.run_ablation(tasks, "claude", 1, out_dir=tmp_path, runner=runner, out=lambda _: None,
                                  tasks_path=Path(__file__))
    record = tmp_path / f"{first['experiment']}.runs.jsonl"
    calls.clear()
    voided = ablation.void_runs(record, ["t2:note:0", "t1:gate:0"], "network down")
    assert sorted(voided) == ["t1:gate:0", "t2:note:0"]
    side = [json.loads(line) for line in (tmp_path / f"{first['experiment']}.voided.jsonl").read_text().splitlines()]
    assert {e["run"]["task_id"] for e in side} == {"t1", "t2"} and {e["reason"] for e in side} == {"network down"}
    with pytest.raises(ValueError):
        ablation.void_runs(record, ["t9:note:0"], "typo")
    second = ablation.run_ablation(tasks, "claude", 1, out_dir=tmp_path, resume=record, runner=runner,
                                   out=lambda _: None, tasks_path=Path(__file__))
    assert sorted(calls) == [("t1", "gate", 0), ("t2", "note", 0)]
    assert len(second["runs"]) == 8 and len(second["voided"]) == 2
    text = ablation.render_ablation({**second, "analysis": ablation.analyse_ablation(second["runs"]),
                                     "checks": ablation.manipulation_checks(second["runs"]), "valid": True})
    assert "## Voided runs" in text and "network down" in text and "t2 | note | 0" in text


def test_ablate_void_command_is_wired(tmp_path, capsys):
    """`bp ab ablate-void` sets runs aside with a reason and reports an unknown run as an error.

    Covers: SPEC-VALID
    """
    import json

    from budgetpilot.cli import main

    record = tmp_path / "ablation_x.runs.jsonl"
    run = {"task_id": "t1", "arm": "gate", "repeat": 0, "passed": True, "billing_units": 1.0}
    record.write_text(json.dumps({"type": "header", "experiment": "ablation_x"}) + "\n"
                      + json.dumps({"type": "run", "run": run}) + "\n")
    assert main(["ab", "ablate-void", str(record), "--run", "t1:gate:0", "--reason", "network down"]) == 0
    assert "voided 1" in capsys.readouterr().out
    assert (tmp_path / "ablation_x.voided.jsonl").is_file()
    assert main(["ab", "ablate-void", str(record), "--run", "t1:gate:0", "--reason", "again"]) == 1
    assert "no such run" in capsys.readouterr().out
