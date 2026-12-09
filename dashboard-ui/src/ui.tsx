import { Check, CheckCircle, Copy, MinusCircle, Warning, XCircle } from "@phosphor-icons/react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { TimelineItem } from "./api";
import { Reveal } from "./motion";
import { clock, describeEvent } from "./text";

export type Tone = "warn" | "bad" | "good" | "idle";

const ICONS = { warn: Warning, bad: XCircle, good: CheckCircle, idle: MinusCircle };

export function Icon({ tone }: { tone: Tone }) {
  const Glyph = ICONS[tone];
  return <Glyph className={`icon ${tone}`} weight="bold" aria-hidden="true" />;
}

export function Badge({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <span className="badge">
      <Icon tone={tone} />
      {children}
    </span>
  );
}

export function Block({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <Reveal className="block">
      <h2 className="heading-6">{title}</h2>
      {note && <p className="note caption-2">{note}</p>}
      {children}
    </Reveal>
  );
}

export function Table({ head, rows, numeric = [] }: { head: string[]; rows: ReactNode[][]; numeric?: number[] }) {
  const cls = (i: number) => (numeric.includes(i) ? "n" : undefined);
  return (
    <div className="scroll" tabIndex={0} role="group" aria-label={`Table: ${head.filter(Boolean).join(", ")}`}>
      <table>
        <thead>
          <tr>{head.map((h, i) => <th key={i} className={cls(i)}>{h}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, r) => (
            <tr key={r}>{row.map((cell, i) => <td key={i} className={cls(i)}>{cell}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** A command with a copy button. If the clipboard is refused, the text is selected instead. */
export function Command({ children }: { children: string }) {
  const [said, setSaid] = useState("");
  const code = useRef<HTMLElement>(null);
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(children);
      setSaid("Copied");
    } catch {
      window.getSelection()?.selectAllChildren(code.current!);
      setSaid("Selected, copy with your keyboard");
    }
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setSaid(""), 2000);
  };

  return (
    <span className="cmd">
      <code ref={code}>{children}</code>
      <button type="button" onClick={copy} aria-label={`Copy ${children}`} title="Copy">
        {said === "Copied" ? <Check weight="bold" aria-hidden="true" /> : <Copy weight="bold" aria-hidden="true" />}
      </button>
      <span className={said ? "said caption-5 on" : "said caption-5"} role="status">{said}</span>
    </span>
  );
}

export function Timeline({ events, here }: { events: TimelineItem[]; here?: (e: TimelineItem) => boolean }) {
  return (
    <ol className="timeline">
      {events.map((e, n) => {
        const text = describeEvent(e);
        return (
          <li key={n} className={here?.(e) ? "here" : undefined}>
            <Icon tone={text.tone} />
            <div>
              <strong>{text.title}</strong>
              {text.detail && <p>{text.detail}</p>}
              <time>{clock(e.ts)}</time>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

export function Pending({ failed }: { failed: boolean }) {
  return failed ? (
    <p className="alert body-5" role="alert">
      This part could not be loaded and is being retried. If you just updated BudgetPilot, restart the dashboard.
    </p>
  ) : (
    <i className="bone panel-bone" aria-label="Loading" />
  );
}
