import type { Data } from "./api";
import { ago, modeLabel, plural } from "./text";
import { Block, Command, Table } from "./ui";

export default function System({ data }: { data: Data }) {
  const { summary: s, connections: c } = data;
  const cal = c.calibration;
  return (
    <>
      <h1 className="heading-3">{s.hooks_last_seen ? `Hooks last reported ${ago(s.hooks_last_seen)}` : "The hooks have not reported yet"}</h1>
      <Block title="This installation">
        <Table
          head={["Setting", "Value"]}
          rows={[
            ["Mode", modeLabel(s.mode)],
            ["Budget dial", s.budget],
            ["Host", `${s.host_adapter.name}, ${s.host_adapter.tier_label}${s.host ? `, ${s.host}` : ""}`],
            ["Billing", `${s.billing.mode} (${s.billing.confidence} confidence${s.billing.set_by_user ? ", set by you" : ""}${s.billing.mixed ? ", mixed" : ""})${s.billing.provider === s.billing.mode ? "" : `, ${s.billing.provider}`}`],
            ["Price book", `${(s.prices.fetched_at || "never").slice(0, 10)}${s.prices.stale ? " (stale)" : ""}`],
            ["Price drift", s.drift?.message || "None reported"],
            ["MCP server", ago(s.mcp_last_seen)],
            ["Estimator calibration", cal.ratio == null ? "No data yet" : `estimated / actual = ${cal.ratio} over ${plural(cal.tasks ?? 0, "task")}${cal.ok ? "" : ", outside ±25%"}`],
            ["Version", s.version],
            ["Dashboard process", c.dashboard.pid],
            ["Transcript", <code>{c.transcript?.transcript_path ?? "none yet"}</code>],
          ]}
        />
      </Block>
      <Block title="Connections">
        {c.connections.length ? (
          <Table
            head={["Name", "Kind", "Last seen", "Detail"]}
            rows={c.connections.map((x) => [x.name, x.kind, ago(x.last_seen), <span className="break">{Object.entries(x.detail).filter(([, v]) => v != null).map(([k, v]) => `${k}=${v}`).join(" ")}</span>])}
          />
        ) : (
          <p className="note caption-2">
            No connections yet. Run <Command>bp install</Command>, then start a new Claude Code session.
          </p>
        )}
      </Block>
    </>
  );
}
