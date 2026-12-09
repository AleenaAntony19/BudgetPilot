import { useState } from "react";
import { useEndpoint, type Ab, type AbRun, type Usage } from "./api";
import { compact, num, plural, shortDay, signed } from "./text";
import { Badge, Block, Pending, Table } from "./ui";

/** Every run behind the measured headline, one row per pair. */
export function AbRuns() {
  const { data, failed } = useEndpoint<Ab>("ab");
  if (!data) return <Block title="Runs behind this result"><Pending failed={failed} /></Block>;
  const pairs = new Map<string, Record<string, AbRun>>();
  for (const run of data.experiment_runs) pairs.set(run.pair_id, { ...pairs.get(run.pair_id), [run.arm]: run });
  if (!pairs.size) return null;
  const models = [...new Set(data.experiment_runs.map((r) => r.model).filter(Boolean))].join(", ");
  return (
    <Block
      title="Runs behind this result"
      note={`Experiment ${data.summary.experiment}${models ? `, model ${models}` : ""}. Each row is one task run both ways. Change is in billing units, and a negative figure means fewer.`}
    >
      <Table
        head={["Task", "Observing only", "BudgetPilot on", "Change"]}
        numeric={[3]}
        rows={[...pairs.values()].map((p) => {
          const first = p.observe ?? p.enforce;
          const both = p.observe?.billing_units && p.enforce?.billing_units != null;
          return [
            <span className="arm">
              <code className="id">{first.task_id.split("_").map((part, i) => <span key={i}>{i > 0 && <>_<wbr /></>}{part}</span>)}</code>
              <span className="note caption-5">repeat {first.repeat + 1}</span>
            </span>,
            <Arm run={p.observe} />,
            <Arm run={p.enforce} />,
            both ? `${signed(((100 * (p.enforce.billing_units! - p.observe.billing_units!)) / p.observe.billing_units!).toFixed(1))}%` : "Not counted",
          ];
        })}
      />
    </Block>
  );
}

function Arm({ run }: { run?: AbRun }) {
  if (!run) return <>Not run</>;
  return (
    <span className="arm">
      <Badge tone={run.passed ? "good" : "bad"}>{run.passed ? "Passed" : "Failed"}</Badge>
      <span className="nowrap">{num(run.billing_units)} units</span>
      <span className="note caption-5">
        {plural(run.turns ?? 0, "turn")}
        {run.wall_s != null && ` in ${Math.round(run.wall_s)} s`}
      </span>
    </span>
  );
}

interface Point {
  id: string;
  label: string;
  units: number;
  turns: number;
}

export function UsageOverTime() {
  const { data, failed } = useEndpoint<Usage>("usage");
  const [by, setBy] = useState<"day" | "session">("day");
  const points: Point[] = !data
    ? []
    : by === "day"
      ? data.days.map((d) => ({ id: d.day, label: shortDay(new Date(`${d.day}T00:00:00`)), units: d.billing_units, turns: d.turns }))
      : data.sessions.map((s) => ({ id: s.session_id, label: `${shortDay(new Date(s.last))}, ${s.project ?? "unknown project"}`, units: s.billing_units, turns: s.turns }));
  const unpriced = data?.days.reduce((n, d) => n + d.unpriced_turns, 0) ?? 0;
  return (
    <Block
      title="Billing units over time"
      note={`${by === "day" ? "The 30 days up to the latest recorded turn." : "The newest 20 sessions, oldest first."} Totals depend on how much work was done, so a lower bar does not prove a saving. Only paired runs measure that.`}
    >
      <div className="toggle-set" role="group" aria-label="Group usage">
        {(["day", "session"] as const).map((g) => (
          <button key={g} type="button" className="button-sm" aria-pressed={by === g} onClick={() => setBy(g)}>
            By {g}
          </button>
        ))}
      </div>
      {!data ? <Pending failed={failed} /> : points.length ? <Bars key={by} points={points} /> : <p className="note caption-2">No usage recorded yet.</p>}
      {unpriced > 0 && <p className="note caption-2">{plural(unpriced, "turn has", "turns have")} no known price and count as zero.</p>}
    </Block>
  );
}

/** One series of totals from a zero baseline. */
function Bars({ points }: { points: Point[] }) {
  const [pick, setPick] = useState<number | null>(null);
  const last = points.length - 1;
  const shown = Math.min(pick ?? last, last);
  const max = Math.max(...points.map((p) => p.units)) || 1;
  const now = points[shown];
  return (
    <figure className="chart">
      <div className="plot-row">
        <div className="y" aria-hidden="true"><span>{compact(max)}</span><span>{compact(max / 2)}</span><span>0</span></div>
        <div
          className="plot bars"
          tabIndex={0}
          aria-label="Billing units. Use the arrow keys to read each bar."
          onPointerLeave={() => setPick(null)}
          onKeyDown={(e) => {
            if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
            e.preventDefault();
            setPick(Math.max(0, Math.min(last, shown + (e.key === "ArrowLeft" ? -1 : 1))));
          }}
        >
          {points.map((p, i) => (
            <span key={p.id} className={i === shown ? "col on" : "col"} onPointerEnter={() => setPick(i)} onPointerDown={() => setPick(i)}>
              <i style={{ height: `${(100 * p.units) / max}%`, minHeight: p.units ? 2 : 0 }} />
            </span>
          ))}
        </div>
      </div>
      <div className="ticks under" aria-hidden="true">
        <span>{points[0].label}</span>
        {last > 0 && <span>{points[last].label}</span>}
      </div>
      <figcaption className="note caption-2" aria-live="polite">
        {now.label}: <strong>{num(now.units)}</strong> billing units in {plural(now.turns, "turn")}
        {now.turns > 0 && `, ${num(now.units / now.turns)} per turn`}
      </figcaption>
      <details>
        <summary>Show as a table</summary>
        <Table
          head={["When", "Billing units", "Turns", "Units per turn"]}
          numeric={[1, 2, 3]}
          rows={points.map((p) => [p.label, num(p.units), num(p.turns), p.turns ? num(p.units / p.turns) : "–"])}
        />
      </details>
    </figure>
  );
}
