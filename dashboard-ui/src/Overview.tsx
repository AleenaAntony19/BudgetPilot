import { ArrowRight, ArrowsInLineVertical, ClockCounterClockwise, Funnel, Plus, Signpost } from "@phosphor-icons/react";
import type { Data } from "./api";
import { Reveal, Tagline } from "./motion";
import { action, ago, describeEvent, failureClass, needsAttention, nextStep, statusOf } from "./text";
import { Badge, Command, Icon, Table } from "./ui";

const Action = () => (
  <a className="button button-md" href="#failures">
    See your failures
    <ArrowRight weight="bold" aria-hidden="true" />
  </a>
);

export default function Overview({ data }: { data: Data }) {
  return (
    <>
      <section className="hero">
        <div className="hero-copy">
          <h1 className="heading-1 headline">
            <span>Fewer tokens.</span>
            <span>Clear answers</span>
            <span>when tests fail.</span>
          </h1>
          <p className="title-2 sub">
            For developers using Claude Code. BudgetPilot trims wasteful tool calls, then shows what broke and what to do
            next.
          </p>
          <Action />
          <p className="body-6 note">Switch it off at any time with <Command>bp_mode_off</Command></p>
        </div>
        <div className="showcase">
          <Saving />
          <Glimpse data={data} />
        </div>
      </section>

      {!data.summary.policy.show_gate && (
        <p className="alert body-5">This host is measured only. BudgetPilot records here and does not step in.</p>
      )}

      <Reveal className="chapter">
        <h2 className="heading-3">Where an agent wastes tokens, and what changes</h2>
        <div className="swap-head title-4" aria-hidden="true">
          <span>Without it</span>
          <span />
          <span>With BudgetPilot</span>
        </div>
        <ul className="swap">
          {[
            ["A long file is read from top to bottom.", "The read is narrowed to a 400 line window."],
            ["The whole test suite floods the context.", "On a narrow task, it is denied and a smaller run is offered."],
            ["A failing test starts a round of guessing.", "The failure is classified and one next step is recommended."],
          ].map(([before, after]) => (
            <li key={before}>
              <p className="body-3"><span className="side">Without it: </span>{before}</p>
              <ArrowRight className="mark" aria-hidden="true" />
              <p className="title-2"><span className="side">With BudgetPilot: </span>{after}</p>
            </li>
          ))}
        </ul>
      </Reveal>

      <Reveal className="chapter aside">
        <h2 className="heading-3">What you get</h2>
        <ul className="benefits">
          {[
            [Funnel, "Narrower tool calls", "Broad reads and searches are capped before they run, with no extra model round trip."],
            [ArrowsInLineVertical, "Less noise in context", "Noisy command output is trimmed, and the full text stays on disk."],
            [Signpost, "A next step after a failed test", "You choose to estimate, execute, expand or escalate. You can also decline."],
            [ClockCounterClockwise, "A memory for repeat failures", "Each repository keeps a ledger of what resolved a failure last time."],
          ].map(([Glyph, title, text]) => {
            const G = Glyph as typeof Funnel;
            return (
              <li key={title as string}>
                <G className="mark" aria-hidden="true" />
                <div>
                  <h3 className="title-2">{title as string}</h3>
                  <p className="body-3">{text as string}</p>
                </div>
              </li>
            );
          })}
        </ul>
      </Reveal>

      <Tagline lines={["Every failure leaves a record.", "The next one starts", "with what worked."]} />

      <Reveal className="chapter">
        <h2 className="heading-3">How it works</h2>
        <ol className="steps">
          <li>
            <h3 className="title-1">Size the prompt</h3>
            <p className="body-3">Each prompt gets a scope from 1 to 3, which sets the limits for the task.</p>
          </li>
          <li>
            <h3 className="title-1">Gate each tool call</h3>
            <p className="body-3">Wasteful calls are narrowed or denied before they add to the context.</p>
          </li>
          <li>
            <h3 className="title-1">Recover and record</h3>
            <p className="body-3">A failed test run is fingerprinted, routed to a next step and kept for next time.</p>
          </li>
        </ol>
      </Reveal>

      <Reveal className="chapter" id="proof-detail">
        <h2 className="heading-3">What the first test measured</h2>
        <Table
          head={["Per run", "Observing only", "BudgetPilot on"]}
          numeric={[1, 2]}
          rows={[
            ["Tasks passed", "6 of 6", "6 of 6"],
            ["Mean billing units", "59,299", "49,352"],
            ["Mean model turns", "5.7", "4.3"],
            ["Mean output tokens", "2,259", "1,566"],
          ]}
        />
        <p className="note caption-2">
          Mean change per pair: 15.5% fewer billing units, 95% confidence interval 9.8% to 20.4% fewer. The gate changed
          only 4 calls, so the difference came mainly from the short notes BudgetPilot adds. The test ran before sessions
          were isolated from local settings and has not been repeated, so the size of the saving may differ.
        </p>
      </Reveal>

      <Reveal className="chapter aside">
        <h2 className="heading-3">Questions</h2>
        <div className="faq">
          {[
            ["Does BudgetPilot call a model of its own?", "No. Claude Code stays the model. BudgetPilot acts through hooks around each tool call."],
            ["Do I need an API key?", "No. Keep ANTHROPIC_API_KEY unset, or Claude Code bills the API instead of your plan."],
            ["Where does my data go?", "It stays on your machine. This page is served on 127.0.0.1 and makes no outside requests."],
            ["What if it denies a call I need?", "Repeat the call to override it. After three denials in a task, the gate only observes."],
            ["Can it cap the model's output?", "No. Budgets apply at tool boundaries, and BudgetPilot asks the model to be brief."],
            ["Will I save the same amount?", <>That is not known. One small test measured a saving. To measure your own, run <Command>bp ab smoke</Command></>],
            ["How do I turn it off?", <>Type <Command>bp_mode_off</Command> in Claude Code. To remove the hooks, run <Command>bp uninstall</Command> in a terminal.</>],
          ].map(([q, a]) => (
            <details key={q as string}>
              <summary className="title-3">
                {q}
                <Plus weight="bold" aria-hidden="true" />
              </summary>
              <p className="body-3">{a}</p>
            </details>
          ))}
        </div>
      </Reveal>

      <Reveal className="closing">
        <h2 className="heading-3">Start with what broke</h2>
        <p className="body-3">You can switch BudgetPilot off at any time with <Command>bp_mode_off</Command></p>
        <Action />
      </Reveal>
    </>
  );
}

function jump(event: React.MouseEvent<HTMLAnchorElement>) {
  event.preventDefault(); // the hash selects the view, so scroll without changing it
  document.querySelector(event.currentTarget.getAttribute("href")!)?.scrollIntoView({ block: "start" });
}

/** The published paired test, drawn to scale from a zero baseline. */
function Saving() {
  return (
    <figure className="saving">
      <p className="heading-5">15.5% fewer billing units</p>
      {[
        ["Observing only", "59,299", 100],
        ["BudgetPilot on", "49,352", 83.2],
      ].map(([label, value, width]) => (
        <div key={label as string} className="run caption-1">
          <span>{label}</span>
          <strong>{value}</strong>
          <span className="track">
            <i className={width === 100 ? undefined : "pick"} style={{ left: 0, width: `${width}%` }} />
          </span>
        </div>
      ))}
      <figcaption className="caption-5">
        Mean per run in a first small test: 6{"\u00a0"}pairs, Claude{"\u00a0"}Haiku{"\u00a0"}5.5, synthetic code, all tasks solved. Your own runs are under Savings.{" "}
        <a className="nowrap" href="#proof-detail" onClick={jump}>Read the caveats</a>
      </figcaption>
    </figure>
  );
}

/** The product at a glance: the user's most urgent failure, or a labelled example. */
function Glimpse({ data }: { data: Data }) {
  const real = data.incidents.find(needsAttention) ?? data.incidents[0];
  const events = real
    ? real.timeline.slice(-3).map(describeEvent)
    : [
        { tone: "warn" as const, title: "Gate blocked a Bash call" },
        { tone: "idle" as const, title: "Trimmed noisy Bash output" },
        { tone: "bad" as const, title: "Test run failed, attempt 1" },
      ];
  const step = real ? nextStep(real) : null;
  return (
    <figure className="glimpse">
      <div className="glimpse-body">
        <h2 className="heading-6">{real ? failureClass(real.failure_class) : "Assertion failed"}</h2>
        <Badge tone={real ? statusOf(real).tone : "warn"}>{real ? statusOf(real).label : "Waiting for your choice"}</Badge>
        <pre>{real ? real.sample_message || "No message captured" : "assert -1 == 5"}</pre>
        <ul>
          {events.map((e, i) => (
            <li key={i} className="body-6">
              <Icon tone={e.tone} />
              {e.title}
            </li>
          ))}
        </ul>
        <div className="next">
          <p className="title-3">Next step: {step ? step.title : `Answer the question in Claude Code. ${action("reflect")} is recommended.`}</p>
        </div>
      </div>
      <figcaption className="caption-5">{real ? `From your ledger, last seen ${ago(real.last_seen)}` : "An example, not your data"}</figcaption>
    </figure>
  );
}
