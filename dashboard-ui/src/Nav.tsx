import { useEffect, useState } from "react";

export interface Link {
  id: string;
  label: string;
  count?: number;
}

/** A floating bar sized to its content; on narrow screens the links move into a full height panel. */
export default function Nav({ links, current }: { links: Link[]; current: string }) {
  const [open, setOpen] = useState(false);

  useEffect(() => setOpen(false), [current]);
  useEffect(() => {
    document.body.classList.toggle("menu-open", open);
    // while the panel covers the page, keyboard and screen reader users stay inside the menu
    document.querySelectorAll<HTMLElement>("main, .foot").forEach((el) => (el.inert = open));
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    const wide = window.matchMedia("(min-width: 721px)");
    const onWide = () => wide.matches && setOpen(false);
    window.addEventListener("keydown", onKey);
    wide.addEventListener("change", onWide);
    return () => {
      window.removeEventListener("keydown", onKey);
      wide.removeEventListener("change", onWide);
    };
  }, [open]);

  // On Overview the hash does not change, so the click has to close the menu and return to the top itself.
  const home = () => {
    setOpen(false);
    const smooth = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: 0, behavior: smooth ? "smooth" : "auto" });
  };

  const items = links.map((l, i) => (
    <a
      key={l.id}
      href={`#${l.id}`}
      className="title-4"
      aria-current={l.id === current ? "page" : undefined}
      style={{ "--delay": `${Math.min(i * 60, 400)}ms` } as React.CSSProperties}
      onClick={() => setOpen(false)}
    >
      {l.label}
      {!!l.count && <span className="count caption-3" aria-label={`${l.count} need attention`}>{l.count}</span>}
    </a>
  ));

  return (
    <>
      <nav className="nav" aria-label="Views">
        <a className="brand title-3" href="#overview" onClick={home}>BudgetPilot</a>
        <div className="links">{items}</div>
        <button className="toggle" aria-expanded={open} aria-controls="menu" aria-label={open ? "Close menu" : "Open menu"} onClick={() => setOpen(!open)}>
          <i />
          <i />
        </button>
      </nav>
      <div id="menu" className={open ? "panel open" : "panel"} inert={!open}>
        {items}
      </div>
    </>
  );
}
