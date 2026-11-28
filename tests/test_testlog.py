"""Test recorder: JUnit parsing, docstring purposes, checkpoint comparison, coverage matrix, reports."""

import json
from pathlib import Path
import textwrap

import pytest
import yaml

from budgetpilot.bench import testlog

JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites name="pytest tests"><testsuite name="pytest" errors="1" failures="1" skipped="1" tests="5" time="0.5">
<testcase classname="tests.test_a" name="test_ok" time="0.010" />
<testcase classname="tests.test_a" name="test_bad" time="0.020"><failure message="assert 1 == 2">E   assert 1 == 2</failure></testcase>
<testcase classname="tests.test_a" name="test_skip" time="0.000"><skipped type="pytest.skip" message="why">why</skipped></testcase>
<testcase classname="tests.test_a" name="test_err" time="0.030"><error message="failed on setup with &quot;RuntimeError: x&quot;">E   RuntimeError: x</error></testcase>
<testcase classname="tests.test_a.TestC" name="test_m[1]" time="0.040" />
</testsuite></testsuites>
"""


def _t(test_id, outcome="passed", covers=(), message="", purpose=""):
    file, _, name = test_id.partition("::")
    return {"id": test_id, "file": file, "name": name, "outcome": outcome, "duration_s": 0.01,
            "message": message, "purpose": purpose, "covers": list(covers)}


def _summary(label, seq, tests, exit_code=0):
    counts = {k: sum(1 for t in tests if t["outcome"] == k) for k in ("passed", "failed", "error", "skipped")}
    counts["total"] = len(tests)
    return {"label": label, "seq": seq, "timestamp_utc": "2026-11-27T00:00:00Z", "git_commit": "abc1234",
            "git_dirty": False, "python": "3.12", "platform": "linux", "pytest_version": "9",
            "exit_code": exit_code, "counts": counts, "duration_s": 1.5, "tests": tests}


def test_parse_junit(tmp_path):
    """Reads outcomes, durations, messages and ids from a JUnit file.

    Covers: SPEC-RECORD
    """
    path = tmp_path / "junit.xml"
    path.write_text(JUNIT)
    tests = testlog.parse_junit(path)
    assert [t["outcome"] for t in tests] == ["passed", "failed", "skipped", "error", "passed"]
    assert tests[0]["id"] == "tests/test_a.py::test_ok" and tests[0]["duration_s"] == 0.010
    assert tests[1]["message"] == "assert 1 == 2" and "RuntimeError" in tests[3]["message"]
    assert tests[4]["id"] == "tests/test_a.py::TestC::test_m[1]" and tests[4]["file"] == "tests/test_a.py"


def test_parse_junit_names_a_module_level_skip(tmp_path):
    """A module skipped at collection time (empty classname) is recorded under its file, not as 'unknown'.

    Covers: SPEC-RECORD
    """
    path = tmp_path / "junit.xml"
    path.write_text('<testsuites><testsuite name="pytest" tests="1">'
                    '<testcase classname="" name="tests.test_model" time="0.000">'
                    '<skipped type="pytest.skip" message="collection skipped">x</skipped></testcase>'
                    '</testsuite></testsuites>')
    [test] = testlog.parse_junit(path)
    assert (test["id"], test["file"], test["outcome"]) == ("tests/test_model.py::(module)", "tests/test_model.py",
                                                           "skipped")


def test_test_purposes_reads_docstrings_without_importing(tmp_path):
    """Reads a test's purpose and Covers ids from its docstring without importing the module.

    Covers: SPEC-RECORD
    """
    (tmp_path / "test_x.py").write_text(textwrap.dedent('''
        raise RuntimeError("must not be imported")

        def test_one():
            """Checks X.

            Covers: R1, R2
            """

        def test_two():
            pass

        class TestK:
            def test_three(self):
                """Checks Z."""
    '''))
    found = testlog.test_purposes(tmp_path)
    assert found["test_x.py::test_one"] == {"purpose": "Checks X.", "covers": ["R1", "R2"]}
    assert found["test_x.py::test_two"] == {"purpose": "", "covers": []}
    assert found["test_x.py::TestK::test_three"] == {"purpose": "Checks Z.", "covers": []}


def test_compare_checkpoints():
    """Lists tests added, removed, newly failing and newly passing between two checkpoints.

    Covers: SPEC-RECORD
    """
    before = _summary("a", 1, [_t("f.py::t1"), _t("f.py::t2"), _t("f.py::t3", "failed"), _t("f.py::t4")])
    after = _summary("b", 2, [_t("f.py::t1", "error"), _t("f.py::t3"), _t("f.py::t4"), _t("f.py::t5")])
    assert testlog.compare(before, after) == {
        "added": ["f.py::t5"], "removed": ["f.py::t2"], "regressed": ["f.py::t1"], "fixed": ["f.py::t3"]}


def test_coverage_matrix_statuses_and_unknown_ids():
    """Marks each requirement covered and passing, covered but failing, or uncovered, and reports unknown ids.

    Covers: SPEC-RECORD
    """
    requirements = [{"id": "R1", "text": "one", "source": "pdf"}, {"id": "R2", "text": "two", "source": "pdf"},
                    {"id": "R3", "text": "three", "source": "spec"}]
    tests = [_t("f.py::a", covers=["R1"]), _t("f.py::b", "failed", covers=["R2", "R9"]),
             _t("f.py::c", covers=["R2"])]
    matrix, unknown = testlog.coverage_matrix(requirements, tests)
    by_id = {row["id"]: row for row in matrix}
    assert by_id["R1"]["status"] == "covered_passing" and by_id["R1"]["tests"] == ["f.py::a"]
    assert by_id["R2"]["status"] == "covered_failing" and by_id["R2"]["tests"] == ["f.py::b", "f.py::c"]
    assert by_id["R3"]["status"] == "uncovered" and by_id["R3"]["tests"] == []
    assert unknown == ["R9"]


def test_render_html_is_self_contained_and_escapes():
    """The HTML report lists every test, shows totals, links nothing external and escapes failure messages.

    Covers: SPEC-RECORD
    """
    evil = "<script>alert(1)</script>"
    tests = [_t("f.py::a", purpose="Checks a."), _t("f.py::b", "failed", message=evil)]
    summary = _summary("task-1", 2, tests, exit_code=1)
    diff = testlog.compare(_summary("base", 1, [_t("f.py::a")]), summary)
    matrix, _ = testlog.coverage_matrix([{"id": "R1", "text": "one", "source": "pdf"}], tests)
    page = testlog.render_html(summary, diff, matrix)
    for needle in ("f.py::a", "f.py::b", "task-1", "Checks a.", "R1", "1 passed", "1 failed"):
        assert needle in page, needle
    assert "http://" not in page and "https://" not in page and "<script" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page


@pytest.fixture
def work(tmp_path):
    """A scratch project with one passing and one failing test."""
    root = tmp_path / "proj"
    (root / "tests").mkdir(parents=True)
    (root / "tests" / "test_s.py").write_text(
        'def test_good():\n    """Good one.\n\n    Covers: R1\n    """\n\n\ndef test_bad():\n    assert 1 == 2\n')
    (root / "reqs.yaml").write_text(yaml.safe_dump([{"id": "R1", "text": "one", "source": "pdf"}]))
    return root


def test_run_creates_numbered_checkpoints(work, tmp_path):
    """Each run writes a numbered checkpoint folder with the raw record and a report, keeping pytest's exit code.

    Covers: SPEC-RECORD
    """
    out = tmp_path / "out"
    first = testlog.run_checkpoint("a", out, "tests", requirements=work / "reqs.yaml", cwd=work)
    second = testlog.run_checkpoint("b", out, "tests", requirements=work / "reqs.yaml", cwd=work)
    assert (first["seq"], second["seq"]) == (1, 2)
    for folder in ("001_a", "002_b"):
        for name in ("junit.xml", "pytest.log", "summary.json", "report.html"):
            assert (out / folder / name).is_file(), (folder, name)
    saved = json.loads((out / "001_a" / "summary.json").read_text())
    assert saved["exit_code"] != 0
    assert {k: saved["counts"][k] for k in ("passed", "failed", "total")} == {"passed": 1, "failed": 1, "total": 2}
    bad = next(t for t in saved["tests"] if t["name"] == "test_bad")
    assert "assert 1 == 2" in bad["message"]
    good = next(t for t in saved["tests"] if t["name"] == "test_good")
    assert good["purpose"] == "Good one." and good["covers"] == ["R1"]
    assert isinstance(saved["git_commit"], str) and isinstance(saved["git_dirty"], bool)
    assert "Changes since" in (out / "002_b" / "report.html").read_text()


def test_cli_run_and_build_exit_codes(work, tmp_path, monkeypatch):
    """The run command exits with pytest's code and the build command succeeds.

    Covers: SPEC-RECORD
    """
    monkeypatch.chdir(work)
    out = tmp_path / "out"
    assert testlog.main(["run", "--label", "c", "--out", str(out), "--requirements", "reqs.yaml"]) == 1
    assert testlog.main(["build", "--out", str(out), "--results", str(tmp_path / "res"),
                         "--log", str(tmp_path / "TEST_LOG.md")]) == 0
    assert (tmp_path / "TEST_LOG.md").is_file()


def test_build_indexes_checkpoints_and_experiments(tmp_path):
    """The index and log list every checkpoint in order, a pass-count trend, and every experiment.

    Covers: SPEC-RECORD
    """
    out, results = tmp_path / "tests_out", tmp_path / "results"
    for seq, label, tests in ((1, "baseline", [_t("f.py::a"), _t("f.py::b")]),
                              (2, "task-1", [_t("f.py::a"), _t("f.py::b", "failed"), _t("f.py::c")])):
        folder = out / f"{seq:03d}_{label}"
        folder.mkdir(parents=True)
        (folder / "summary.json").write_text(json.dumps(_summary(label, seq, tests)))
    results.mkdir()
    (results / "ablation_x.json").write_text(json.dumps({"experiment": "x", "valid": True, "analysis": {"blocks": 12}}))
    (results / "ablation_pilot_y.json").write_text(
        json.dumps({"experiment": "y", "valid": False, "analysis": {"blocks": 5}}))
    log = tmp_path / "TEST_LOG.md"
    testlog.build_all(out, results, log)
    text = log.read_text()
    assert text.index("baseline") < text.index("task-1")
    assert "ablation_x" in text and "12 blocks" in text and "ablation_pilot_y" in text and "5 blocks" in text
    assert "INVALID" in text
    (results / "ablation_pilot_solvability_z.json").write_text(json.dumps({"experiment": "z", "runs": []}))
    testlog.build_all(out, results, log)
    assert "`ablation_pilot_solvability_z`: single-arm run, no analysis" in log.read_text()
    page = (out / "index.html").read_text()
    assert "001_baseline" in page and "002_task-1" in page and "2 passed" in page and "1 failed" in page


def test_requirements_file_is_valid():
    """The shared requirements list loads, has unique ids and non-empty text and source.

    Covers: SPEC-RECORD
    """
    entries = yaml.safe_load((Path(__file__).parent / "requirements.yaml").read_text())
    ids = [e["id"] for e in entries]
    assert len(ids) == len(set(ids)) and len(ids) >= 25
    assert all(e["text"].strip() and e["source"].strip() for e in entries)
    for needed in ("PDF-ARM-A", "PDF-NONADD", "SPEC-RECORD", "SPEC-PDF"):
        assert needed in ids


# Requirements whose covering test arrives in a later plan task (none left).
PENDING_TESTS = set()


def test_every_requirement_is_covered_by_a_test():
    """Every requirement id is named on a Covers line of some test, and no Covers line names an unknown id.

    Covers: SPEC-RECORD
    """
    root = Path(__file__).parent
    purposes = testlog.test_purposes(root, base=root.parent)
    covered = {c for info in purposes.values() for c in info["covers"]}
    known = {e["id"] for e in yaml.safe_load((root / "requirements.yaml").read_text())}
    assert known - covered - PENDING_TESTS == set()
    assert covered - known == set()


# ============================================================ the final PDF record
import re  # noqa: E402
import stat  # noqa: E402


def _history():
    """Four checkpoints: b is added in the second, fails in the third and is fixed in the fourth; c always fails."""
    a, b, c = "f.py::a", "f.py::b", "f.py::c"
    return [
        _summary("baseline", 1, [_t(a, purpose="Checks a.", covers=["R1"]), _t(c, "failed", message="boom c")]),
        _summary("task-1", 2, [_t(a), _t(b, purpose="Checks b.", covers=["R2"]), _t(c, "failed", message="boom c")]),
        _summary("task-2", 3, [_t(a), _t(b, "failed", message="b broke"), _t(c, "failed", message="boom c")]),
        _summary("task-3", 4, [_t(a), _t(b), _t(c, "failed", message="boom c"), _t("g.py::d", "skipped")]),
    ]


def _experiment():
    from tests.test_ablation_report import make_result
    from tests.test_ablation_analysis import blocks

    result = make_result(blocks(["t1", "t2"]))
    result["_name"] = "ablation_pilot_x"
    return result


def _record():
    history = _history()
    matrix, _ = testlog.coverage_matrix([{"id": "R1", "text": "one", "source": "pdf"}, {"id": "R2", "text": "two",
                                                                                        "source": "pdf"}],
                                        history[-1]["tests"])
    return testlog.render_record_html(history, [_experiment()], matrix)


def _row(page, test_id):
    return re.search(r'<tr[^>]*data-id="%s"[^>]*>(.*?)</tr>' % re.escape(test_id), page, re.S).group(1)


def test_record_html_lists_every_test_with_history():
    """One row per distinct test across all checkpoints, with a mark per checkpoint and where it first appeared.

    Covers: SPEC-PDF
    """
    page = _record()
    assert re.findall(r'data-id="([^"]+)"', page) == ["f.py::a", "f.py::b", "f.py::c", "g.py::d"]
    marks = {tid: re.findall(r'<td class="mark \w+">([PFES-])</td>', _row(page, tid))
             for tid in ("f.py::a", "f.py::b", "f.py::c", "g.py::d")}
    assert marks == {"f.py::a": list("PPPP"), "f.py::b": list("-PFP"), "f.py::c": list("FFFF"),
                     "g.py::d": list("---S")}
    assert "task-1" in _row(page, "f.py::b") and "baseline" in _row(page, "f.py::a") and "Checks b." in _row(
        page, "f.py::b")
    for label in ("baseline", "task-1", "task-2", "task-3"):
        assert label in page


def test_record_html_has_all_sections_and_every_run_row():
    """The record has the cover, contents, summary trend, coverage, failures, checkpoint log and experiments.

    Covers: SPEC-PDF, SPEC-EVERYRUN
    """
    page = _record()
    for heading in ("id=\"cover\"", "Contents", "Summary", "Requirement coverage", "Every test",
                    "Failures and errors seen", "Checkpoint log", "Experiments", "Environment and how to reproduce",
                    "ablation_pilot_x", "Manipulation checks"):
        assert heading in page, heading
    assert len(re.findall(r'<tr class="run">', page)) == 8
    assert "4 checkpoints" in page and "1 experiment" in page
    assert "<details" not in page


def test_record_html_shows_failures_seen_with_their_outcome():
    """A test that failed and was fixed shows both; a test that never recovered is marked still failing.

    Covers: SPEC-PDF
    """
    page = _record()
    failures = page[page.index('<h2 id="failures">'):page.index('<h2 id="checkpoint-log">')]
    assert "b broke" in failures and "fixed at task-3" in failures
    assert "boom c" in failures and "still failing" in failures
    assert failures.count("boom c") == 1  # listed once, not once per checkpoint


def test_record_html_is_self_contained_and_escapes():
    """The record links nothing external, has no scripts, and escapes text taken from test messages.

    Covers: SPEC-PDF
    """
    history = _history()
    history[2]["tests"][1]["message"] = "<script>alert(1)</script>"
    page = testlog.render_record_html(history, [], [])
    assert "http://" not in page and "https://" not in page and "<script" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page


def _stub_browser(tmp_path):
    stub = tmp_path / "fake-chrome"
    stub.write_text('#!/bin/sh\necho "$@" > "%s"\nfor a in "$@"; do case "$a" in --print-to-pdf=*) '
                    'echo "%%PDF-1.4" > "${a#--print-to-pdf=}";; esac; done\n' % (tmp_path / "args.txt"))
    stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
    return stub


def test_html_to_pdf_calls_the_browser_headless(tmp_path, monkeypatch):
    """The conversion runs the chosen browser headless with --print-to-pdf and reports success when the file exists.

    Covers: SPEC-PDF
    """
    monkeypatch.setenv("BP_CHROME_BIN", str(_stub_browser(tmp_path)))
    html_path, pdf_path = tmp_path / "r.html", tmp_path / "r.pdf"
    html_path.write_text("<html></html>")
    assert testlog.html_to_pdf(html_path, pdf_path) is True
    args = (tmp_path / "args.txt").read_text()
    assert "--headless" in args and f"--print-to-pdf={pdf_path}" in args and "--no-pdf-header-footer" in args
    assert html_path.resolve().as_uri() in args and pdf_path.is_file()


def test_html_to_pdf_without_a_browser_keeps_the_html_and_says_so(tmp_path, monkeypatch, capsys):
    """With no browser available it returns False, leaves the HTML in place and says how to print it by hand.

    Covers: SPEC-PDF
    """
    monkeypatch.delenv("BP_CHROME_BIN", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    html_path = tmp_path / "r.html"
    html_path.write_text("<html></html>")
    assert testlog.html_to_pdf(html_path, tmp_path / "r.pdf") is False
    out = capsys.readouterr().out
    assert html_path.is_file() and "print" in out.lower() and str(html_path) in out


def test_summary_records_the_branch(work, tmp_path):
    """A checkpoint summary names the git branch, so the cover page can show it.

    Covers: SPEC-PDF
    """
    summary = testlog.run_checkpoint("a", tmp_path / "out", "tests", cwd=work)
    assert isinstance(summary["git_branch"], str) and summary["git_branch"]


def test_cli_pdf_builds_the_html_and_the_pdf(tmp_path, monkeypatch):
    """The pdf command reads checkpoints and experiments from disk and writes the HTML and the PDF.

    Covers: SPEC-PDF
    """
    monkeypatch.setenv("BP_CHROME_BIN", str(_stub_browser(tmp_path)))
    checkpoints, results = tmp_path / "tests_out", tmp_path / "results"
    for summary in _history():
        folder = checkpoints / f"{summary['seq']:03d}_{summary['label']}"
        folder.mkdir(parents=True)
        (folder / "summary.json").write_text(json.dumps(summary))
    results.mkdir()
    experiment = _experiment()
    (results / "ablation_pilot_x.json").write_text(json.dumps(experiment))
    reqs = tmp_path / "reqs.yaml"
    reqs.write_text(yaml.safe_dump([{"id": "R1", "text": "one", "source": "pdf"}]))
    pdf = tmp_path / "ABLATION_TEST_RECORD.pdf"
    assert testlog.main(["pdf", "--out", str(pdf), "--checkpoints", str(checkpoints), "--results", str(results),
                         "--requirements", str(reqs), "--log", str(tmp_path / "TEST_LOG.md")]) == 0
    assert pdf.is_file() and pdf.with_suffix(".html").is_file()
    assert "f.py::b" in pdf.with_suffix(".html").read_text()


def test_record_lists_voided_runs_and_counts_tool_calls_from_the_transcript():
    """An experiment's page names every run that was set aside and why, and shows the transcript's tool-call count.

    Covers: SPEC-PDF, SPEC-EVERYRUN
    """
    result = _experiment()
    result["voided"] = [{"reason": "network outage (ENOTFOUND)", "voided_at": "2026-11-28T00:50:00",
                         "run": {**result["runs"][0], "task_id": "t_gone", "error": "API unreachable: down"}}]
    result["runs"][1]["tool_calls_attempted"] = 41
    result["runs"][1]["hooks"]["tool_calls"] = 99
    page = testlog.render_record_html([], [result], [])
    voided = page[page.index("Voided runs"):]
    assert "t_gone" in voided and "network outage (ENOTFOUND)" in voided and "API unreachable: down" in voided
    assert "<td>41</td>" in page and "<td>99</td>" not in page
    assert "Voided runs" not in testlog.render_record_html([], [_experiment()], [])
