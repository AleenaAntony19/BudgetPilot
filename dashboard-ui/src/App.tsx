import { useEffect, useState } from "react";
import { useDashboard } from "./api";
import Failures from "./Failures";
import Gate from "./Gate";
import History from "./History";
import Nav from "./Nav";
import Overview from "./Overview";
import { NotFound, Privacy } from "./Pages";
import Savings from "./Savings";
import System from "./System";
import { ago, isOld, needsAttention } from "./text";
import { Badge, Command, Icon } from "./ui";

const VIEWS = { overview: "Overview", failures: "Failures", history: "History", savings: "Savings", gate: "Gate", system: "System" } as const;
type View = keyof typeof VIEWS | "privacy" | "missing";

const fromHash = (): View => {
  const name = window.location.hash.slice(1) || "overview";
  return name in VIEWS || name === "privacy" ? (name as View) : "missing";
};

const MODES: Record<string, { label: string; tone: "good" | "warn" | "idle" }> = {
  enforce: { label: "On", tone: "good" },
  observe: { label: "Observing", tone: "warn" },
  off: { label: "Off", tone: "idle" },
};

export default function App() {
  const { data, error } = useDashboard();
  const [view, setView] = useState<View>(fromHash);

  useEffect(() => {
    const onHash = () => {
      setView(fromHash());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const showGate = data?.summary.policy.show_gate ?? true;
  const shown: View = view === "gate" && !showGate ? "failures" : view;

  useEffect(() => {
    document.title = `BudgetPilot · ${shown in VIEWS ? VIEWS[shown as keyof typeof VIEWS] : shown === "privacy" ? "Privacy" : "Not found"}`;
  }, [shown]);

  if (!data) return error ? <Unreachable error={error} /> : <Skeleton />;

  const s = data.summary;
  const mode = MODES[s.mode] ?? { label: s.mode, tone: "idle" as const };
  const attention = data.incidents.filter(needsAttention).length;
  const links = (Object.keys(VIEWS) as (keyof typeof VIEWS)[])
    .filter((v) => v !== "gate" || showGate)
    .map((v) => ({ id: v, label: VIEWS[v], count: v === "failures" ? attention : undefined }));

  return (
    <>
      <a
        className="skip button button-sm"
        href="#main"
        onClick={(e) => {
          e.preventDefault();
          document.getElementById("main")!.focus();
        }}
      >
        Skip to content
      </a>
      <Nav links={links} current={shown} />
      <main id="main" tabIndex={-1}>
        {error && <p className="alert body-5" role="alert">Showing the last data received. The server is not answering. Run <Command>bp dashboard</Command> in a terminal.</p>}
        {s.banner && <p className="alert body-5" role="alert">{s.banner}</p>}
        {["failures", "history", "savings", "gate", "system"].includes(shown) && (s.mode === "off" || isOld(s.hooks_last_seen)) && (
          <p className="notice body-5" role="status">
            <Icon tone="idle" />
            <span>
              {s.mode === "off" ? "BudgetPilot is off, so nothing new is recorded." : "Nothing has been recorded in the last day."}
              {shown !== "system" && ` Hooks last reported ${ago(s.hooks_last_seen)}.`}
              {s.mode === "off" && <> Type <Command>bp_mode_on</Command> in Claude Code to start again.</>}
            </span>
          </p>
        )}
        {shown === "overview" && <Overview data={data} />}
        {shown === "failures" && <Failures data={data} />}
        {shown === "history" && <History data={data} />}
        {shown === "savings" && <Savings data={data} />}
        {shown === "gate" && <Gate data={data} />}
        {shown === "system" && <System data={data} />}
        {shown === "privacy" && <Privacy />}
        {shown === "missing" && <NotFound />}
      </main>
      <footer className="foot caption-5">
        <p className="state">
          <Badge tone={mode.tone}>{mode.label}</Badge>
          <span>{s.budget} budget</span>
          <span>hooks {ago(s.hooks_last_seen)}</span>
          <span>updated {s.as_of}</span>
        </p>
        <p className="state">
          <span>Local only and reads without writing</span>
          <a href="#privacy">Privacy</a>
          <span aria-disabled="true" className="off">Terms {"{{terms}}"}</span>
        </p>
      </footer>
    </>
  );
}

function Skeleton() {
  return (
    <main className="hero" aria-busy="true" aria-label="Loading the dashboard">
      <div className="hero-copy">
        <i className="bone tall" /><i className="bone tall" /><i className="bone" /><i className="bone short" />
      </div>
      <i className="bone panel-bone" />
    </main>
  );
}

function Unreachable({ error }: { error: string }) {
  return (
    <main className="prose">
      <h1 className="heading-3">Cannot read the dashboard data</h1>
      <p className="body-3" role="alert">{error}. Run <Command>bp dashboard</Command> in a terminal, then reload this page.</p>
    </main>
  );
}
