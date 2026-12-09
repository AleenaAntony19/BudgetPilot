import { useState } from "react";
import type { Data, Incident } from "./api";
import { ACTIONS, action, ago, decider, failureClass, isOld, needsAttention, nextStep, outcomeLabel, plural, signed, statusOf } from "./text";
import { Badge, Block, Command, Table, Timeline } from "./ui";

const key = (i: Incident) => `${i.repo_id}:${i.signature}`;
const projectOf = (i: Incident) => i.project ?? "Unknown project";

function headline(incidents: Incident[]) {
  const waiting = incidents.filter((i) => i.status === "waiting" && !isOld(i.last_seen)).length;
  if (waiting) return `${plural(waiting, "failure is", "failures are")} waiting for your choice`;
  const unresolved = incidents.filter(needsAttention).length;
  if (unresolved) return `${plural(unresolved, "failure is", "failures are")} not resolved yet`;
  if (incidents.length) return "Nothing needs your attention";
  return "No test failures recorded yet";
}

export default function Failures({ data }: { data: Data }) {
  const { incidents, summary } = data;
  const [selected, setSelected] = useState<string | null>(null);
  const [project, setProject] = useState("all");
  const [status, setStatus] = useState("all");
  const shown = incidents.filter(
    (i) =>
      (project === "all" || projectOf(i) === project) &&
      (status === "all" || (status === "attention" ? needsAttention(i) : statusOf(i).label === status)),
  );
  const current = shown.find((i) => key(i) === selected) ?? shown.find(needsAttention) ?? shown[0];
  // a chosen value stays listed even when live data no longer contains it
  const options = (values: string[], chosen: string) => [...new Set([...values, ...(["all", "attention"].includes(chosen) ? [] : [chosen])])].sort();
  const clear = () => {
    setProject("all");
    setStatus("all");
  };

  const select = (id: string) => {
    setSelected(id);
    // when the detail sits below the list, bring it into view
    if (window.matchMedia("(max-width: 860px)").matches)
      requestAnimationFrame(() => document.querySelector(".detail")?.scrollIntoView({ block: "start" }));
  };

  if (!incidents.length)
    return (
      <div className="empty">
        <h1 className="heading-3">{headline(incidents)}</h1>
        <p>
          When a test run fails during a Claude Code session, it appears here with its cause, the recommended next step and
          the timeline that led to it.
        </p>
        {summary.mode === "off" && (
          <p>
            BudgetPilot is off, so nothing is being recorded. Type <Command>bp_mode_on</Command> in Claude Code.
          </p>
        )}
      </div>
    );

  return (
    <>
      <h1 className="heading-3">{headline(incidents)}</h1>
      {incidents.length > 1 && (
        <div className="filters" role="group" aria-label="Filter failures">
          <label className="body-5">
            Project
            <select value={project} onChange={(e) => setProject(e.target.value)}>
              <option value="all">All projects</option>
              {options(incidents.map(projectOf), project).map((p) => <option key={p}>{p}</option>)}
            </select>
          </label>
          <label className="body-5">
            Status
            <select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="all">All statuses</option>
              <option value="attention">Needs attention</option>
              {options(incidents.map((i) => statusOf(i).label), status).map((s) => <option key={s}>{s}</option>)}
            </select>
          </label>
          <p className="note caption-2" role="status">Showing {shown.length} of {incidents.length}</p>
          {(project !== "all" || status !== "all") && <button type="button" className="plain button-sm" onClick={clear}>Clear filters</button>}
        </div>
      )}
      {current ? (
        <div className="split">
          <ul className="list" aria-label="Failures">
            {shown.map((i) => (
              <li key={key(i)}>
                <button aria-current={key(i) === key(current)} onClick={() => select(key(i))}>
                  <Badge tone={statusOf(i).tone}>{statusOf(i).label}</Badge>
                  <span className="message">{i.sample_message || "No message captured"}</span>
                  <span className="note caption-2">
                    {failureClass(i.failure_class)} · {projectOf(i)} · seen {plural(i.count, "time")} · {ago(i.last_seen)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <Detail key={key(current)} incident={current} showRecovery={summary.policy.show_gate} />
        </div>
      ) : (
        <p>No failure matches these filters.</p>
      )}
      {summary.policy.show_gate && <Decisions events={data.recovery} />}
    </>
  );
}

function Detail({ incident: i, showRecovery }: { incident: Incident; showRecovery: boolean }) {
  const step = nextStep(i);
  const fixed = Object.entries(i.resolved_by);
  return (
    <article className="detail">
      <header>
        <h2 className="heading-5">{failureClass(i.failure_class)}</h2>
        <Badge tone={statusOf(i).tone}>{statusOf(i).label}</Badge>
        <pre>{i.sample_message || "No message captured"}</pre>
        <p className="note caption-2">
          {i.project && <>In {i.project} · </>}signature <code>{i.signature.slice(0, 8)}</code> · seen {plural(i.count, "time")} ·
          first {ago(i.first_seen)} · last {ago(i.last_seen)}
        </p>
      </header>

      {showRecovery && (
        <div className="next">
          <h3 className="title-2">Next step: {step.title}</h3>
          <p>{step.body}</p>
          {step.command && <Command>{step.command}</Command>}
        </div>
      )}

      <dl className="facts">
        <div>
          <dt>Tried before</dt>
          <dd>{i.actions_tried.map(action).join(", ") || "Nothing yet"}</dd>
        </div>
        <div>
          <dt>Resolved before by</dt>
          <dd>{fixed.map(([k, v]) => `${action(k)} (${plural(v, "time")})`).join(", ") || "Not resolved yet"}</dd>
        </div>
      </dl>

      {showRecovery && i.latest && <Scores incident={i} />}

      <Block title="What happened" note={i.timeline.length ? "The task around the latest occurrence, oldest first." : undefined}>
        {i.timeline.length ? (
          <Timeline events={i.timeline} here={(e) => e.kind === "failure" && e.signature === i.signature} />
        ) : (
          <p className="note caption-2">The task behind this failure is no longer in the database.</p>
        )}
      </Block>
    </article>
  );
}

/** Router utility per recovery action: one series, bars measured from zero. */
function Scores({ incident }: { incident: Incident }) {
  const latest = incident.latest!;
  const entries = Object.entries(latest.router_scores).sort((a, b) => b[1] - a[1]);
  if (!entries.length) return null;
  const low = Math.min(0, ...entries.map(([, v]) => v));
  const span = Math.max(0, ...entries.map(([, v]) => v)) - low || 1;
  return (
    <Block title="How the options scored" note="Expected value of each recovery action (router estimate). Higher is better.">
      <ul className="scores">
        {entries.map(([id, v]) => (
          <li key={id} title={`${action(id)}: ${v}`}>
            <span className="who">
              <strong>{action(id)}</strong>
              {id === latest.recommended && <em>recommended</em>}
              <small>{ACTIONS[id]?.meaning}</small>
            </span>
            <span className="track">
              <i
                className={id === latest.recommended ? "pick" : undefined}
                style={{ left: `${(100 * (Math.min(v, 0) - low)) / span}%`, width: `${(100 * Math.abs(v)) / span}%` }}
              />
            </span>
            <span className="value">{signed(v.toFixed(2))}</span>
          </li>
        ))}
      </ul>
    </Block>
  );
}

function Decisions({ events }: { events: Data["recovery"] }) {
  return (
    <Block title="All recovery decisions" note="The newest 25, across every failure.">
      {events.length ? (
        <Table
          head={["When", "Signature", "Class", "Attempt", "Recommended", "Chosen", "By", "Outcome"]}
          numeric={[3]}
          rows={events.map((e) => [
            <span className="nowrap">{ago(e.ts)}</span>,
            <code>{(e.signature ?? "").slice(0, 8)}</code>,
            failureClass(e.failure_class),
            e.attempt,
            action(e.recommended),
            action(e.chosen),
            decider(e.decided_by),
            outcomeLabel(e.outcome),
          ])}
        />
      ) : (
        <p className="note caption-2">No recovery decisions yet.</p>
      )}
    </Block>
  );
}
