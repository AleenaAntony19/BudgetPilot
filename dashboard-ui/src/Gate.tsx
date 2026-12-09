import type { Data } from "./api";
import { ago, modeLabel, num, plural, ruleName, verdictName } from "./text";
import { Block, Table } from "./ui";

const VERDICTS: Record<string, string> = { allow: "allowed", rewrite: "narrowed", deny: "denied", ask: "asked about", context: "given a note" };

export default function Gate({ data }: { data: Data }) {
  const { gate, summary } = data;
  const t = summary.task;
  const acted = Object.entries(gate.counts).filter(([k]) => k !== "allow").reduce((n, [, v]) => n + v, 0);
  const total = Object.values(gate.counts).reduce((n, v) => n + v, 0);
  return (
    <>
      <h1 className="heading-3">{total ? `The gate acted on ${num(acted)} of ${plural(total, "tool call")}` : "The gate has not seen a tool call yet"}</h1>

      <Block title="Latest task">
        {t ? (
          <>
            <p>
              Scope {t.scope} (confidence {t.scope_conf.toFixed(2)}), mode {modeLabel(t.mode)}, {t.status}.
            </p>
            <Meter label="Context added by tools (estimate)" used={t.ctx_used_est} budget={t.ctx_budget} />
            <Meter label="Output" used={t.out_used} budget={t.out_budget} />
          </>
        ) : (
          <p className="note caption-2">No task yet.</p>
        )}
      </Block>

      {total > 0 && (
        <>
          <Block title="Rules that acted" note={Object.entries(gate.counts).map(([k, v]) => `${num(v)} ${VERDICTS[k] ?? k}`).join(" · ")}>
            {gate.top_rules.length ? (
              <Table
                head={["Rule", "Verdict", "Times", "Tokens avoided (estimate)"]}
                numeric={[2, 3]}
                rows={gate.top_rules.map((r) => [<span title={r.rule}>{ruleName(r.rule)}</span>, verdictName(r.verdict), num(r.n), num(r.avoided_est)])}
              />
            ) : (
              <p className="note caption-2">Every call was allowed unchanged.</p>
            )}
          </Block>
          <Block title="Last 10 decisions">
            <Table head={["When", "Tool", "Verdict", "Rule", "Reason"]} rows={gate.recent.map((r) => [<span className="nowrap">{ago(r.ts)}</span>, r.tool, verdictName(r.verdict), <span title={r.rule}>{ruleName(r.rule)}</span>, r.reason || (r.verdict === "allow" ? "Allowed unchanged" : "–")])} />
          </Block>
        </>
      )}
    </>
  );
}

function Meter({ label, used, budget }: { label: string; used: number; budget: number }) {
  const over = used > budget;
  return (
    <div className="meter">
      <span>
        {label}: <strong>{num(used)}</strong> of {num(budget)}
        {over ? " (over budget)" : ""}
      </span>
      <span className="track">
        <i className={over ? "over" : "pick"} style={{ left: 0, width: `${budget ? Math.min(100, (100 * used) / budget) : 0}%` }} />
      </span>
    </div>
  );
}
