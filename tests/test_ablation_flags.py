"""BP_NOTE and BP_GATE: the two switches that split what enforce mode does (note vs gate).

Every case runs the real hook process, as Claude Code does.
"""

import pytest

from budgetpilot.core import state
from tests.hookutil import db, fixture, make_repo, run_hook, set_task, start_task, task_row, tool_payload

NO_FILE_PROMPT = "Fix the failing addition test."
GATE_OFF = {"BP_GATE": "0"}
NOTE_OFF = {"BP_NOTE": "0"}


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
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)  # a key would add a billing warning to SessionStart


def read_big(repo, use_id="toolu_r1", **ti):
    return tool_payload(repo, "PreToolUse", "Read", {"file_path": str(repo / "pkg" / "big.py"), **ti}, use_id)


def note_of(parsed):
    return parsed["hookSpecificOutput"]["additionalContext"]


@pytest.mark.parametrize("value, expected", [
    (None, True), ("", True), ("1", True), ("yes", True),
    ("False", False), (" 0 ", False), ("OFF", False), ("no", False),
])
def test_flag_parsing(value, expected, monkeypatch):
    """Only 0, false, off and no (any case, trimmed) switch a component off; unset, empty or anything else leaves it on.

    Covers: SPEC-NOLEAK, SPEC-DEFAULTS
    """
    if value is None:
        monkeypatch.delenv("BP_NOTE", raising=False)
    else:
        monkeypatch.setenv("BP_NOTE", value)
    assert state.flag_on("BP_NOTE") is expected


def test_default_flags_inject_note_and_act(repo, home):
    """With neither switch set, enforce mode adds the note and rewrites an unbounded Read, as before.

    Covers: SPEC-DEFAULTS, PDF-ARM-D
    """
    _, _, out = start_task(repo, home, NO_FILE_PROMPT)
    assert "BudgetPilot scope=" in note_of(out)
    set_task(home, scope=1)
    _, _, read = run_hook(read_big(repo), home)
    decision = read["hookSpecificOutput"]
    assert decision["permissionDecision"] == "allow" and decision["updatedInput"]["limit"] == 400


def test_note_off_adds_no_context(repo, home):
    """With BP_NOTE=0 nothing is added to the model's context: no scope line, no contract, zero note tokens.

    Covers: PDF-ARM-A, PDF-ARM-C
    """
    _, text, out = start_task(repo, home, NO_FILE_PROMPT, env_extra=NOTE_OFF)
    assert out is None and text == ""
    row = task_row(home)
    assert row["overhead_tokens_est"] == 0 and row["state"]["note_tokens_est"] == 0
    assert run_hook(fixture("SessionStart", repo), home, env_extra=NOTE_OFF)[1] == ""


def test_note_on_records_note_tokens(repo, home):
    """The estimated tokens of the note are stored with the task and equal its overhead right after the prompt.

    Covers: PDF-G-OVERHEAD
    """
    start_task(repo, home, NO_FILE_PROMPT)
    row = task_row(home)
    assert row["state"]["note_tokens_est"] > 0
    assert row["state"]["note_tokens_est"] == row["overhead_tokens_est"]


def test_gate_off_logs_would_and_does_not_act(repo, home):
    """With BP_GATE=0 the note is still injected, a Read is left alone, and the gate logs would_rewrite.

    Covers: PDF-ARM-A, PDF-ARM-B, PDF-G-INTERCEPTED
    """
    _, _, out = start_task(repo, home, NO_FILE_PROMPT, env_extra=GATE_OFF)
    assert "BudgetPilot scope=" in note_of(out)
    set_task(home, scope=1)
    _, text, read = run_hook(read_big(repo), home, env_extra=GATE_OFF)
    assert read is None and text == ""
    events = [tuple(row) for row in db(home).execute("SELECT verdict, rule FROM gate_events")]
    assert events == [("would_rewrite", "read_window")]


def test_gate_off_does_not_trim_bash_output(repo, home):
    """With BP_GATE=0 a noisy command result reaches the model untrimmed and is logged as not truncated.

    Covers: PDF-ARM-B, PDF-G-MODIFIED
    """
    start_task(repo, home, NO_FILE_PROMPT, env_extra=GATE_OFF)
    _, _, out = run_hook(fixture("PostToolUse__Bash__huge_output", repo), home, env_extra=GATE_OFF)
    assert out is None or "updatedToolOutput" not in out["hookSpecificOutput"]
    obs = db(home).execute("SELECT trimmed_tokens_est, truncated FROM tool_obs").fetchone()
    assert obs["truncated"] == 0 and obs["trimmed_tokens_est"] > 0


def test_note_off_keeps_gate_on(repo, home):
    """With BP_NOTE=0 the gate still rewrites an unbounded Read.

    Covers: PDF-ARM-C
    """
    start_task(repo, home, NO_FILE_PROMPT, env_extra=NOTE_OFF)
    set_task(home, scope=1)
    _, _, read = run_hook(read_big(repo), home, env_extra=NOTE_OFF)
    decision = read["hookSpecificOutput"]
    assert decision["permissionDecision"] == "allow" and decision["updatedInput"]["limit"] == 400
    assert tuple(db(home).execute("SELECT verdict, rule FROM gate_events").fetchone()) == ("rewrite", "read_window")
