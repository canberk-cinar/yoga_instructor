import { type FormEvent, type ReactNode, useEffect } from "react";
import { Link } from "react-router";

import { CoachMark } from "../../components/CoachMark/CoachMark";
import { useT } from "../../lib/i18n";
import s from "./AuthLayout.module.css";

export { s as authStyles };

/** The design's AuthFlow frame: brand panel on the left (hidden on narrow screens), form on the right. */
export function AuthLayout({
  title,
  lead,
  onSubmit,
  children,
}: {
  title: string;
  lead?: ReactNode;
  onSubmit?: (e: FormEvent) => void;
  children: ReactNode;
}) {
  const t = useT();
  useEffect(() => {
    document.title = `${title} · Forma`;
  }, [title]);
  return (
    <div className={s.root}>
      <aside className={s.brand}>
        <Link to="/login" className={s.logo}>
          {t.brand}
          <span aria-hidden="true" />
        </Link>
        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          <p className={s.tagline}>{t.auth.tagline}</p>
          <ul className={s.perks}>
            {t.auth.perks.split("|").map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </div>
        <div className={s.coach}>
          <CoachMark who="atlas" size={40} />
          <span>{t.auth.coachLine}</span>
        </div>
      </aside>
      <main id="main" className={s.main}>
        <form className={s.form} onSubmit={onSubmit} noValidate>
          <Link to="/login" className={`${s.logo} ${s.mobileLogo}`}>
            {t.brand}
          </Link>
          <h1 className={s.title}>{title}</h1>
          {lead && <p className={s.lead}>{lead}</p>}
          {children}
        </form>
      </main>
    </div>
  );
}

/** The backend's {"detail"} as one line for a form alert. */
export function errorText(e: unknown, fallback: string): string {
  const detail = (e as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail[0] && typeof detail[0] === "object" && "msg" in detail[0]) {
    return String((detail[0] as { msg: unknown }).msg);
  }
  return fallback;
}
