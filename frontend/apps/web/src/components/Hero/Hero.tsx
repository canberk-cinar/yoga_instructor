import type { ReactNode } from "react";

import s from "./Hero.module.css";

/** The one dark surface of a screen (design rule: at most one hero and one lime button per screen). */
export function Hero({
  title,
  lead,
  children,
}: {
  title: ReactNode;
  lead?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <header className={s.hero}>
      <svg className={s.rings} aria-hidden="true" width="620" height="620" viewBox="0 0 620 620" fill="none">
        {[150, 220, 290].map((r, i) => (
          <circle
            key={r}
            cx="310"
            cy="310"
            r={r}
            stroke="#fff"
            strokeOpacity={i === 2 ? 0.045 : 0.06}
            strokeWidth="2"
          />
        ))}
      </svg>
      <h1 className={s.title}>{title}</h1>
      {lead && <p className={s.lead}>{lead}</p>}
      {children && <div className={s.actions}>{children}</div>}
    </header>
  );
}
