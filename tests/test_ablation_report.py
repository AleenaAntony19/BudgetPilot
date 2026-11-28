"""Ablation report and the `bp ab ablate` command."""

import json

from budgetpilot.bench import ab, ablation
from tests.test_ablation_analysis import UNITS, blocks, run


def make_result(runs, mode="plan"):
    checks = ablation.manipulation_checks(runs)
    return {
        "experiment": "ablation_20261127_000000", "model": "haiku", "repeats": 1, "seed": 0,
        "arms": list(ablation.ABLATION_ARMS),
        "tasks": [{"id": t} for t in sorted({r["task_id"] for r in runs})],
        "provenance": {"git_commit": "a" * 40, "git_dirty": False, "task_file_sha256": "b" * 64,
                       "claude_version": "2.1.325 (Claude Code)", "allowed_tools": ab.ALLOWED_TOOLS, "python": "3.12"},
        "runs": runs, "scope_limits": {},
        "billing": {"mode": mode, "provider": "anthropic", "confidence": "high", "evidence": [], "source": "detected"},
        "analysis": ablation.analyse_ablation(runs), "checks": checks, "valid": ablation.experiment_valid(checks),
    }


def section(text, title):
    """The lines of one `## title` section."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(f"## {title}"))
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return lines[start + 1:end]


def test_report_has_pdf_table_sections_and_measured_numbers():
    """The report has the PDF's table, every required section and the measured numbers, and nothing invented.

    Covers: PDF-M-TOKENS, PDF-M-COST, PDF-M-SUCCESS, PDF-M-TOOLS, PDF-G-INTERCEPTED, PDF-G-MODIFIED, PDF-G-BUDGET,
    PDF-G-OVERHEAD, PDF-NONADD, SPEC-NOPDFNUMBERS
    """
    text = ablation.render_ablation(make_result(blocks(["t1", "t2", "t3", "t4"])))
    for needle in ("| Arm | Total tokens | Savings vs baseline |", "| A: baseline | 110 | 0.0% |", "B: note", "C: gate",
                   "D: both", "Interaction", "## Manipulation checks", "## Gate behaviour", "## Held-out tasks",
                   "## Per task", "## Setup", "## Every run", "## Caveats", "-20.0%", "-5.0%", "-24.0%", "+1.0"):
        assert needle in text, needle
    tells_us = "\n".join(section(text, "What this tells us"))
    assert "Scope note alone" in tells_us and "-20.0%" in tells_us and "Interaction" in tells_us
    for forbidden in ("hypothetical", "7,500", "6,800", "10,000"):
        assert forbidden not in text, forbidden
    assert text.index("## Result") < text.index("## Arms") < text.index("## Gate behaviour") < text.index(
        "## Manipulation checks") < text.index("## Setup") < text.index("## Every run") < text.index("## Caveats")


def test_caveats_state_the_limits():
    """The caveats name the limits a reader needs: observe baseline, one model, headless runs, latency, API-equivalent cost.

    Covers: SPEC-NOPDFNUMBERS
    """
    caveats = "\n".join(section(ablation.render_ablation(make_result(blocks(["t1", "t2"]))), "Caveats")).lower()
    for needle in ("baseline arm still runs the hooks", "one model", "synthetic", "bp_hitl=0", "pretooluse only",
                   "api-equivalent"):
        assert needle in caveats, needle


def test_invalid_experiment_banner():
    """A failed manipulation check puts an INVALID banner on the very first line.

    Covers: SPEC-VALID
    """
    runs = blocks(["t1", "t2"])
    runs[0]["hooks"]["note_tokens_est"] = 5  # a baseline run that carried note tokens
    text = ablation.render_ablation(make_result(runs))
    assert "INVALID" in text.splitlines()[0]
    assert "note_off_in_baseline_and_gate" in text.splitlines()[0]
    assert "INVALID" not in ablation.render_ablation(make_result(blocks(["t1", "t2"])))


def test_no_dollar_figures_for_plan_billing():
    """Plan-billed sessions show no dollar figures; API-billed ones show them labelled as an estimate.

    Covers: PDF-M-COST
    """
    runs = blocks(["t1", "t2"])
    plan = ablation.render_ablation(make_result(runs, mode="plan"))
    assert "$" not in plan and "not billed per token" in plan
    api = ablation.render_ablation(make_result(runs, mode="api"))
    assert "$0.0010" in api and "API-equivalent estimate" in api


def test_held_out_row_is_separate():
    """Held-out tasks stay out of the headline contrasts and appear in their own section.

    Covers: SPEC-HELDOUT
    """
    held = {**UNITS, "note": 900, "gate": 1000, "both": 900}
    text = ablation.render_ablation(make_result(blocks(["t1", "t2"]) + blocks(["h1", "h2"], held, held_out=True)))
    result_section, held_section = "\n".join(section(text, "Result")), "\n".join(section(text, "Held-out tasks"))
    assert "-20.0%" in result_section and "-10.0%" not in result_section
    assert "-10.0%" in held_section and "-20.0%" not in held_section


def test_report_command_rebuilds_the_same_markdown(tmp_path):
    """Rebuilding a report from its saved JSON gives the same Markdown, byte for byte.

    Covers: SPEC-REPRO
    """
    result = make_result(blocks(["t1", "t2", "t3"]))
    written = ablation.write_ablation_outputs(result, tmp_path / "out", tmp_path / "ABLATION.md")
    assert json.loads(open(written["json"]).read())["experiment"] == result["experiment"]
    original = (tmp_path / "ABLATION.md").read_text()
    assert ablation.main_ablation("report", report_json=written["json"], report_md=str(tmp_path / "again.md"),
                                  out=lambda _: None) == 0
    assert (tmp_path / "again.md").read_text() == original


def test_report_lists_every_run():
    """The 'Every run' appendix has one row per run, with the fields a reader needs and any error text.

    Covers: SPEC-EVERYRUN
    """
    runs = blocks(["t1", "t2", "t3", "t4", "t5", "t6"])
    assert len(runs) == 24
    next(r for r in runs if r["task_id"] == "t3" and r["arm"] == "gate").update(error="timed out after 600s")
    rows = [line for line in section(ablation.render_ablation(make_result(runs)), "Every run") if line.startswith("|")]
    header, _, body = rows[0], rows[1], rows[2:]
    for column in ("Task", "Arm", "Repeat", "Result", "Billing units", "Total tokens", "Tool calls", "Acting gate events",
                   "Wall (s)", "Error"):
        assert column in header, column
    assert len(body) == 24
    assert sum("timed out after 600s" in row for row in body) == 1
    assert any(row.startswith("| t1 | baseline | 0 | pass | 1,000 | 110 | 5 | 0 | 10 |") for row in body)


def test_ablate_needs_confirmation_and_states_run_count(monkeypatch, capsys):
    """Without --yes and without a terminal, the command states the session count and quota warning, and starts nothing.

    Covers: SPEC-TASKS
    """
    from budgetpilot import cc_cli
    from budgetpilot.cli import main

    monkeypatch.setattr(cc_cli, "find_claude", lambda: "/bin/true")
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)

    def must_not_run(*args, **kwargs):
        raise AssertionError("a session was started without confirmation")

    monkeypatch.setattr(ablation, "run_ablation", must_not_run)
    assert main(["ab", "ablate", "--task", "t1_discount", "--repeats", "2"]) == 1
    out = capsys.readouterr().out
    assert "starts 8 real Claude Code sessions" in out and "plan's quota" in out and "Re-run with --yes" in out


def test_ablate_report_command_is_wired(tmp_path):
    """`bp ab ablate-report` rebuilds a report from a saved result.

    Covers: SPEC-REPRO
    """
    from budgetpilot.cli import main

    result = make_result(blocks(["t1", "t2", "t3"]))
    written = ablation.write_ablation_outputs(result, tmp_path / "out", None)
    assert main(["ab", "ablate-report", written["json"], "--report-md", str(tmp_path / "r.md")]) == 0
    assert "## Caveats" in (tmp_path / "r.md").read_text()


def test_single_arm_run_saves_its_json_for_the_record(tmp_path, monkeypatch):
    """A baseline-only run (the solvability check) has no report, but its runs are still saved as JSON.

    Covers: SPEC-EVERYRUN
    """
    from budgetpilot import cc_cli

    monkeypatch.setattr(cc_cli, "find_claude", lambda: "/bin/true")
    only = [r for r in blocks(["t1_discount", "t2_cart_quantity"]) if r["arm"] == "baseline"]
    fake = {"experiment": "ablation_20261127_111111", "model": "haiku", "repeats": 1, "seed": 0, "arms": ["baseline"],
            "tasks": [{"id": "t1_discount"}], "runs": only, "provenance": {}}
    monkeypatch.setattr(ablation, "run_ablation", lambda *a, **k: fake)
    lines = []
    assert ablation.main_ablation("run", task_ids=["t1_discount"], arms=["baseline"], repeats=1, yes=True,
                                  out_dir=str(tmp_path), report_md=str(tmp_path / "never.md"), out=lines.append) == 0
    saved = json.loads((tmp_path / "ablation_20261127_111111.json").read_text())
    assert len(saved["runs"]) == 2 and not (tmp_path / "never.md").exists()
    assert any("passed 1/1" in line for line in lines)


def test_an_annotation_is_shown_in_the_report_and_the_record():
    """A note attached to a saved result (for example that it was superseded) appears at the top of its report.

    Covers: SPEC-VALID
    """
    from budgetpilot.bench import testlog

    result = make_result(blocks(["t1", "t2"]))
    result["annotation"] = "Superseded: hooks fired twice in these sessions."
    lines = ablation.render_ablation(result).splitlines()
    assert lines[0].startswith("> **Note:**") and "Superseded: hooks fired twice" in lines[0]
    assert "ablation_pilot_x" in testlog.render_record_html([], [{**result, "_name": "ablation_pilot_x"}], [])
    assert "Superseded: hooks fired twice" in testlog.render_record_html([], [{**result, "_name": "x"}], [])
