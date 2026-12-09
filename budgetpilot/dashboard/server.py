"""
BudgetPilot dashboard server.

    python -m budgetpilot.dashboard.server [--port 8765]

- binds 127.0.0.1 only and refuses requests whose Host header is not local
- opens the database read-only (`file:...?mode=ro`); it cannot change anything
- one self-contained page (static/index.html, built from dashboard-ui/),
  no external requests, no CDN, no CORS headers
- exits after 30 minutes without a request

Every number on the page comes from a SQL query in this file. Token savings
shown under "estimated" are estimates; the only measured figure is the paired
A/B result written by `bp ab`.

Standard library only; Node is needed only to rebuild the page.
"""

import argparse
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import random
import sqlite3
import sys
import threading
import time
from urllib.parse import urlparse

import budgetpilot
from budgetpilot.core import state

IDLE_EXIT_SECONDS = 30 * 60
TASK_LIMIT = 50
USAGE_DAYS = 30
USAGE_SESSIONS = 20
PORT_ATTEMPTS = 20
_last_request = time.time()


# ------------------------------------------------------------------ data access
def connect(db_path=None):
    """Read-only connection, or None when the database does not exist yet."""
    path = str(db_path or state.get_bp_home() / "bp.db")
    if not os.path.exists(path):
        return None
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=1.0)
        conn.row_factory = sqlite3.Row
        return conn
    except sqlite3.Error:
        return None


def rows(conn, sql, params=()):
    if conn is None:
        return []
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    except sqlite3.Error:
        return []


def one(conn, sql, params=()):
    found = rows(conn, sql, params)
    return found[0] if found else {}


def _json_field(value, default):
    try:
        return json.loads(value) if value else default
    except (ValueError, TypeError):
        return default


_TOKEN_SUMS = (
    "COUNT(*) AS turns, COALESCE(SUM(input_tokens),0) AS input, "
    "COALESCE(SUM(cache_write_5m+cache_write_1h),0) AS cache_write, COALESCE(SUM(cache_read),0) AS cache_read, "
    "COALESCE(SUM(output_tokens),0) AS output, COALESCE(SUM(thinking_tokens),0) AS thinking, "
    "COALESCE(SUM(billing_units),0) AS billing_units, COALESCE(SUM(ref_usd),0) AS ref_usd, "
    "COALESCE(MAX(price_guess),0) AS price_guess"
)


def _ledger_totals(conn, **where):
    """Token totals priced from the price book now (the ledger stores tokens only), in the page's key names."""
    from budgetpilot.core import cc_ledger

    try:
        t = cc_ledger.session_totals(conn, **where) if conn is not None else cc_ledger.totals([])
    except sqlite3.Error:
        t = cc_ledger.totals([])
    return {"turns": t["turns"], "input": t["input_tokens"], "cache_write": t["cache_write"],
            "cache_read": t["cache_read"], "output": t["output_tokens"], "thinking": t["thinking_tokens"],
            "billing_units": round(t["billing_units"], 1), "ref_usd": t["ref_usd"],
            "price_guess": int(bool(t["price_guess"])), "cache_hit_ratio": t["cache_hit_ratio"]}


def _with_ratio(totals):
    denominator = (totals.get("input") or 0) + (totals.get("cache_write") or 0) + (totals.get("cache_read") or 0)
    totals["cache_hit_ratio"] = round((totals.get("cache_read") or 0) / denominator, 4) if denominator else None
    return totals


def ab_summary(conn):
    """Latest paired A/B experiment: relative billing-unit difference with a bootstrap 95 % CI."""
    latest = one(conn, "SELECT pair_id FROM ab_runs ORDER BY ts DESC LIMIT 1")
    if not latest:
        return {"available": False}
    experiment = str(latest["pair_id"]).split(":")[0]
    runs = rows(conn, "SELECT pair_id, arm, passed, billing_units, turns FROM ab_runs WHERE pair_id LIKE ?",
                (experiment + ":%",))
    pairs = {}
    for run in runs:
        pairs.setdefault(run["pair_id"], {})[run["arm"]] = run
    diffs, observe_pass, enforce_pass, observe_units, enforce_units = [], 0, 0, 0.0, 0.0
    for pair in pairs.values():
        if "observe" in pair and "enforce" in pair and pair["observe"]["billing_units"]:
            base, treated = pair["observe"], pair["enforce"]
            diffs.append((treated["billing_units"] - base["billing_units"]) / base["billing_units"])
            observe_pass += int(bool(base["passed"]))
            enforce_pass += int(bool(treated["passed"]))
            observe_units += base["billing_units"]
            enforce_units += treated["billing_units"]
    if not diffs:
        return {"available": False}
    rng = random.Random(0)
    means = sorted(sum(rng.choice(diffs) for _ in diffs) / len(diffs) for _ in range(2000))
    return {
        "available": True, "experiment": experiment, "pairs": len(diffs),
        "mean_change_pct": round(100 * sum(diffs) / len(diffs), 1),
        "ci_low_pct": round(100 * means[int(0.025 * len(means))], 1),
        "ci_high_pct": round(100 * means[int(0.975 * len(means)) - 1], 1),
        "total_change_pct": round(100 * (enforce_units - observe_units) / observe_units, 1) if observe_units else None,
        "observe_pass": observe_pass, "enforce_pass": enforce_pass,
    }


def _session_billing(conn, session_id):
    """Stored billing of one session as (BillingContext, mixed). Unknown for an unseen session."""
    from budgetpilot.hosts.billing import from_row

    row = one(conn, "SELECT billing_mode, billing_provider, billing_confidence, billing_evidence, billing_source, "
                    "billing_mixed, host_adapter FROM cc_sessions WHERE session_id=?", (session_id,)) if session_id else {}
    return from_row(row), bool(row.get("billing_mixed")), row.get("host_adapter") or "claude_code"


def billing_view(conn, session_id):
    """Billing, display policy and key warning for the dashboard, all from hosts.policy.report_policy."""
    from budgetpilot.hosts import get_adapter
    from budgetpilot.hosts.billing import KEY_VARS, intended_mode
    from budgetpilot.hosts.policy import report_policy

    from budgetpilot.core import canary, pricebook

    from budgetpilot.hosts import REGISTRY

    billing, mixed, host_id = _session_billing(conn, session_id)
    adapter = get_adapter(host_id if host_id in REGISTRY else "claude_code")
    drift = canary.status(conn, session_id) if conn is not None else None
    policy = report_policy(billing, adapter.capabilities(), mixed=mixed,
                           reconciled=bool(drift and drift["reconciled"]))
    book = pricebook.load()
    prices = {"fetched_at": book.get("fetched_at"), "age_days": pricebook.age_days(book),
              "stale": pricebook.is_stale(book)}
    keys = [n for n in KEY_VARS if any(e.startswith(f"env:{n} present") for e in billing.evidence)]
    banner = None
    if keys and intended_mode(state.read_config()) == "subscription":
        banner = f"API key detected ({', '.join(keys)}); this session is billed per token, not against your plan."
    return {"billing": {"mode": billing.mode, "provider": billing.provider, "confidence": billing.confidence,
                        "set_by_user": billing.source == "user_override", "evidence": list(billing.evidence),
                        "mixed": mixed},
            "policy": policy, "banner": banner, "prices": prices,
            "host_adapter": {"id": adapter.id, "name": adapter.name, "tier": adapter.tier,
                             "tier_label": adapter.describe()["tier_label"]},
            "drift": None if not drift else {k: drift[k] for k in ("reconciled", "drift", "closest_diff_pct", "message")}}


# Sessions whose turns may be counted in dollar totals: billed per token, billing unchanged.
_DOLLAR_SESSIONS = ("SELECT session_id FROM cc_sessions WHERE billing_mode IN ('api', 'cloud') "
                    "AND COALESCE(billing_mixed, 0) = 0")


def _apply_policy(totals, policy, dollars=None):
    """Drop dollar fields unless the policy allows them; `dollars` replaces the sum when given."""
    totals = dict(totals)
    usd = totals.pop("ref_usd", None)
    if policy.get("show_dollars"):
        totals["ref_usd"] = usd if dollars is None else dollars
    return totals


def api_summary(conn):
    now = time.time()
    day_ago_iso = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now - 86400))
    session = one(conn, "SELECT session_id FROM cc_turns ORDER BY ts DESC LIMIT 1").get("session_id")
    series = [
        _with_ratio({"input": r["i"], "cache_write": r["w"], "cache_read": r["r"]})["cache_hit_ratio"] or 0
        for r in reversed(rows(
            conn, "SELECT input_tokens AS i, cache_write_5m+cache_write_1h AS w, cache_read AS r FROM cc_turns "
                  "WHERE session_id=? ORDER BY ts DESC LIMIT 60", (session,)))
    ]
    avoided = one(conn, "SELECT COALESCE(SUM(tokens_avoided_est),0) AS n FROM gate_events WHERE verdict='rewrite'")
    trimmed = one(conn, "SELECT COALESCE(SUM(trimmed_tokens_est),0) AS n FROM tool_obs WHERE truncated=1")
    overhead = one(conn, "SELECT COALESCE(SUM(overhead_tokens_est),0) AS n FROM tasks_bp")
    gross = int(avoided.get("n") or 0) + int(trimmed.get("n") or 0)
    connections = {c["name"]: c for c in rows(conn, "SELECT name, kind, last_seen, detail FROM connections")}
    host = _json_field((connections.get("hooks") or {}).get("detail"), {}).get("host")
    task = one(conn, "SELECT task_id, scope, scope_conf, mode, ctx_used_est, ctx_budget, out_used, out_budget, status, "
                     "pending_recovery, ts FROM tasks_bp ORDER BY ts DESC LIMIT 1")
    from budgetpilot.hosts.billing import BillingContext
    from budgetpilot.hosts.policy import report_policy

    view = billing_view(conn, session)
    policy = view["policy"]
    # Dollars over 24 hours count only sessions billed per token whose billing did not change.
    dollar_ids = [r["session_id"] for r in rows(conn, f"SELECT DISTINCT session_id FROM cc_turns WHERE ts >= ? "
                                                       f"AND session_id IN ({_DOLLAR_SESSIONS})", (day_ago_iso,))]
    dollars_24h = {"n": len(dollar_ids),
                   "usd": _ledger_totals(conn, since_ts=day_ago_iso, session_ids=dollar_ids)["ref_usd"]}
    policy_24h = report_policy(BillingContext("api" if dollars_24h.get("n") else "unknown"))
    return {
        **view,
        "as_of": time.strftime("%H:%M:%S"), "version": budgetpilot.__version__,
        "mode": state.get_mode(), "budget": state.get_budget_slider(),
        "hooks_last_seen": (connections.get("hooks") or {}).get("last_seen"),
        "mcp_last_seen": (connections.get("mcp") or {}).get("last_seen"),
        "host": host, "session_id": session,
        "tokens_session": _apply_policy(_ledger_totals(conn, session_id=session) if session
                                        else _ledger_totals(conn, session_ids=[]), policy),
        "tokens_24h": _apply_policy(_ledger_totals(conn, since_ts=day_ago_iso), policy_24h, dollars_24h.get("usd")),
        "dollar_sessions_24h": int(dollars_24h.get("n") or 0),
        "cache_ratio_series": series,
        "cache_drops": [i for i in range(1, len(series)) if series[i - 1] - series[i] > 0.20],
        "measured": ab_summary(conn),
        "estimated": {"avoided_by_gate": int(avoided.get("n") or 0), "avoided_by_trim": int(trimmed.get("n") or 0),
                      "overhead": int(overhead.get("n") or 0), "net": gross - int(overhead.get("n") or 0)},
        "task": task or None,
    }


def _project(cwd):
    return os.path.basename(str(cwd or "").rstrip("/\\")) or None


def _marks(values):
    return ",".join("?" * len(values)) or "NULL"


# The order cc_ledger.priced_rows expects.
_PRICE_COLUMNS = ("input_tokens", "cache_write_5m", "cache_write_1h", "cache_read", "output_tokens",
                  "thinking_tokens", "model", "ts", "provider")


def _priced_turns(conn, where, params):
    """Ledger turns matching `where`, priced from the price book now, keeping their task and session."""
    from budgetpilot.core import cc_ledger

    found = rows(conn, "SELECT task_id, session_id, input_tokens, cache_write_5m, cache_write_1h, cache_read, "
                       "output_tokens, thinking_tokens, model, ts, COALESCE(provider, 'anthropic') AS provider "
                       f"FROM cc_turns WHERE {where}", params)
    priced = cc_ledger.priced_rows([tuple(r[c] for c in _PRICE_COLUMNS) for r in found])
    return [{**turn, **price} for turn, price in zip(found, priced)]


def _cost(turns):
    from budgetpilot.core import cc_ledger

    t = cc_ledger.totals(turns)
    return {"turns": t["turns"], "billing_units": round(t["billing_units"], 1), "input": t["input_tokens"],
            "cache_write": t["cache_write"], "cache_read": t["cache_read"], "output": t["output_tokens"],
            # a turn with no tokens has nothing to price, whatever its model
            "unpriced_turns": sum(1 for turn in turns if turn.get("price_guess") and any(
                turn.get(name) for name in cc_ledger.TOKEN_FIELDS))}


def _grouped(items, key):
    groups = {}
    for item in items:
        groups.setdefault(item[key], []).append(item)
    return groups


def api_tasks(conn):
    """The newest tasks, each with what it cost and what happened during it."""
    found = rows(conn, "SELECT task_id, session_id, ts, cwd, scope, scope_conf, mode, budget_slider, "
                       "prompt_tokens_est, ctx_used_est, ctx_budget, out_used, out_budget, status, "
                       "overhead_tokens_est, pending_recovery FROM tasks_bp ORDER BY ts DESC LIMIT ?", (TASK_LIMIT,))
    ids = [t["task_id"] for t in found]
    turns = _grouped(_priced_turns(conn, f"task_id IN ({_marks(ids)})", ids), "task_id") if ids else {}

    def counts(table, condition):
        return {r["task_id"]: r["n"] for r in rows(
            conn, f"SELECT task_id, COUNT(*) AS n FROM {table} WHERE task_id IN ({_marks(ids)}) {condition} "
                  "GROUP BY task_id", ids)}

    gated = counts("gate_events", "AND verdict != 'allow'")
    trimmed = counts("tool_obs", "AND truncated=1")
    failed = counts("recovery_events", "")
    for task in found:
        task_id = task["task_id"]
        task["timeline"] = _timeline(conn, task)
        task["project"] = _project(task.pop("cwd"))
        task["cost"] = _cost(turns.get(task_id, []))
        task["gate_actions"] = gated.get(task_id, 0)
        task["trimmed"] = trimmed.get(task_id, 0)
        task["failed_runs"] = failed.get(task_id, 0)
    return {"tasks": found, "total": one(conn, "SELECT COUNT(*) AS n FROM tasks_bp").get("n") or 0}


def _local_day(ts):
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).astimezone().date()
    except ValueError:
        return None


def api_usage(conn):
    """Recorded usage per local calendar day (30 days up to the newest turn) and per session (newest 20)."""
    latest = _local_day(one(conn, "SELECT MAX(ts) AS ts FROM cc_turns").get("ts"))
    if latest is None:
        return {"days": [], "sessions": []}
    start = latest - timedelta(days=USAGE_DAYS - 1)
    by_day = {}
    # one day of slack for the timezone; the local day is checked again below
    for turn in _priced_turns(conn, "ts >= ?", ((start - timedelta(days=1)).isoformat(),)):
        day = _local_day(turn["ts"])
        if day and day >= start:
            by_day.setdefault(day, []).append(turn)
    days, day = [], min(by_day, default=latest)
    while day <= latest:  # days in between with nothing recorded stay as zeros
        days.append({"day": day.isoformat(), **_cost(by_day.get(day, []))})
        day += timedelta(days=1)
    ids = [r["session_id"] for r in rows(
        conn, "SELECT session_id, MAX(ts) AS last FROM cc_turns GROUP BY session_id ORDER BY last DESC LIMIT ?",
        (USAGE_SESSIONS,))]
    turns = _grouped(_priced_turns(conn, f"session_id IN ({_marks(ids)})", ids), "session_id")
    cwds = {r["session_id"]: r["cwd"] for r in rows(conn, "SELECT session_id, cwd FROM cc_sessions")}
    sessions = [{"session_id": i, "project": _project(cwds.get(i)), "last": max(str(t["ts"]) for t in turns[i]),
                 **_cost(turns[i])} for i in reversed(ids) if i in turns]
    return {"days": days, "sessions": sessions}


def api_gate(conn):
    return {
        "counts": {r["verdict"]: r["n"] for r in rows(conn, "SELECT verdict, COUNT(*) AS n FROM gate_events GROUP BY verdict")},
        "top_rules": rows(conn, "SELECT rule, verdict, COUNT(*) AS n, COALESCE(SUM(tokens_avoided_est),0) AS avoided_est "
                                "FROM gate_events WHERE verdict NOT IN ('allow') GROUP BY rule, verdict "
                                "ORDER BY n DESC LIMIT 8"),
        "recent": rows(conn, "SELECT ts, tool, verdict, rule, reason, tokens_avoided_est, latency_ms FROM gate_events "
                             "ORDER BY id DESC LIMIT 10"),
        "latency_ms": one(conn, "SELECT ROUND(AVG(latency_ms),2) AS mean, ROUND(MAX(latency_ms),2) AS max FROM gate_events"),
    }


def _incident_status(signature, latest, pending):
    """Where one failure stands, from its newest recovery event and its task's pending recovery."""
    if latest is None:
        return "open"
    if pending == signature:
        return "waiting"
    outcome = latest.get("outcome")
    by_outcome = {"resolved": "resolved", "attempt_cap": "stopped", "observed": "observed",
                  "not_managed": "unmanaged"}
    if outcome in by_outcome:
        return by_outcome[outcome]
    return "applied" if latest.get("chosen") else "open"


def _timeline(conn, task):
    """One task's story in time order: the prompt, gate interventions, trimmed output, failed test runs."""
    if not task:
        return []
    task_id = task["task_id"]
    items = [{"kind": "task", "ts": task["ts"], "scope": task["scope"], "mode": task["mode"],
              "prompt_tokens_est": task["prompt_tokens_est"]}]
    items += [{"kind": "gate", **r} for r in rows(
        conn, "SELECT ts, tool, verdict, rule, reason, tokens_avoided_est FROM gate_events "
              "WHERE task_id=? AND verdict != 'allow' ORDER BY id DESC LIMIT 40", (task_id,))]
    items += [{"kind": "trim", **r} for r in rows(
        conn, "SELECT ts, tool, trimmed_tokens_est FROM tool_obs WHERE task_id=? AND truncated=1 "
              "ORDER BY id DESC LIMIT 20", (task_id,))]
    items += [{"kind": "failure", **r} for r in rows(
        conn, "SELECT ts, signature, failure_class, attempt, recommended, chosen, decided_by, outcome "
              "FROM recovery_events WHERE task_id=? ORDER BY id DESC LIMIT 20", (task_id,))]
    return sorted(items, key=lambda i: i.get("ts") or 0)


def api_incidents(conn):
    """Failure fingerprints, each with its newest recovery decision and that task's timeline."""
    found = rows(conn, "SELECT signature, repo_id, failure_class, count, first_seen, last_seen, sample_message, "
                       "actions_tried, resolved_by, last_task_id FROM failure_fingerprints "
                       "ORDER BY last_seen DESC LIMIT 100")
    for item in found:
        item["actions_tried"] = _json_field(item["actions_tried"], [])
        item["resolved_by"] = _json_field(item["resolved_by"], {})
        latest = one(conn, "SELECT r.task_id, r.ts, r.attempt, r.router_scores, r.recommended, r.chosen, "
                           "r.decided_by, r.outcome FROM recovery_events r "
                           "LEFT JOIN tasks_bp t ON t.task_id = r.task_id "
                           "WHERE r.signature=? AND COALESCE(t.repo_id, '')=? ORDER BY r.id DESC LIMIT 1",
                     (item["signature"], item["repo_id"] or "")) or None
        task_id = (latest or {}).get("task_id") or item.pop("last_task_id", None)
        item.pop("last_task_id", None)
        task = one(conn, "SELECT task_id, ts, cwd, scope, mode, prompt_tokens_est, pending_recovery "
                         "FROM tasks_bp WHERE task_id=?", (task_id,)) or None
        item["status"] = _incident_status(item["signature"], latest, (task or {}).get("pending_recovery"))
        if latest:
            latest["router_scores"] = _json_field(latest["router_scores"], {})
        item["latest"] = latest
        item["project"] = _project((task or {}).get("cwd"))
        item["timeline"] = _timeline(conn, task)
    found.sort(key=lambda i: i["status"] != "waiting")  # stable: a pending choice first, then newest
    return {"incidents": found}


def api_failures(conn):
    found = rows(conn, "SELECT signature, failure_class, count, first_seen, last_seen, sample_message, actions_tried, "
                       "resolved_by FROM failure_fingerprints ORDER BY last_seen DESC LIMIT 25")
    for item in found:
        item["actions_tried"] = _json_field(item["actions_tried"], [])
        item["resolved_by"] = _json_field(item["resolved_by"], {})
    return {"fingerprints": found}


def api_recovery(conn):
    found = rows(conn, "SELECT ts, signature, failure_class, attempt, router_scores, recommended, chosen, decided_by, "
                       "outcome FROM recovery_events ORDER BY id DESC LIMIT 25")
    for item in found:
        item["router_scores"] = _json_field(item["router_scores"], {})
    return {"events": found}


def api_connections(conn):
    found = rows(conn, "SELECT name, kind, last_seen, detail FROM connections ORDER BY name")
    for item in found:
        item["detail"] = _json_field(item["detail"], {})
    session = one(conn, "SELECT session_id, transcript_path, cwd, last_seen FROM cc_sessions ORDER BY last_seen DESC LIMIT 1")
    calibration = {"ratio": None}
    if conn is not None:
        try:
            from budgetpilot.core import cc_ledger

            calibration = cc_ledger.calibration(conn)
        except Exception:
            pass
    return {"connections": found, "transcript": session or None, "calibration": calibration,
            "dashboard": {"pid": os.getpid(), "now": time.time()}}


def api_ab(conn):
    summary = ab_summary(conn)
    experiment = []
    if summary["available"]:  # every run behind the headline figure, however many experiments came after
        experiment = rows(conn, "SELECT pair_id, arm, task_id, repeat, passed, billing_units, turns, wall_s, ts, "
                                "detail FROM ab_runs WHERE pair_id LIKE ? ORDER BY task_id, repeat, arm",
                          (summary["experiment"] + ":%",))
    for run in experiment:
        run["model"] = _json_field(run.pop("detail"), {}).get("model")
    return {"summary": summary, "experiment_runs": experiment,
            "runs": rows(conn, "SELECT pair_id, arm, task_id, repeat, passed, billing_units, in_tok, cache_w, cache_r, "
                               "out_tok, turns, wall_s, ts FROM ab_runs ORDER BY ts DESC LIMIT 60")}


ROUTES = {
    "/api/summary": api_summary, "/api/tasks": api_tasks, "/api/gate": api_gate, "/api/failures": api_failures,
    "/api/recovery": api_recovery, "/api/connections": api_connections, "/api/ab": api_ab,
    "/api/incidents": api_incidents, "/api/usage": api_usage,
}

# ------------------------------------------------------------------ page
PAGE_PATH = Path(__file__).with_name("static") / "index.html"
_NOT_BUILT = ("<!doctype html><title>BudgetPilot</title><p>The dashboard page has not been built. "
              "Run <code>npm ci &amp;&amp; npm run build</code> in <code>dashboard-ui/</code>.</p>")


_NOT_FOUND = ("<!doctype html><meta charset=utf-8><title>BudgetPilot · Not found</title>"
              "<body style='font-family:sans-serif;max-width:680px;margin:96px auto;padding:0 24px'>"
              "<h1 style='color:#2e7d32'>This page does not exist</h1><p><a href='/'>Back to the dashboard</a></p>")


def load_page() -> str:
    try:
        return PAGE_PATH.read_text(encoding="utf-8")
    except OSError:
        return _NOT_BUILT


# ------------------------------------------------------------------ HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = "BudgetPilotDashboard"
    db_path = None

    def log_message(self, *args):  # silence the default stderr access log
        pass

    def _send(self, status, body, content_type):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; "
                         "img-src data:; font-src data:")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        global _last_request
        _last_request = time.time()
        host = (self.headers.get("Host") or "").split(":")[0].strip("[]").lower()
        if host not in ("127.0.0.1", "localhost", "::1"):
            self._send(403, "forbidden", "text/plain; charset=utf-8")
            return
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            self._send(200, load_page(), "text/html; charset=utf-8")
            return
        route = ROUTES.get(path)
        if route is None:
            if path.startswith("/api/"):
                self._send(404, '{"error":"not found"}', "application/json")
            else:
                self._send(404, _NOT_FOUND, "text/html; charset=utf-8")
            return
        conn = connect(self.db_path)
        try:
            payload = route(conn)
        except Exception as exc:
            payload = {"error": f"{type(exc).__name__}: {exc}"}
        finally:
            if conn is not None:
                conn.close()
        self._send(200, json.dumps(payload), "application/json")


def make_server(port=8765, db_path=None):
    """Bind 127.0.0.1 on `port`, or the next free port."""
    handler = type("BoundHandler", (Handler,), {"db_path": db_path})
    last_error = None
    for candidate in range(port, port + PORT_ATTEMPTS):
        try:
            return ThreadingHTTPServer(("127.0.0.1", candidate), handler)
        except OSError as exc:
            last_error = exc
    raise OSError(f"no free port in {port}-{port + PORT_ATTEMPTS - 1}: {last_error}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="budgetpilot-dashboard")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    server = make_server(args.port)
    pidfile = state.get_bp_home() / "dashboard.pid"
    pidfile.write_text(json.dumps({"pid": os.getpid(), "port": server.server_address[1]}), encoding="utf-8")

    def watchdog():
        while True:
            time.sleep(30)
            if time.time() - _last_request > IDLE_EXIT_SECONDS:
                server.shutdown()
                return

    threading.Thread(target=watchdog, daemon=True).start()
    try:
        from budgetpilot.core import hookdb

        conn = hookdb.open_ready()
        if conn is not None:
            hookdb.heartbeat(conn, "dashboard", "dashboard", {"port": server.server_address[1]}, min_interval=0)
            conn.close()
    except Exception:
        pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        try:
            if json.loads(pidfile.read_text()).get("pid") == os.getpid():
                pidfile.unlink()
        except (OSError, ValueError):
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
