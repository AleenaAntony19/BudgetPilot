import { useEffect, useRef, useState, type ReactNode } from "react";

const still = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Rises 32px and fades in the first time it enters the viewport. */
export function Reveal({ children, className = "", id }: { children: ReactNode; className?: string; id?: string }) {
  const ref = useRef<HTMLElement>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setSeen(true);
          observer.disconnect();
        }
      },
      { rootMargin: "0px 0px -8% 0px" },
    );
    observer.observe(ref.current!);
    return () => observer.disconnect();
  }, []);
  return (
    <section ref={ref} id={id} className={`reveal ${seen ? "in" : ""} ${className}`}>
      {children}
    </section>
  );
}

/** Large statement whose words reach full colour one at a time as the reader scrolls. */
export function Tagline({ lines }: { lines: string[] }) {
  const ref = useRef<HTMLElement>(null);
  const total = lines.join(" ").split(" ").length;
  const [lit, setLit] = useState(() => (still() ? total : 0));

  useEffect(() => {
    if (still()) return;
    let frame = 0;
    const measure = () => {
      frame = 0;
      const box = ref.current!.getBoundingClientRect();
      // the first word lights when the block's top passes 80% of the viewport, the last at 35%
      const progress = (window.innerHeight * 0.8 - box.top) / (window.innerHeight * 0.45);
      setLit(Math.max(0, Math.min(total, Math.ceil(progress * total))));
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(measure);
    };
    measure();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, [total]);

  let n = 0;
  return (
    <section ref={ref} className="tagline">
      <p className="heading-2" aria-label={lines.join(" ")}>
        {lines.map((line) => (
          <span key={line} className="line" aria-hidden="true">
            {line.split(" ").map((word) => {
              const on = n++ < lit;
              return (
                <span key={n} className={on ? "word on" : "word"}>
                  {word}{" "}
                </span>
              );
            })}
          </span>
        ))}
      </p>
    </section>
  );
}
