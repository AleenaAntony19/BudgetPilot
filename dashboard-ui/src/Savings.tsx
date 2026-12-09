import { useState } from "react";
import type { Data, Summary, Tokens } from "./api";
import { num, percent, plural, signed } from "./text";
import { AbRuns, UsageOverTime } from "./Trends";
import { Block, Command, Table } from "./ui";

export default function Savings({ data }: { data: Data }) {
  const s = data.summary;
  const e = s.estimated;
  return (
    <>
      <h1 className="heading-3">{measuredHeadline(s)}</h1>
      <Measured summary={s} />
      {s.measured.available && <AbRuns />}

      <Block title="Estimated, not measured" note="Counted from BudgetPilot's own token estimates.">
        <Table
          head={["Source", "Tokens"]}
          numeric={[1]}
          rows={[
            ["Avoided by the gate", `~${num(e.avoided_by_gate)}`],
            ["Avoided by trimming output", `~${num(e.avoided_by_trim)}`],
            ["BudgetPilot's own overhead", `~${num(e.overhead)}`],
            [<strong>Net</strong>, <strong>~{num(e.net)}</strong>],
          ]}
        />
      </Block>

      <UsageOverTime />

      <Block title="Token use" note="Read from the Claude Code session transcript. Thinking tokens are included in output.">
        <TokenTable s={s} />
        <p className="note caption-2">
          {s.policy.note}
          {s.dollar_sessions_24h ? ` Dollars for the last 24 hours count only the ${plural(s.dollar_sessions_24h, "session")} billed per token.` : ""}
        </p>
      </Block>

      <Block
        title="Cache hit ratio per turn"
        note={s.cache_drops.length ? `${plural(s.cache_drops.length, "drop")} of more than 20 points, marked in red.` : "Latest session, oldest turn first."}
      >
        <CacheChart values={s.cache_ratio_series} drops={s.cache_drops} />
      </Block>
    </>
  );
}

function measuredHeadline(s: Summary) {
  const m = s.measured;
  if (!m.available) return "No measured savings yet";
  const change = Math.abs(m.mean_change_pct);
  if (m.ci_low_pct <= 0 && m.ci_high_pct >= 0) return "No clear difference in billing units yet";
  return `${change}% ${m.mean_change_pct < 0 ? "fewer" : "more"} billing units with BudgetPilot on`;
}

function Measured({ summary }: { summary: Summary }) {
  const m = summary.measured;
  if (!m.available)
    return (
      <p>
        Only a paired A/B run counts as a measurement. Run <Command>bp ab smoke</Command> in a terminal to make one.
      </p>
    );
  const bound = Math.max(5, Math.ceil(Math.max(Math.abs(m.ci_low_pct), Math.abs(m.ci_high_pct)) / 5) * 5);
  const at = (v: number) => `${(50 * (v + bound)) / bound}%`;
  return (
    <>
      <p>
        Measured over {plural(m.pairs, "paired run")}, comparing on with observing only. Tasks passed: observe {m.observe_pass}/
        {m.pairs}, on {m.enforce_pass}/{m.pairs}.
      </p>
      <figure className="interval">
        <div className="axis" role="img" aria-label={`Mean change ${m.mean_change_pct}%, 95% interval ${m.ci_low_pct}% to ${m.ci_high_pct}%`}>
          <span className="zero" />
          <span className="range" style={{ left: at(m.ci_low_pct), width: `calc(${at(m.ci_high_pct)} - ${at(m.ci_low_pct)})` }} />
          <span className="mean" style={{ left: at(m.mean_change_pct) }} />
        </div>
        <div className="ticks">
          <span>−{bound}% fewer</span>
          <span>no change</span>
          <span>+{bound}% more</span>
        </div>
        <figcaption className="note caption-2">
          Mean {signed(m.mean_change_pct)}%, 95% confidence interval {signed(m.ci_low_pct)}% to {signed(m.ci_high_pct)}%. A small sample: read it with care.
        </figcaption>
      </figure>
    </>
  );
}

function TokenTable({ s }: { s: Summary }) {
  const a = s.tokens_session;
  const b = s.tokens_24h;
  const row = (label: string, f: (t: Tokens) => string) => [label, f(a), f(b)];
  const rows = [
    row("Turns", (t) => num(t.turns)),
    row("Input", (t) => num(t.input)),
    row("Cache write", (t) => num(t.cache_write)),
    row("Cache read", (t) => num(t.cache_read)),
    row("Output", (t) => num(t.output)),
    row("Thinking", (t) => num(t.thinking)),
    row(s.policy.units_label.charAt(0).toUpperCase() + s.policy.units_label.slice(1), (t) => num(t.billing_units)),
    row("Cache hit ratio", (t) => percent(t.cache_hit_ratio)),
  ];
  if (a.ref_usd != null || b.ref_usd != null)
    rows.push(row(s.policy.dollars_label || "API equivalent estimate", (t) => (t.ref_usd == null ? "–" : `$${t.ref_usd.toFixed(4)}${t.price_guess ? " (price guessed)" : ""}`)));
  return <Table head={["Measure", "Latest session", "Last 24 hours"]} numeric={[1, 2]} rows={rows} />;
}

function CacheChart({ values, drops }: { values: number[]; drops: number[] }) {
  const [hover, setHover] = useState<number | null>(null);
  if (values.length < 2) return <p className="note caption-2">Needs at least two turns.</p>;
  const x = (i: number) => (100 * i) / (values.length - 1);
  const y = (v: number) => 100 - 100 * v;
  const shown = hover ?? values.length - 1;
  return (
    <figure className="chart">
      <div className="plot-row">
        <div className="y" aria-hidden="true"><span>100%</span><span>50%</span><span>0%</span></div>
        <div
          className="plot"
          tabIndex={0}
          aria-label="Cache hit ratio per turn. Use the arrow keys to read each turn."
          onPointerMove={(e) => {
            const box = e.currentTarget.getBoundingClientRect();
            setHover(Math.max(0, Math.min(values.length - 1, Math.round(((e.clientX - box.left) / box.width) * (values.length - 1)))));
          }}
          onPointerLeave={() => setHover(null)}
          onKeyDown={(e) => {
            if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
            e.preventDefault();
            setHover(Math.max(0, Math.min(values.length - 1, shown + (e.key === "ArrowLeft" ? -1 : 1))));
          }}
        >
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
            {[0, 50, 100].map((g) => <line key={g} className="grid" x1="0" x2="100" y1={g} y2={g} />)}
            <polyline points={values.map((v, i) => `${x(i)},${y(v)}`).join(" ")} />
          </svg>
          {drops.map((i) => <span key={i} className="dot drop" style={{ left: `${x(i)}%`, top: `${y(values[i])}%` }} />)}
          <span className="dot" style={{ left: `${x(shown)}%`, top: `${y(values[shown])}%` }} />
        </div>
      </div>
      <figcaption className="note caption-2" aria-live="polite">
        Turn {shown + 1} of {values.length}: <strong>{percent(values[shown])}</strong>
        {drops.includes(shown) ? " (sharp drop)" : ""}
      </figcaption>
      <details>
        <summary>Show as a table</summary>
        <Table head={["Turn", "Cache hit ratio"]} numeric={[1]} rows={values.map((v, i) => [i + 1, percent(v)])} />
      </details>
    </figure>
  );
}
