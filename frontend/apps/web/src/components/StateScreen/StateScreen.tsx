import type { ReactNode } from "react";

import { useT } from "../../lib/i18n";
import { cx } from "../../lib/cx";
import { Button } from "../Button/Button";
import s from "./StateScreen.module.css";

/** Loading skeleton; `label` says what is being prepared. */
export function LoadingState({ label }: { label?: string }) {
  const t = useT();
  return (
    <section className={s.skeleton} aria-busy="true" aria-label={label ?? t.states.loading}>
      <span className={s.bar} style={{ width: "40%" }} />
      <span className={s.block} />
      <span className={s.bar} style={{ width: "60%" }} />
      <span className={s.bar} style={{ width: "35%" }} />
      <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>{label ?? t.states.loading}</span>
    </section>
  );
}

/** A failed load. No red: the icon uses the warning (orange) pair. Shows the request id for support. */
export function ErrorState({
  title,
  body,
  onRetry,
  code,
}: {
  title?: string;
  body?: string;
  onRetry?: () => void;
  code?: string | null;
}) {
  const t = useT();
  return (
    <section className={s.box} role="alert">
      <span
        className={s.icon}
        style={{ background: "var(--color-warning-bg)", color: "var(--color-warning-text)" }}
        aria-hidden="true"
      >
        !
      </span>
      <h2 className={s.title}>{title ?? t.states.errorTitle}</h2>
      <p className={s.body}>
        {body ?? t.states.errorBody}
        {code ? ` (${code})` : ""}
      </p>
      {onRetry && (
        <div className={s.actions}>
          <Button onClick={onRetry}>{t.states.retry}</Button>
        </div>
      )}
    </section>
  );
}

export function EmptyState({ title, body, action }: { title?: string; body?: string; action?: ReactNode }) {
  const t = useT();
  return (
    <section className={cx(s.box, s.empty)}>
      <h2 className={s.title} style={{ fontSize: 20 }}>
        {title ?? t.states.emptyTitle}
      </h2>
      {body && <p className={s.body}>{body}</p>}
      {action && <div className={s.actions}>{action}</div>}
    </section>
  );
}

export function DeniedState({ title, body }: { title?: string; body?: string }) {
  const t = useT();
  return (
    <section className={s.box}>
      <span
        className={s.icon}
        style={{ background: "var(--cat-live-bg)", color: "var(--cat-live-text)" }}
        aria-hidden="true"
      >
        <svg
          width="26"
          height="26"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
        >
          <rect x="5" y="11" width="14" height="9" rx="2" />
          <path d="M8 11V8a4 4 0 0 1 8 0v3" />
        </svg>
      </span>
      <h2 className={s.title} style={{ fontSize: 20 }}>
        {title ?? t.states.deniedTitle}
      </h2>
      <p className={s.body}>{body ?? t.states.deniedBody}</p>
    </section>
  );
}

export function OfflineBanner({ onReconnect }: { onReconnect?: () => void }) {
  const t = useT();
  return (
    <div className={s.offline} role="status">
      <span className={s.dot} aria-hidden="true" />
      <span style={{ flex: 1 }}>{t.states.offline}</span>
      {onReconnect && (
        <Button size="small" variant="ghost" onClick={onReconnect} style={{ color: "inherit" }}>
          {t.states.reconnect}
        </Button>
      )}
    </div>
  );
}
