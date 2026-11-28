"""
Test recorder: runs the test suite, saves a numbered checkpoint and builds reports.

    python -m budgetpilot.bench.testlog run --label baseline [-- <extra pytest args>]
    python -m budgetpilot.bench.testlog build

A checkpoint is a folder `docs/results/tests/<NNN>_<label>/` holding the raw
JUnit XML, the pytest log, `summary.json` and a self-contained `report.html`.
Every new test documents itself in its docstring: a first line saying what it
checks, then a line `Covers: ID, ID` naming ids from `tests/requirements.yaml`.
The coverage matrix maps those ids to tests and outcomes.

Standard library plus PyYAML only. Test modules are read with `ast`, never imported.
"""

from __future__ import annotations

import argparse
import ast
import datetime
import html
import importlib.metadata
import json
import platform
import os
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

DEFAULT_OUT = Path("docs/results/tests")
DEFAULT_RESULTS = Path("docs/results")
DEFAULT_LOG = Path("docs/TEST_LOG.md")
DEFAULT_REQUIREMENTS = Path("tests/requirements.yaml")
OUTCOMES = ("passed", "failed", "error", "skipped")
LETTER = {"passed": "P", "failed": "F", "error": "E", "skipped": "S"}
# Paths whose changes never make the tree "dirty" for a checkpoint (the recorder's own output).
DIRTY_IGNORE = ("docs/results/tests", "docs/TEST_LOG.md", ".superpowers")
COVERS_LINE = re.compile(r"^\s*Covers:\s*(.+?)\s*$", re.MULTILINE)
CHECKPOINT_DIR = re.compile(r"^(\d{3})_(.+)$")


# ------------------------------------------------------------------ parsing
def _split_classname(classname: str) -> Tuple[str, List[str]]:
    """JUnit gives `tests.test_a.TestC`: the file is everything before the first capitalised part."""
    parts = classname.split(".") if classname else []
    index = next((i for i, part in enumerate(parts) if part[:1].isupper()), len(parts))
    file = "/".join(parts[:index]) + ".py" if parts[:index] else "unknown"
    return file, parts[index:]


def parse_junit(path: Path) -> List[Dict[str, Any]]:
    """One dict per test: id, file, name, outcome, duration_s, message, detail."""
    tests = []
    for case in ET.parse(path).getroot().iter("testcase"):
        file, classes = _split_classname(case.get("classname", ""))
        name = case.get("name", "")
        if not case.get("classname") and re.fullmatch(r"\w+(\.\w+)+", name):
            # a module skipped at collection time: pytest names the module, not a test
            file, classes, name = name.replace(".", "/") + ".py", [], "(module)"
        outcome, message, detail = "passed", "", ""
        for tag, mapped in (("failure", "failed"), ("error", "error"), ("skipped", "skipped")):
            element = case.find(tag)
            if element is not None:
                outcome = mapped
                detail = (element.text or "").strip()[:2000]
                first_line = detail.splitlines()[0] if detail else ""
                message = element.get("message") or first_line
                break
        tests.append({"id": "::".join([file, *classes, name]), "file": file, "name": name, "outcome": outcome,
                      "duration_s": float(case.get("time") or 0.0), "message": message, "detail": detail})
    return tests


def test_purposes(tests_dir: Path, base: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    """`file::name` -> {"purpose", "covers"} from docstrings, read with ast. Keys are relative to `base`."""
    tests_dir = Path(tests_dir)
    base = Path(base) if base is not None else tests_dir
    found: Dict[str, Dict[str, Any]] = {}
    for path in sorted(tests_dir.rglob("test_*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeDecodeError):
            continue
        try:
            rel = path.relative_to(base).as_posix()
        except ValueError:
            rel = path.name

        def record(key: str, node: ast.AST) -> None:
            doc = ast.get_docstring(node) or ""
            covers = [c.strip() for m in COVERS_LINE.findall(doc) for c in m.split(",") if c.strip()]
            purpose = " ".join(COVERS_LINE.sub("", doc).split())
            found[key] = {"purpose": purpose, "covers": covers}

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                record(f"{rel}::{node.name}", node)
            elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test"):
                        record(f"{rel}::{node.name}::{item.name}", item)
    return found


def _base_id(test_id: str) -> str:
    return re.sub(r"\[.*\]$", "", test_id)


# ------------------------------------------------------------------ comparison and coverage
def compare(previous: Dict[str, Any], current: Dict[str, Any]) -> Dict[str, List[str]]:
    before = {t["id"]: t["outcome"] for t in previous["tests"]}
    after = {t["id"]: t["outcome"] for t in current["tests"]}
    bad = ("failed", "error")
    return {
        "added": sorted(set(after) - set(before)),
        "removed": sorted(set(before) - set(after)),
        "regressed": sorted(i for i in after if before.get(i) == "passed" and after[i] in bad),
        "fixed": sorted(i for i in after if before.get(i) in bad and after[i] == "passed"),
    }


def coverage_matrix(requirements: List[Dict[str, str]],
                    tests: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[str]]:
    known = {r["id"] for r in requirements}
    matrix = []
    for req in requirements:
        covering = [t for t in tests if req["id"] in (t.get("covers") or [])]
        outcomes = {t["outcome"] for t in covering}
        if outcomes & {"failed", "error"}:
            status = "covered_failing"
        elif "passed" in outcomes:
            status = "covered_passing"
        else:
            status = "uncovered"
        matrix.append({"id": req["id"], "text": req["text"], "source": req["source"],
                       "tests": [t["id"] for t in covering], "status": status})
    unknown = sorted({c for t in tests for c in (t.get("covers") or []) if c not in known})
    return matrix, unknown


# ------------------------------------------------------------------ rendering
CSS = """
body{font:14px/1.45 system-ui,sans-serif;margin:24px;color:#1b1f23;max-width:1200px}
h1{margin:0 0 4px}h2{margin-top:28px;border-bottom:1px solid #d0d7de;padding-bottom:4px}
table{border-collapse:collapse;width:100%;margin:8px 0}th,td{border:1px solid #d0d7de;padding:4px 8px;text-align:left;vertical-align:top}
th{background:#f6f8fa}.meta{color:#57606a}.b{display:inline-block;min-width:1.4em;text-align:center;border-radius:3px;
color:#fff;font-weight:700;padding:0 4px}.P{background:#1a7f37}.F{background:#cf222e}.E{background:#bc4c00}.S{background:#6e7781}
.uncovered td{background:#fff1e5}.covered_failing td{background:#ffebe9}pre{white-space:pre-wrap;background:#f6f8fa;padding:8px}
details{margin:6px 0}summary{cursor:pointer;font-weight:600}code{font-size:12px}
@media print{body{margin:8mm}details{display:block}}
"""


def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


def counts_text(c: Dict[str, int]) -> str:
    return f"{c['passed']} passed, {c['failed']} failed, {c['error']} errors, {c['skipped']} skipped (of {c['total']})"


def _badge(outcome: str) -> str:
    return f'<span class="b {LETTER[outcome]}">{LETTER[outcome]}</span>'


def _diff_section(title: str, diff: Optional[Dict[str, List[str]]]) -> str:
    if diff is None:
        return ""
    rows = "".join(f"<tr><th>{_e(k)}</th><td>{len(diff[k])}</td><td>{_e(', '.join(diff[k][:60]))}"
                   f"{' …' if len(diff[k]) > 60 else ''}</td></tr>" for k in ("added", "removed", "regressed", "fixed"))
    return f"<h3>{_e(title)}</h3><table>{rows}</table>"


def render_html(summary: Dict[str, Any], diff: Optional[Dict[str, List[str]]], matrix: List[Dict[str, Any]],
                baseline_diff: Optional[Dict[str, List[str]]] = None) -> str:
    """One checkpoint as a self-contained page: no external links, no scripts."""
    tests = summary["tests"]
    parts = [
        f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{_e(summary['label'])}</title>"
        f"<style>{CSS}</style></head><body>",
        f"<h1>Test checkpoint {summary['seq']:03d}: {_e(summary['label'])}</h1>",
        f"<p class='meta'>{_e(summary['timestamp_utc'])} · commit {_e(summary['git_commit'])}"
        f"{' (uncommitted changes)' if summary['git_dirty'] else ''} · Python {_e(summary['python'])} · "
        f"pytest {_e(summary['pytest_version'])} · {_e(summary['platform'])}</p>",
        f"<h2>Totals</h2><p><b>{_e(counts_text(summary['counts']))}</b> in {summary['duration_s']:.1f} s "
        f"· pytest exit code {summary['exit_code']}</p>",
        "<h2>Changes</h2>",
        _diff_section("Changes since previous checkpoint", diff) or "<p>No earlier checkpoint.</p>",
        _diff_section("Changes since baseline", baseline_diff),
        "<h2>Requirement coverage</h2>",
    ]
    if matrix:
        parts.append("<table><tr><th>Requirement</th><th>Status</th><th>Text</th><th>Tests</th></tr>")
        for row in matrix:
            parts.append(f"<tr class='{row['status']}'><td>{_e(row['id'])}</td><td>{_e(row['status'])}</td>"
                         f"<td>{_e(row['text'])}</td><td>{len(row['tests'])}</td></tr>")
        parts.append("</table>")
    else:
        parts.append("<p>No requirements list.</p>")
    bad = [t for t in tests if t["outcome"] in ("failed", "error")]
    parts.append(f"<h2>Failing and erroring tests ({len(bad)})</h2>")
    for t in bad:
        parts.append(f"<p>{_badge(t['outcome'])} <code>{_e(t['id'])}</code><br>{_e(t['message'])}</p>"
                     f"<pre>{_e(t.get('detail', ''))}</pre>")
    parts.append(f"<h2>Every test ({len(tests)})</h2>")
    by_file: Dict[str, List[Dict[str, Any]]] = {}
    for t in tests:
        by_file.setdefault(t["file"], []).append(t)
    for file, group in sorted(by_file.items()):
        parts.append(f"<details><summary>{_e(file)} ({len(group)})</summary><table>"
                     "<tr><th></th><th>Test</th><th>Seconds</th><th>Purpose</th><th>Covers</th></tr>")
        for t in group:
            parts.append(f"<tr><td>{_badge(t['outcome'])}</td><td><code>{_e(t['id'])}</code></td>"
                         f"<td>{t['duration_s']:.3f}</td><td>{_e(t.get('purpose', ''))}</td>"
                         f"<td>{_e(', '.join(t.get('covers') or []))}</td></tr>")
        parts.append("</table></details>")
    parts.append("</body></html>")
    return "".join(parts)


def render_log(entries: List[Dict[str, Any]]) -> str:
    """Markdown index of checkpoints (in order) and experiments."""
    lines = ["# Test log", "",
             "Written by `python -m budgetpilot.bench.testlog build`; do not edit by hand. "
             "Each checkpoint folder holds the raw record and an HTML report.", "",
             "## Checkpoints", "", "| # | Folder | Time (UTC) | Commit | Result | Exit |", "|---|---|---|---|---|---|"]
    for e in (x for x in entries if x["kind"] == "checkpoint"):
        dirty = " + changes" if e["git_dirty"] else ""
        lines.append(f"| {e['seq']} | `{e['folder']}` | {e['timestamp_utc']} | {e['git_commit']}{dirty} | "
                     f"{counts_text(e['counts'])} | {e['exit_code']} |")
    lines += ["", "## Experiments", ""]
    experiments = [x for x in entries if x["kind"] == "experiment"]
    if not experiments:
        lines.append("None recorded yet.")
    for e in experiments:
        if e["valid"] is None:
            lines.append(f"- `{e['name']}`: single-arm run, no analysis")
            continue
        blocks = f"{e['blocks']} blocks" if e["blocks"] is not None else "no analysis"
        lines.append(f"- `{e['name']}`: {'valid' if e['valid'] else 'INVALID'}, {blocks}")
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ running
def _git(cwd: Path, *args: str) -> Optional[str]:
    try:
        proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout.strip() if proc.returncode == 0 else None


def _load_requirements(path: Optional[Path]) -> List[Dict[str, str]]:
    if not path or not Path(path).is_file():
        return []
    import yaml

    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []


def _checkpoints(out_dir: Path) -> List[Tuple[int, Path]]:
    found = []
    if out_dir.is_dir():
        for child in out_dir.iterdir():
            m = CHECKPOINT_DIR.match(child.name)
            if m and (child / "summary.json").is_file():
                found.append((int(m.group(1)), child))
    return sorted(found)


def run_checkpoint(label: str, out_dir: Path, tests_dir: str = "tests", requirements: Optional[Path] = None,
                   extra_args: Sequence[str] = (), cwd: Optional[Path] = None) -> Dict[str, Any]:
    """Run pytest in `cwd`, save the checkpoint folder and return its summary."""
    cwd = Path(cwd) if cwd else Path.cwd()
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    existing = _checkpoints(out_dir)
    seq = (existing[-1][0] if existing else 0) + 1
    folder = out_dir / f"{seq:03d}_{re.sub(r'[^A-Za-z0-9._-]+', '-', label).strip('-') or 'run'}"
    folder.mkdir()

    command = [sys.executable, "-m", "pytest", str(tests_dir), "-q", "--no-header", "-p", "no:cacheprovider",
               f"--junitxml={folder / 'junit.xml'}", *extra_args]
    started = time.perf_counter()
    with open(folder / "pytest.log", "w", encoding="utf-8") as log:
        proc = subprocess.run(command, cwd=cwd, stdout=log, stderr=subprocess.STDOUT)
    duration = time.perf_counter() - started

    junit = folder / "junit.xml"
    tests = parse_junit(junit) if junit.is_file() else []
    purposes = test_purposes(cwd / tests_dir, base=cwd)
    for t in tests:
        info = purposes.get(_base_id(t["id"]), {})
        t["purpose"], t["covers"] = info.get("purpose", ""), list(info.get("covers", []))

    counts = {k: sum(1 for t in tests if t["outcome"] == k) for k in OUTCOMES}
    counts["total"] = len(tests)
    excludes = [f":(exclude){p}" for p in DIRTY_IGNORE]
    status = _git(cwd, "status", "--porcelain", "--", ".", *excludes)
    try:
        pytest_version = importlib.metadata.version("pytest")
    except importlib.metadata.PackageNotFoundError:
        pytest_version = "unknown"
    summary = {
        "label": label, "seq": seq, "timestamp_utc": datetime.datetime.now(datetime.timezone.utc)
        .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_commit": (_git(cwd, "rev-parse", "--short", "HEAD") or "unknown"), "git_dirty": bool(status),
        "git_branch": (_git(cwd, "rev-parse", "--abbrev-ref", "HEAD") or "unknown"),
        "python": platform.python_version(), "platform": platform.platform(), "pytest_version": pytest_version,
        "exit_code": proc.returncode, "counts": counts, "duration_s": round(duration, 2), "tests": tests,
    }
    (folder / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")

    previous = json.loads(existing[-1][1].joinpath("summary.json").read_text()) if existing else None
    baseline = json.loads(existing[0][1].joinpath("summary.json").read_text()) if existing else None
    diff = compare(previous, summary) if previous else None
    baseline_diff = compare(baseline, summary) if baseline and len(existing) > 1 else None
    matrix, _ = coverage_matrix(_load_requirements(requirements), tests)
    (folder / "report.html").write_text(render_html(summary, diff, matrix, baseline_diff), encoding="utf-8")
    return summary


def build_all(out_dir: Path, results_dir: Path, log_path: Path) -> Dict[str, str]:
    """Rebuild `index.html` and the Markdown log from every checkpoint and experiment on disk."""
    out_dir, results_dir, log_path = Path(out_dir), Path(results_dir), Path(log_path)
    entries: List[Dict[str, Any]] = []
    summaries = []
    for seq, folder in _checkpoints(out_dir):
        s = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        summaries.append((folder.name, s))
        entries.append({"kind": "checkpoint", "seq": seq, "folder": folder.name, "timestamp_utc": s["timestamp_utc"],
                        "git_commit": s["git_commit"], "git_dirty": s["git_dirty"], "counts": s["counts"],
                        "exit_code": s["exit_code"]})
    experiments = []
    for path in sorted(results_dir.glob("ablation_*.json")) if results_dir.is_dir() else []:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        has_analysis = "analysis" in data
        experiments.append({"kind": "experiment", "name": path.stem,
                            "valid": bool(data.get("valid")) if has_analysis else None,
                            "blocks": (data.get("analysis") or {}).get("blocks")})
    entries += experiments

    rows, previous = [], None
    for folder_name, s in summaries:
        delta = "" if previous is None else f"{s['counts']['passed'] - previous:+d}"
        rows.append(f"<tr><td><a href='{_e(folder_name)}/report.html'>{_e(folder_name)}</a></td>"
                    f"<td>{_e(s['timestamp_utc'])}</td><td>{_e(s['git_commit'])}</td>"
                    f"<td>{_e(counts_text(s['counts']))}</td><td>{delta}</td><td>{s['exit_code']}</td></tr>")
        previous = s["counts"]["passed"]
    exp_rows = "".join(f"<tr><td>{_e(x['name'])}</td><td>{'single-arm run' if x['valid'] is None else ('valid' if x['valid'] else 'INVALID')}</td>"
                       f"<td>{_e(x['blocks'])}</td></tr>" for x in experiments)
    page = (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Test record</title><style>{CSS}</style></head>"
            "<body><h1>Test record</h1><h2>Checkpoints and pass-count trend</h2><table>"
            "<tr><th>Checkpoint</th><th>Time (UTC)</th><th>Commit</th><th>Result</th><th>Passed change</th>"
            f"<th>Exit</th></tr>{''.join(rows)}</table><h2>Experiments</h2><table><tr><th>Name</th><th>Valid</th>"
            f"<th>Blocks</th></tr>{exp_rows}</table></body></html>")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(page, encoding="utf-8")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(render_log(entries), encoding="utf-8")
    return {"index": str(out_dir / "index.html"), "log": str(log_path)}


# ------------------------------------------------------------------ the final record (HTML, then PDF)
RECORD_CSS = CSS + """
@page{size:A4 landscape;margin:12mm 10mm 14mm 10mm;@bottom-center{content:"Page " counter(page) " of " counter(pages);font:9px system-ui}}
body{max-width:none;margin:0;font-size:10.5px}tr{break-inside:avoid}thead{display:table-header-group}
h2{break-after:avoid}.cover{padding:30mm 0 20mm;break-after:page}.cover h1{font-size:30px}
td.mark{text-align:center;padding:1px 3px;font-weight:700;color:#fff;width:2.2em}
td.mark.passed{background:#1a7f37}td.mark.failed{background:#cf222e}td.mark.error{background:#bc4c00}
td.mark.skipped{background:#6e7781}td.mark.none{background:#fff;color:#8c959f}
td.id{overflow-wrap:anywhere}td.id code{font-size:9px}.bad{color:#cf222e;font-weight:700}.good{color:#1a7f37;font-weight:700}
nav li{margin:2px 0}h3{break-after:avoid}h2.newpage{break-before:page}
table.tests{table-layout:fixed}table.tests th,table.tests td{padding:2px 4px;line-height:1.25}
table.tests th.c-id{width:30%}table.tests th.c-purpose{width:23%}table.tests th.c-covers{width:10%}
table.tests th.c-first{width:8%}table.tests th.c-sec{width:5%}table.tests th.mk{width:2.4em}
"""
SECTIONS = [("summary", "Summary"), ("coverage", "Requirement coverage"), ("tests", "Every test"),
            ("failures", "Failures and errors seen"), ("checkpoint-log", "Checkpoint log"),
            ("experiments", "Experiments"), ("environment", "Environment and how to reproduce")]
BAD = ("failed", "error")


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _histories(ordered: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """id -> file, the latest test dict, the outcome at every checkpoint (by seq) and the label first seen."""
    found: Dict[str, Dict[str, Any]] = {}
    for summary in ordered:
        for test in summary["tests"]:
            entry = found.setdefault(test["id"], {"file": test["file"], "first": summary["label"], "marks": {},
                                                  "purpose": "", "covers": []})
            entry["marks"][summary["seq"]] = test["outcome"]
            entry["latest"] = test
            entry["purpose"] = test.get("purpose") or entry["purpose"]  # keep the last non-empty documentation
            entry["covers"] = list(test.get("covers") or []) or entry["covers"]
    return found


def _regressions(ordered: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """Tests that passed and later failed: when, and whether and when they were fixed."""
    out = []
    for before, now in zip(ordered, ordered[1:]):
        for test_id in compare(before, now)["regressed"]:
            later = [s for s in ordered if s["seq"] > now["seq"]]
            outcome = next((t["outcome"] for s in reversed(ordered) for t in s["tests"] if t["id"] == test_id), "")
            fixed = next((s["label"] for s in later for t in s["tests"] if t["id"] == test_id
                          and t["outcome"] == "passed"), None)
            still = outcome in BAD
            out.append({"id": test_id, "at": now["label"],
                        "resolution": "still failing" if still else (f"fixed at {fixed}" if fixed else "gone")})
    return out


def _failures_seen(ordered: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen: Dict[str, Dict[str, Any]] = {}
    for summary in ordered:
        for test in summary["tests"]:
            if test["outcome"] in BAD:
                entry = seen.setdefault(test["id"], {"id": test["id"], "message": test.get("message", ""),
                                                     "detail": test.get("detail", ""), "at": []})
                entry["at"].append(summary["label"])
    last = ordered[-1] if ordered else None
    for entry in seen.values():
        latest = next((t["outcome"] for t in (last["tests"] if last else []) if t["id"] == entry["id"]), None)
        if latest in BAD:
            entry["status"] = "still failing"
        else:
            after = [s for s in ordered if s["label"] == entry["at"][-1]]
            later = [s for s in ordered if after and s["seq"] > after[0]["seq"]
                     and any(t["id"] == entry["id"] and t["outcome"] == "passed" for t in s["tests"])]
            entry["status"] = f"fixed at {later[0]['label']}" if later else "no longer present"
    return list(seen.values())


def _experiment_html(e: Dict[str, Any]) -> str:
    name = e.get("_name") or e.get("experiment", "experiment")
    prov = e.get("provenance") or {}
    runs = e.get("runs", [])
    parts = [f'<h3>{_e(name)}</h3>']
    if e.get("annotation"):
        parts.append(f"<p class='bad'>Note: {_e(e['annotation'])}</p>")
    a = e.get("analysis")
    if a is not None:
        parts.append(f"<p class='{'good' if e.get('valid') else 'bad'}'>"
                     f"{'VALID' if e.get('valid') else 'INVALID'} experiment, {a['blocks']} complete blocks, "
                     f"{a['blocks_dropped']} dropped.</p>")
    else:
        parts.append("<p>Single-arm run: runs only, no analysis.</p>")
    parts.append("<table>" + "".join(f"<tr><th>{_e(k)}</th><td>{_e(v)}</td></tr>" for k, v in (
        ("Model", e.get("model", "")), ("Seed", e.get("seed", "")), ("Repeats", e.get("repeats", "")),
        ("Arms", ", ".join(e.get("arms", []))), ("Tasks", len(e.get("tasks", []))), ("Runs", len(runs)),
        ("Claude Code", prov.get("claude_version", "unknown")),
        ("Code commit", str(prov.get("git_commit", "unknown"))[:12] + (" (uncommitted changes)"
                                                                         if prov.get("git_dirty") else "")),
        ("Task file SHA-256", prov.get("task_file_sha256", "unknown")))) + "</table>")
    if a is not None:
        rows = []
        for arm in ("note", "gate", "both"):
            row = a["contrasts"][arm]["main"]
            rows.append((arm, row["blocks"], row["mean_change_pct"], row["ci_low_pct"], row["ci_high_pct"],
                         row["verdict"]))
        inter = a["interaction"]["main"]
        rows.append(("interaction", inter["blocks"], inter["mean_pct"], inter["ci_low_pct"], inter["ci_high_pct"],
                     inter["verdict"]))
        parts.append("<h4>Headline (main tasks)</h4><table><tr><th>Comparison with baseline</th><th>Blocks</th>"
                     "<th>Change</th><th>95% interval</th><th>Verdict</th></tr>" + "".join(
                         f"<tr><td>{_e(n)}</td><td>{b}</td><td>{'–' if m is None else f'{m:+.1f}%'}</td>"
                         f"<td>{'–' if lo is None else f'{lo:+.1f}% to {hi:+.1f}%'}</td><td>{_e(v)}</td></tr>"
                         for n, b, m, lo, hi, v in rows) + "</table>")
        parts.append("<h4>Manipulation checks</h4><ul>" + "".join(
            f"<li>{'<span class=good>PASS</span>' if c['ok'] else '<span class=bad>FAIL</span>'} "
            f"<code>{_e(c['name'])}</code>: {_e(c['detail'])}</li>" for c in e.get("checks", [])) + "</ul>")
    order = {arm: i for i, arm in enumerate(["baseline", "note", "gate", "both"])}
    parts.append("<h4>Every run</h4><table><thead><tr><th>Task</th><th>Arm</th><th>Repeat</th><th>Result</th>"
                 "<th>Billing units</th><th>Total tokens</th><th>Tool calls</th><th>Acting gate events</th>"
                 "<th>Wall (s)</th><th>Error</th></tr></thead><tbody>")
    for r in sorted(runs, key=lambda r: (r["task_id"], r["repeat"], order.get(r["arm"], 9))):
        hooks = r.get("hooks") or {}
        result = "error" if r.get("error") else ("pass" if r.get("passed") else "FAIL")
        tokens = sum(r.get(k) or 0 for k in ("in_tok", "cache_w", "cache_r", "out_tok"))
        units = r.get("billing_units")
        parts.append(f'<tr class="run"><td>{_e(r["task_id"])}</td><td>{_e(r["arm"])}</td><td>{r["repeat"]}</td>'
                     f"<td>{result}</td><td>{'–' if units is None else f'{units:,.0f}'}</td><td>{tokens:,}</td>"
                     f"<td>{r.get('tool_calls_attempted', hooks.get('tool_calls', '–'))}</td>"
                     f"<td>{hooks.get('acting_events', '–')}</td>"
                     f"<td>{r.get('wall_s', '–')}</td><td>{_e(r.get('error') or '')}</td></tr>")
    parts.append("</tbody></table>")
    if e.get("voided"):
        parts.append("<h4>Voided runs</h4><p>Set aside for a reason that is not the experiment's own, then run again. "
                     "They are in no figure above; the originals are kept in the saved record.</p><table><thead><tr>"
                     "<th>Task</th><th>Arm</th><th>Repeat</th><th>Reason</th><th>What it showed</th></tr></thead><tbody>")
        for entry in e["voided"]:
            r = entry["run"]
            shown = r.get("error") or ("pass" if r.get("passed") else "FAIL")
            parts.append(f"<tr><td>{_e(r['task_id'])}</td><td>{_e(r['arm'])}</td><td>{r['repeat']}</td>"
                         f"<td>{_e(entry['reason'])}</td><td>{_e(shown)}</td></tr>")
        parts.append("</tbody></table>")
    return "".join(parts)


def render_record_html(checkpoints: List[Dict[str, Any]], experiments: List[Dict[str, Any]],
                       matrix: List[Dict[str, Any]]) -> str:
    """Everything recorded, as one print-styled page: every test with its outcome at every checkpoint."""
    ordered = sorted(checkpoints, key=lambda s: s["seq"])
    latest = ordered[-1] if ordered else None
    histories = _histories(ordered)
    parts = [f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Ablation study: record of every test</title>"
             f"<style>{RECORD_CSS}</style></head><body>"]

    # cover and contents
    when = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    if latest:
        dirty = " (uncommitted changes)" if latest["git_dirty"] else ""
        env = (f"Commit {_e(latest['git_commit'])}{dirty}, branch {_e(latest.get('git_branch', 'unknown'))}<br>"
               f"Python {_e(latest['python'])}, pytest {_e(latest['pytest_version'])}, {_e(latest['platform'])}<br>"
               f"Last checkpoint: {_e(counts_text(latest['counts']))}")
    else:
        env = "No checkpoints recorded."
    parts.append(f'<section class="cover" id="cover"><h1>BudgetPilot ablation study</h1><h2>Record of every test</h2>'
                 f"<p>Generated {when} (UTC)</p><p>{env}</p><p>{_plural(len(ordered), 'checkpoint')}, "
                 f"{_plural(len(experiments), 'experiment')}, {len(histories)} distinct tests.</p></section>")
    parts.append("<nav><h2>Contents</h2><ol>" + "".join(f'<li><a href="#{i}">{_e(t)}</a></li>' for i, t in SECTIONS)
                 + "</ol></nav>")

    # summary
    parts.append('<h2 id="summary">Summary</h2>')
    if latest:
        parts.append(f"<p><b>{_e(counts_text(latest['counts']))}</b> at the last checkpoint "
                     f"({_e(latest['label'])}).</p>")
    parts.append("<table><thead><tr><th>Checkpoint</th><th>Passed</th><th>Failed</th><th>Errors</th><th>Skipped</th>"
                 "<th>Total</th><th>Passed change</th><th>Seconds</th></tr></thead><tbody>")
    previous = None
    for s in ordered:
        c = s["counts"]
        delta = "" if previous is None else f"{c['passed'] - previous:+d}"
        parts.append(f"<tr><td>{s['seq']:03d} {_e(s['label'])}</td><td>{c['passed']}</td><td>{c['failed']}</td>"
                     f"<td>{c['error']}</td><td>{c['skipped']}</td><td>{c['total']}</td><td>{delta}</td>"
                     f"<td>{s['duration_s']:.1f}</td></tr>")
        previous = c["passed"]
    parts.append("</tbody></table><h3>Regressions seen and how they were resolved</h3>")
    regressions = _regressions(ordered)
    parts.append("<p>None.</p>" if not regressions else "<ul>" + "".join(
        f"<li><code>{_e(r['id'])}</code> regressed at {_e(r['at'])}: {_e(r['resolution'])}</li>"
        for r in regressions) + "</ul>")

    # coverage
    parts.append('<h2 id="coverage">Requirement coverage</h2>')
    if matrix:
        parts.append("<table><thead><tr><th>Requirement</th><th>Status</th><th>Text</th><th>Tests</th></tr></thead><tbody>")
        for row in matrix:
            parts.append(f"<tr class='{row['status']}'><td>{_e(row['id'])}</td><td>{_e(row['status'])}</td>"
                         f"<td>{_e(row['text'])}</td><td>{len(row['tests'])}</td></tr>")
        parts.append("</tbody></table>")
    else:
        parts.append("<p>No requirements list.</p>")

    # every test
    parts.append('<h2 id="tests" class="newpage">Every test</h2><p>' + _e(" · ".join(f"{s['seq']:03d} = {s['label']}" for s in ordered))
                 + "</p><p>P passed, F failed, E error, S skipped, - not yet present at that checkpoint.</p>")
    by_file: Dict[str, List[str]] = {}
    for test_id, h in histories.items():
        by_file.setdefault(h["file"], []).append(test_id)
    head = ("<thead><tr><th class='c-id'>Test</th><th class='c-purpose'>Purpose</th><th class='c-covers'>Covers</th>"
            "<th class='c-first'>First seen</th>" + "".join(f"<th class='mk'>{s['seq']:03d}</th>" for s in ordered)
            + "<th class='c-sec'>Sec.</th></tr></thead>")
    for file, ids in sorted(by_file.items()):
        parts.append(f"<h3>{_e(file)} ({len(ids)})</h3><table class='tests'>{head}<tbody>")
        for test_id in sorted(ids):
            h = histories[test_id]
            marks = "".join(
                f'<td class="mark {h["marks"][s["seq"]] if s["seq"] in h["marks"] else "none"}">'
                f'{LETTER[h["marks"][s["seq"]]] if s["seq"] in h["marks"] else "-"}</td>' for s in ordered)
            t = h["latest"]
            parts.append(f'<tr class="t" data-id="{_e(test_id)}"><td class="id"><code>{_e(test_id.split("::", 1)[-1])}</code></td>'
                         f"<td>{_e(h['purpose'])}</td><td>{_e(', '.join(h['covers']))}</td>"
                         f"<td>{_e(h['first'])}</td>{marks}<td>{t['duration_s']:.3f}</td></tr>")
        parts.append("</tbody></table>")

    # failures
    parts.append('<h2 id="failures">Failures and errors seen</h2>')
    failures = _failures_seen(ordered)
    if not failures:
        parts.append("<p>None at any checkpoint.</p>")
    for f in failures:
        parts.append(f"<p><code>{_e(f['id'])}</code> — <b>{_e(f['status'])}</b>; failed at {_e(', '.join(f['at']))}"
                     f"<br>{_e(f['message'])}</p>")

    # checkpoint log
    parts.append('<h2 id="checkpoint-log">Checkpoint log</h2><table><thead><tr><th>#</th><th>Label</th><th>Time (UTC)</th>'
                 "<th>Commit</th><th>Result</th><th>Seconds</th><th>Exit</th></tr></thead><tbody>")
    for s in ordered:
        parts.append(f"<tr><td>{s['seq']}</td><td>{_e(s['label'])}</td><td>{_e(s['timestamp_utc'])}</td>"
                     f"<td>{_e(s['git_commit'])}{' + changes' if s['git_dirty'] else ''}</td>"
                     f"<td>{_e(counts_text(s['counts']))}</td><td>{s['duration_s']:.1f}</td><td>{s['exit_code']}</td></tr>")
    parts.append("</tbody></table>")

    # experiments and environment
    parts.append('<h2 id="experiments">Experiments</h2>')
    parts.append("<p>None recorded.</p>" if not experiments else "".join(_experiment_html(e) for e in experiments))
    parts.append('<h2 id="environment">Environment and how to reproduce</h2>')
    if latest:
        parts.append(f"<p>Python {_e(latest['python'])}, pytest {_e(latest['pytest_version'])}, "
                     f"{_e(latest['platform'])}.</p>")
    parts.append("<p>Record the tests: <code>python -m budgetpilot.bench.testlog run --label &lt;label&gt;</code> then "
                 "<code>python -m budgetpilot.bench.testlog build</code>.</p><ul>")
    for e in experiments:
        parts.append(f"<li>{_e(e.get('_name', 'experiment'))}: <code>bp ab ablate --repeats {_e(e.get('repeats'))} "
                     f"--seed {_e(e.get('seed'))} --model {_e(e.get('model'))}</code> (arms: "
                     f"{_e(', '.join(e.get('arms', [])))}; tasks: {_e(', '.join(t['id'] for t in e.get('tasks', [])))})</li>")
    parts.append("</ul></body></html>")
    return "".join(parts)


def _find_browser() -> Optional[str]:
    configured = os.environ.get("BP_CHROME_BIN")
    if configured:
        return configured
    for name in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return found
    return None


def html_to_pdf(html_path: Path, pdf_path: Path) -> bool:
    """Print the page to PDF with a headless browser. False (and a hint) when none is available."""
    browser = _find_browser()
    if browser is None:
        print(f"No browser found (set BP_CHROME_BIN, or install Chrome or Chromium). The record is at {html_path}: "
              "open it in a browser and print it to PDF (A4 landscape, headers and footers off).")
        return False
    command = [browser, "--headless", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer",
               f"--print-to-pdf={pdf_path}", Path(html_path).resolve().as_uri()]
    try:
        proc = subprocess.run(command, capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"Could not run {browser}: {exc}. The record is at {html_path}; print it to PDF by hand.")
        return False
    if proc.returncode != 0 or not Path(pdf_path).is_file() or Path(pdf_path).stat().st_size == 0:
        print(f"{browser} did not produce {pdf_path} (exit {proc.returncode}): {proc.stderr.strip()[-300:]}")
        return False
    return True


# ------------------------------------------------------------------ CLI
def main(argv: Optional[Sequence[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    extra: List[str] = []
    if "--" in argv:
        split = argv.index("--")
        argv, extra = argv[:split], argv[split + 1:]
    parser = argparse.ArgumentParser(prog="python -m budgetpilot.bench.testlog", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run the tests and save a checkpoint")
    run.add_argument("--label", required=True)
    run.add_argument("--out", default=str(DEFAULT_OUT))
    run.add_argument("--tests", default="tests")
    run.add_argument("--requirements", default=str(DEFAULT_REQUIREMENTS))
    build = sub.add_parser("build", help="rebuild the index and the Markdown log")
    build.add_argument("--out", default=str(DEFAULT_OUT))
    build.add_argument("--results", default=str(DEFAULT_RESULTS))
    build.add_argument("--log", default=str(DEFAULT_LOG))
    pdf = sub.add_parser("pdf", help="build the final PDF record of every test and experiment")
    pdf.add_argument("--out", default="docs/ABLATION_TEST_RECORD.pdf", help="the PDF to write (the HTML goes next to it)")
    pdf.add_argument("--checkpoints", default=str(DEFAULT_OUT))
    pdf.add_argument("--results", default=str(DEFAULT_RESULTS))
    pdf.add_argument("--requirements", default=str(DEFAULT_REQUIREMENTS))
    pdf.add_argument("--log", default=str(DEFAULT_LOG))
    args = parser.parse_args(argv)
    if args.command == "run":
        summary = run_checkpoint(args.label, Path(args.out), args.tests, Path(args.requirements), extra)
        folder = next(f for s, f in _checkpoints(Path(args.out).resolve()) if s == summary["seq"])
        print(f"checkpoint {summary['seq']:03d} '{args.label}': {counts_text(summary['counts'])} "
              f"in {summary['duration_s']:.1f} s, pytest exit {summary['exit_code']}")
        print(f"report: {folder / 'report.html'}")
        return summary["exit_code"]
    if args.command == "pdf":
        build_all(Path(args.checkpoints), Path(args.results), Path(args.log))
        summaries = [json.loads((folder / "summary.json").read_text(encoding="utf-8"))
                     for _, folder in _checkpoints(Path(args.checkpoints))]
        experiments = []
        for path in sorted(Path(args.results).glob("ablation_*.json")) if Path(args.results).is_dir() else []:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            data["_name"] = path.stem
            experiments.append(data)
        matrix, _ = coverage_matrix(_load_requirements(Path(args.requirements)),
                                    summaries[-1]["tests"] if summaries else [])
        pdf_path = Path(args.out)
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        html_path = pdf_path.with_suffix(".html")
        html_path.write_text(render_record_html(summaries, experiments, matrix), encoding="utf-8")
        print(f"html: {html_path}")
        if not html_to_pdf(html_path, pdf_path):
            return 1
        print(f"pdf: {pdf_path} ({_plural(len(summaries), 'checkpoint')}, {_plural(len(experiments), 'experiment')})")
        return 0
    written = build_all(Path(args.out), Path(args.results), Path(args.log))
    print(f"index: {written['index']}\nlog: {written['log']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
