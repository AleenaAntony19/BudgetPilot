# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Python 3.11+ package. The dashboard page is React + TypeScript built with Vite (confirmed) in `dashboard-ui/`, compiled to one HTML file that ships inside the package, so installing needs no Node.

## Users

Two audiences, weighted equally:

- A developer running Claude Code with BudgetPilot, who checks the dashboard during or after a session.
- Evaluators and demo audiences, who need to understand what BudgetPilot does and whether it works.

## Product Purpose

BudgetPilot is a set of Claude Code hooks, a small MCP server and a local dashboard that aim to cut the token cost of coding-agent sessions without lowering task success. It never calls a model itself.

The dashboard's first job is to answer "what went wrong?": failed test runs, recurring failures, what was tried, and which recovery was recommended or chosen.

## Positioning

It sizes each prompt, narrows or blocks wasteful tool calls, limits what a task adds to context, and steps in when tests fail. Every failure is kept in a per-repository fingerprint ledger that survives sessions, so a repeated failure shows what resolved it last time.

## Operating Context

Opened with `bp dashboard` or `bp_dashboard`, served on 127.0.0.1 beside an editor or terminal. Data comes from the local SQLite database and refreshes while a session runs.

## Capabilities and Constraints

- Panels today: status, tokens, savings, usage over time, individual A/B runs, task history, scope and budget, gate decisions, failure fingerprints, recovery, connections.
- The dashboard reads the database read-only, binds to loopback, rejects foreign Host headers and makes no external requests.
- Measured and estimated figures stay clearly separated. Dollar figures appear only for sessions billed per token.
- Scope, gate and recovery views are hidden for hosts where BudgetPilot cannot act.
- Terms: scope 1/2/3, gate verdicts (allow, rewrite, deny, ask), billing units, failure fingerprint, recovery actions (Estimate, Execute, Expand, Escalate).

## Evidence on Hand

One paired A/B result (6 pairs, small synthetic repository): 15.5% fewer billing units, 95% CI 9.8% to 20.4%, 6 of 6 tasks solved in both arms. See `docs/RESULTS.md`. No other savings figure is measured.

## Product Principles

- Never present an estimate as a measurement.
- Observe, never alter: the dashboard changes nothing.
- Local only; nothing leaves the machine.
- Say plainly when there is no data or a feature does not apply to the host.
