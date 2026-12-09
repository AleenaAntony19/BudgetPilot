import type { Incident, Status, TimelineItem } from "./api";

export const num = (n: number | null | undefined) =>
  n == null ? "–" : n.toLocaleString("en-US", { maximumFractionDigits: 0 });

/** A true minus sign, so negative figures line up and read as numbers. */
export const signed = (x: number | string) => String(x).replace(/^-/, "\u2212");

export const isOld = (ts: number | null | undefined) => !!ts && Date.now() / 1000 - ts > 86400;

export const MODE_LABEL: Record<string, string> = { enforce: "on", observe: "observing", off: "off" };
export const modeLabel = (mode: string | undefined) => (mode ? (MODE_LABEL[mode] ?? mode) : "–");

export const decider = (by: string | null | undefined) => (by === "human" ? "You" : by === "auto" ? "Automatic" : "–");

const OUTCOMES: Record<string, string> = { resolved: "Resolved", observed: "Observed only", not_managed: "Not managed", attempt_cap: "Attempt limit reached" };
export const outcomeLabel = (outcome: string | null | undefined) => (outcome ? (OUTCOMES[outcome] ?? outcome) : "–");

const RULES: Record<string, string> = {
  bash_full_suite: "Full test run blocked",
  bash_find_root: "Whole disk search blocked",
  bash_ls_recursive: "Recursive listing blocked",
  bash_grep_recursive: "Recursive search blocked",
  bash_cat_large: "Large file dump blocked",
  bash_ok: "Command allowed",
  read_window: "Long read narrowed",
  read_file_cap: "File read limit reached",
  read_unmanaged: "Read left unmanaged",
  read_ok: "Read allowed",
  named_first_read: "Named file read",
  grep_head_limit: "Search results capped",
  grep_repo_wide: "Search of everything blocked",
  grep_unmanaged: "Search left unmanaged",
  grep_ok: "Search allowed",
  glob_repo_wide: "Listing every file blocked",
  glob_ok: "File listing allowed",
  edit_too_large: "Oversized edit blocked",
  edit_repeats_failed_fix: "Failed fix tried again",
  edit_new_file: "New file allowed",
  edit_ok: "Edit allowed",
  duplicate_retry: "Identical retry blocked",
  budget_reached: "Task budget reached",
  recovery_pending: "Waiting for a recovery choice",
  override: "Repeated call let through",
  unmanaged_tool: "Tool not managed",
};
export const ruleName = (id: string | undefined) => (id ? (RULES[id] ?? id.replace(/_/g, " ")) : "–");

/** The gate's stored verdict in words. In observe mode it records what it would have done. */
export const verdictName = (v: string) => (v === "context" ? "note" : v.replace(/_/g, " "));

const GATE_DID: Record<string, string> = { rewrite: "narrowed", deny: "blocked", ask: "asked about", context: "added a note to" };
const GATE_WOULD: Record<string, string> = { would_rewrite: "would narrow", would_deny: "would block", would_ask: "would ask about" };

export const compact = (n: number) => n.toLocaleString("en-US", { notation: "compact", maximumFractionDigits: 1 });
export const shortDay = (date: Date) => date.toLocaleDateString("en-GB", { day: "numeric", month: "short" });

export const percent = (x: number | null | undefined) => (x == null ? "–" : `${(100 * x).toFixed(1)}%`);

export function ago(ts: number | null | undefined) {
  if (!ts) return "never";
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 90) return `${Math.round(s)} s ago`;
  if (s < 5400) return `${Math.round(s / 60)} min ago`;
  if (s < 172800) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}

export const clock = (ts: number) =>
  new Date(ts * 1000).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit" });

export const plural = (n: number, one: string, many = `${one}s`) => `${num(n)} ${n === 1 ? one : many}`;

export const ACTIONS: Record<string, { label: string; meaning: string }> = {
  replan: { label: "Estimate", meaning: "Restore the files and plan again" },
  reflect: { label: "Execute", meaning: "Retry with the smallest fix" },
  expand_scope: { label: "Expand", meaning: "Widen the scope and read the likely cause" },
  escalate: { label: "Escalate", meaning: "Suggest a stronger model (advice only)" },
  retry: { label: "Retry", meaning: "Continue as before" },
  deny: { label: "Deny", meaning: "Continue unmanaged for this task" },
  mode_off: { label: "Mode off", meaning: "Switch BudgetPilot off" },
  stop: { label: "Stop", meaning: "Stop and report to the user" },
};

export const action = (id: string | null | undefined) => (id ? (ACTIONS[id]?.label ?? id) : "–");

export const CLASSES: Record<string, string> = {
  syntax_or_lint: "Syntax or lint error",
  assertion_local: "Assertion failed",
  symbol_outside_touched: "Missing name or import",
  regression_elsewhere: "Broke a test elsewhere",
  repeat_signature: "Same failure again",
  capability_gap: "Missing tool or capability",
  env_or_flaky: "Environment or flaky",
};

export const failureClass = (id: string | undefined) => (id ? (CLASSES[id] ?? id) : "Failure");

export const STATUS: Record<Status, { label: string; tone: "warn" | "bad" | "good" | "idle" }> = {
  waiting: { label: "Waiting for your choice", tone: "warn" },
  open: { label: "Unresolved", tone: "bad" },
  applied: { label: "Fix in progress", tone: "warn" },
  stopped: { label: "Stopped", tone: "bad" },
  resolved: { label: "Resolved", tone: "good" },
  observed: { label: "Observed only", tone: "idle" },
  unmanaged: { label: "Not managed", tone: "idle" },
};

/** A choice asked more than a day ago is no longer shown as if someone is waiting for it. */
export const statusOf = (i: Incident) =>
  i.status === "waiting" && isOld(i.last_seen) ? { label: "Never answered", tone: "warn" as const } : STATUS[i.status];

export const needsAttention = (i: Incident) => ["waiting", "open", "applied", "stopped"].includes(i.status);

/** What happens next, and the command to type when there is one. Mirrors core/recovery_flow.py. */
export function nextStep(i: Incident): { title: string; body: string; command?: string } {
  const recommended = action(i.latest?.recommended);
  const chosen = action(i.latest?.chosen);
  if (i.status === "waiting" && isOld(i.last_seen))
    return {
      title: "This choice was never answered.",
      body: "It was asked more than a day ago. If that session has ended, there is nothing to answer. Type this to check:",
      command: "bp_status",
    };
  switch (i.status) {
    case "waiting":
      return {
        title: `Answer the question in Claude Code. ${recommended} is recommended.`,
        body: "BudgetPilot has paused for your decision. The choice is made in your Claude Code session; this page only reads.",
      };
    case "applied":
      return {
        title: `${chosen} was chosen. Run the failing test again.`,
        body: "It is marked resolved when a test run passes in the same task.",
      };
    case "stopped":
      return {
        title: "Read what failed and take over.",
        body: "The task used all its recovery attempts, so BudgetPilot told the agent to stop and report.",
      };
    case "resolved":
      return { title: "Nothing to do. A later test run passed.", body: "The action that was applied is credited below." };
    case "observed":
      return {
        title: "Turn BudgetPilot on to get recovery help.",
        body: "This failure was recorded in observe mode, which never intervenes. Type this in Claude Code:",
        command: "bp_mode_on",
      };
    case "unmanaged":
      return {
        title: "Fix it in your session as usual.",
        body: "Recovery was declined or skipped for this task, so BudgetPilot is only recording.",
      };
    default:
      return {
        title: "Check the current task in Claude Code.",
        body: "No recovery outcome is recorded for this failure yet. Type this to see the current task:",
        command: "bp_status",
      };
  }
}

export function describeEvent(e: TimelineItem): { title: string; detail?: string; tone: "bad" | "warn" | "good" | "idle" } {
  if (e.kind === "task")
    return { title: `Prompt sized as scope ${e.scope}`, detail: `~${num(e.prompt_tokens_est)} prompt tokens (estimate), mode ${modeLabel(e.mode)}`, tone: "idle" };
  if (e.kind === "gate")
    return {
      title: `Gate ${GATE_DID[e.verdict ?? ""] ?? GATE_WOULD[e.verdict ?? ""] ?? "acted on"} a ${e.tool} call`,
      detail: e.reason || ruleName(e.rule),
      tone: e.verdict === "deny" ? "warn" : "idle",
    };
  if (e.kind === "trim")
    return { title: `Trimmed noisy ${e.tool} output`, detail: `~${num(e.trimmed_tokens_est)} tokens held back (estimate)`, tone: "idle" };
  const parts = [`Recommended ${action(e.recommended)}`];
  if (e.chosen) parts.push(`${action(e.chosen)} chosen${e.decided_by === "human" ? " by you" : e.decided_by === "auto" ? " automatically" : ""}`);
  if (e.outcome === "resolved") parts.push("a later run passed");
  else if (e.outcome === "observed") parts.push("observed only");
  else if (e.outcome === "not_managed") parts.push("not managed");
  else if (e.outcome === "attempt_cap") parts.push("attempt limit reached");
  else if (e.outcome) parts.push(`note: ${e.outcome}`);
  return { title: `Test run failed, attempt ${e.attempt}: ${failureClass(e.failure_class)}`, detail: parts.join(" · "), tone: e.outcome === "resolved" ? "good" : "bad" };
}
