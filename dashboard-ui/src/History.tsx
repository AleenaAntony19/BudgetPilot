import { useEndpoint, type Data, type History as Tasks, type Task } from "./api";
import { clock, isOld, modeLabel, num, plural, shortDay } from "./text";
import { Badge, Block, Pending, Timeline } from "./ui";

export default function History({ data }: { data: Data }) {
  const { data: history, failed } = useEndpoint<Tasks>("tasks");
  const { policy, mode } = data.summary;
  if (!history)
    return (
      <>
        <h1 className="heading-3">Task history</h1>
        <Pending failed={failed} />
      </>
    );
  if (!history.tasks.length)
    return (
      <div className="empty">
        <h1 className="heading-3">No tasks recorded yet</h1>
        <p>Each prompt you send while BudgetPilot is recording appears here with what it cost and what happened.</p>
        {mode === "off" && <p>BudgetPilot is off, so nothing is being recorded.</p>}
      </div>
    );

  const sessions = new Map<string, Task[]>();
  for (const t of history.tasks) sessions.set(t.session_id, [...(sessions.get(t.session_id) ?? []), t]);
  const unpriced = history.tasks.reduce((n, t) => n + t.cost.unpriced_turns, 0);

  return (
    <>
      <h1 className="heading-3">
        {plural(history.total, "task")} recorded
      </h1>
      <p className="note body-6">
        Each prompt is one task. Prompt text is not stored, so tasks are listed by time. Cost is shown in {policy.units_label}.
        {history.total > history.tasks.length && ` Showing the newest ${history.tasks.length}.`}
        {unpriced > 0 && ` ${plural(unpriced, "turn has", "turns have")} no known price and count as zero.`}
      </p>
      {[...sessions].map(([id, tasks]) => {
        const sum = (f: (t: Task) => number) => tasks.reduce((n, t) => n + f(t), 0);
        return (
          <Block
            key={id}
            title={`${tasks[0].project ?? "Unknown project"}, ${shortDay(new Date(tasks[0].ts * 1000))}`}
            note={`${plural(tasks.length, "task")} · ${num(sum((t) => t.cost.billing_units))} billing units · ${plural(sum((t) => t.cost.turns), "turn")} · session ${id.slice(0, 8)}`}
          >
            <ul className="tasks">
              {tasks.map((t) => <Row key={t.task_id} task={t} showGate={policy.show_gate} />)}
            </ul>
          </Block>
        );
      })}
    </>
  );
}

function Row({ task: t, showGate }: { task: Task; showGate: boolean }) {
  const happened = [
    t.failed_runs > 0 && plural(t.failed_runs, "failed test run"),
    showGate && t.gate_actions > 0 && plural(t.gate_actions, "gate action"),
    t.trimmed > 0 && plural(t.trimmed, "output trimmed", "outputs trimmed"),
  ].filter(Boolean);
  // without a gate the story holds only what was measured
  const events = showGate ? t.timeline : t.timeline.filter((e) => e.kind === "trim");
  return (
    <li>
      <details>
        <summary>
          <span className="when title-4">{clock(t.ts)}{showGate && ` · scope ${t.scope}`}</span>
          <span className="what">
            {happened.length ? <Badge tone={t.failed_runs ? "bad" : "idle"}>{happened.join(", ")}</Badge> : <span className="note caption-2">Nothing intervened</span>}
          </span>
          <span className="cost body-6">{t.cost.turns ? `${num(t.cost.billing_units)} units` : "No usage recorded"}</span>
        </summary>
        <div className="story">
          <dl className="facts">
            <Fact name="Model turns" value={num(t.cost.turns)} />
            <Fact name="Output tokens" value={num(t.cost.output)} />
            <Fact name="Prompt size (estimate)" value={`~${num(t.prompt_tokens_est)} tokens`} />
            {showGate && <Fact name="Tool context (estimate)" value={`${num(t.ctx_used_est)} of ${num(t.ctx_budget)}`} />}
            {showGate && <Fact name="Output budget" value={`${num(t.out_used)} of ${num(t.out_budget)}`} />}
            <Fact name="Mode" value={modeLabel(t.mode)} />
            <Fact name="State" value={t.status === "active" && isOld(t.ts) ? "never closed" : t.status} />
          </dl>
          {events.length > 0 && <Timeline events={events} />}
        </div>
      </details>
    </li>
  );
}

function Fact({ name, value }: { name: string; value: string }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>{value}</dd>
    </div>
  );
}
