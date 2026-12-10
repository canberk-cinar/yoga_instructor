import { Link } from "react-router";

import { useAuth } from "../../lib/auth";
import { useT } from "../../lib/i18n";
import { ButtonLink } from "../Button/Button";

/** Design: LockedFeature. Shown instead of a Premium screen on the Free plan. */
export function LockedFeature({
  title,
  body,
  perks,
  back,
}: {
  title: string;
  body: string;
  perks: string[];
  back: string;
}) {
  const t = useT();
  return (
    <section
      aria-labelledby="locked-h"
      style={{
        width: "100%",
        maxWidth: 560,
        margin: "0 auto",
        background: "var(--color-card)",
        border: "1px solid var(--color-line)",
        borderRadius: 26,
        overflow: "hidden",
      }}
    >
      <div
        style={{
          background: "var(--color-brand-dark)",
          color: "#fff",
          padding: "26px 26px 22px",
          display: "flex",
          flexDirection: "column",
          gap: 14,
        }}
      >
        <span style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span
            aria-hidden="true"
            style={{
              width: 44,
              height: 44,
              borderRadius: 14,
              background: "rgba(255,255,255,0.12)",
              display: "grid",
              placeItems: "center",
            }}
          >
            <svg
              width="22"
              height="22"
              viewBox="0 0 24 24"
              fill="none"
              stroke="var(--color-lime)"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <rect x="5" y="11" width="14" height="9" rx="2" />
              <path d="M8 11V8a4 4 0 0 1 8 0v3" />
            </svg>
          </span>
          <span
            style={{
              fontSize: 12,
              fontWeight: 600,
              padding: "4px 12px",
              borderRadius: 999,
              background: "var(--color-lime)",
              color: "var(--color-on-lime)",
            }}
          >
            {t.premium.lockedChip}
          </span>
        </span>
        <h1 id="locked-h" style={{ fontSize: 28, lineHeight: 1.12, letterSpacing: "-0.03em" }}>
          {title}
        </h1>
        <span style={{ fontSize: 15, color: "rgba(255,255,255,0.8)" }}>{body}</span>
      </div>
      <div style={{ padding: "22px 26px 26px", display: "flex", flexDirection: "column", gap: 16 }}>
        <ul
          style={{
            margin: 0,
            padding: 0,
            listStyle: "none",
            display: "flex",
            flexDirection: "column",
            gap: 10,
          }}
        >
          {perks.map((p) => (
            <li key={p} style={{ display: "flex", gap: 10, fontSize: 14 }}>
              <span
                aria-hidden="true"
                style={{
                  width: 20,
                  height: 20,
                  flexShrink: 0,
                  borderRadius: 999,
                  background: "var(--color-brand-light)",
                  color: "var(--color-brand-on-light)",
                  display: "grid",
                  placeItems: "center",
                  fontSize: 12,
                  fontWeight: 600,
                }}
              >
                ✓
              </span>
              {p}
            </li>
          ))}
        </ul>
        <ButtonLink to="/premium" block>
          {t.premium.tryFree}
        </ButtonLink>
        <span style={{ display: "flex", justifyContent: "center", gap: 16, fontSize: 14 }}>
          <Link to="/premium" style={{ color: "var(--color-brand-text)", fontWeight: 600 }}>
            {t.premium.compare}
          </Link>
          <Link to={back} style={{ color: "var(--color-text-secondary)" }}>
            {t.premium.notNow}
          </Link>
        </span>
        <span style={{ textAlign: "center", fontSize: 12, color: "var(--color-text-secondary)" }}>
          {t.premium.lockedNote}
        </span>
      </div>
    </section>
  );
}

/** True when the member plan includes `feature`. */
export function useFeature(feature: string): boolean {
  const { me } = useAuth();
  return !!me?.plan.features.includes(feature);
}
