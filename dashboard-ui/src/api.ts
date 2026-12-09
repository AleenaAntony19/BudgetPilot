import { useEffect, useState } from "react";

export type Status = "waiting" | "open" | "applied" | "stopped" | "resolved" | "observed" | "unmanaged";

export interface TimelineItem {
  kind: "task" | "gate" | "trim" | "failure";
  ts: number;
  scope?: number;
  mode?: string;
  prompt_tokens_est?: number;
  tool?: string;
  verdict?: string;
  rule?: string;
  reason?: string;
  tokens_avoided_est?: number;
  trimmed_tokens_est?: number;
  signature?: string;
  failure_class?: string;
  attempt?: number;
  recommended?: string;
  chosen?: string | null;
  decided_by?: string | null;
  outcome?: string | null;
}

export interface Incident {
  signature: string;
  repo_id: string;
  failure_class: string;
  count: number;
  first_seen: number;
  last_seen: number;
  sample_message: string;
  actions_tried: string[];
  resolved_by: Record<string, number>;
  status: Status;
  project: string | null;
  latest: null | {
    ts: number;
    attempt: number;
    router_scores: Record<string, number>;
    recommended: string | null;
    chosen: string | null;
    decided_by: string | null;
    outcome: string | null;
  };
  timeline: TimelineItem[];
}

export interface Tokens {
  turns: number;
  input: number;
  cache_write: number;
  cache_read: number;
  output: number;
  thinking: number;
  billing_units: number;
  cache_hit_ratio: number | null;
  ref_usd?: number;
  price_guess: number;
}

export interface Summary {
  as_of: string;
  version: string;
  mode: string;
  budget: string;
  banner: string | null;
  host: string | null;
  hooks_last_seen: number | null;
  mcp_last_seen: number | null;
  billing: { mode: string; provider: string; confidence: string; set_by_user: boolean; mixed: boolean };
  policy: { show_gate: boolean; units_label: string; dollars_label?: string; note: string; show_dollars?: boolean };
  prices: { fetched_at: string | null; stale: boolean };
  drift: null | { message: string | null };
  host_adapter: { name: string; tier_label: string };
  tokens_session: Tokens;
  tokens_24h: Tokens;
  dollar_sessions_24h: number;
  cache_ratio_series: number[];
  cache_drops: number[];
  measured:
    | { available: false }
    | {
        available: true;
        pairs: number;
        mean_change_pct: number;
        ci_low_pct: number;
        ci_high_pct: number;
        observe_pass: number;
        enforce_pass: number;
      };
  estimated: { avoided_by_gate: number; avoided_by_trim: number; overhead: number; net: number };
  task: null | {
    scope: number;
    scope_conf: number;
    mode: string;
    status: string;
    ctx_used_est: number;
    ctx_budget: number;
    out_used: number;
    out_budget: number;
  };
}

export interface Gate {
  counts: Record<string, number>;
  top_rules: { rule: string; verdict: string; n: number; avoided_est: number }[];
  recent: { ts: number; tool: string; verdict: string; rule: string; reason: string }[];
  latency_ms: { mean: number | null; max: number | null };
}

export interface Connections {
  connections: { name: string; kind: string; last_seen: number; detail: Record<string, unknown> }[];
  transcript: null | { transcript_path: string };
  calibration: { ratio: number | null; tasks?: number; ok?: boolean };
  dashboard: { pid: number };
}

export interface Recovery {
  ts: number;
  signature: string | null;
  failure_class: string;
  attempt: number;
  recommended: string | null;
  chosen: string | null;
  decided_by: string | null;
  outcome: string | null;
}

export interface Cost {
  turns: number;
  billing_units: number;
  input: number;
  cache_write: number;
  cache_read: number;
  output: number;
  unpriced_turns: number;
}

export interface Task {
  task_id: string;
  session_id: string;
  ts: number;
  project: string | null;
  scope: number;
  mode: string;
  status: string;
  prompt_tokens_est: number;
  ctx_used_est: number;
  ctx_budget: number;
  out_used: number;
  out_budget: number;
  cost: Cost;
  gate_actions: number;
  trimmed: number;
  failed_runs: number;
  timeline: TimelineItem[];
}

export interface History {
  tasks: Task[];
  total: number;
}

export interface Usage {
  days: (Cost & { day: string })[];
  sessions: (Cost & { session_id: string; project: string | null; last: string })[];
}

export interface AbRun {
  pair_id: string;
  arm: string;
  task_id: string;
  repeat: number;
  passed: number;
  billing_units: number | null;
  turns: number | null;
  wall_s: number | null;
  model: string | null;
}

export interface Ab {
  summary: { available: boolean; experiment?: string };
  experiment_runs: AbRun[];
}

export interface Data {
  recovery: Recovery[];
  summary: Summary;
  incidents: Incident[];
  gate: Gate;
  connections: Connections;
}

async function get<T>(name: string): Promise<T> {
  const response = await fetch(`/api/${name}`, { cache: "no-store" });
  const body = await response.json();
  if (!response.ok || body.error) throw new Error(body.error ?? `HTTP ${response.status}`);
  return body as T;
}

/** Poll every 3 s. The last good data stays on screen when a request fails. */
export function useDashboard() {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stopped = false;
    let timer: number | undefined;
    async function refresh() {
      try {
        const [summary, incidents, gate, connections, recovery] = await Promise.all([
          get<Summary>("summary"),
          get<{ incidents: Incident[] }>("incidents"),
          get<Gate>("gate"),
          get<Connections>("connections"),
          get<{ events: Recovery[] }>("recovery"),
        ]);
        if (!stopped) {
          setData({ summary, incidents: incidents.incidents, gate, connections, recovery: recovery.events });
          setError(null);
        }
      } catch (e) {
        if (!stopped) setError(e instanceof Error ? e.message : String(e));
      }
      if (!stopped) timer = window.setTimeout(refresh, 3000);
    }
    refresh();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, []);

  return { data, error };
}

/** Heavier data that only one view needs: polled every 10 s while that view is open. */
export function useEndpoint<T>(name: string) {
  const [data, setData] = useState<T | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let stopped = false;
    let timer: number | undefined;
    async function refresh() {
      try {
        const body = await get<T>(name);
        if (!stopped) {
          setData(body);
          setFailed(false);
        }
      } catch {
        if (!stopped) setFailed(true);
      }
      if (!stopped) timer = window.setTimeout(refresh, 10000);
    }
    refresh();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [name]);

  return { data, failed };
}
