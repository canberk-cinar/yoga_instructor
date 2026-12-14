import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Checkbox, Segmented } from "../../components/Form/Form";
import { Hero } from "../../components/Hero/Hero";
import { Page } from "../../components/Page/Page";
import { ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useT } from "../../lib/i18n";
import { goToCheckout } from "../../lib/payments";
import { errorText } from "../auth/AuthLayout";
import { PaymentHistory } from "../pay/PayPages";

interface PlanSpec {
  audience: "member" | "trainer";
  name: string;
  paid: boolean;
  price_month: number;
  price_year: number;
  commission_pct?: number;
}
interface Row {
  label: string;
  feature: string | null;
  free_note?: string;
  paid_note?: string;
}
interface PlansCatalog {
  plans: Record<string, PlanSpec>;
  comparison: Record<"member" | "trainer", Row[]>;
}

const tl = (n: number) => `₺${n.toLocaleString("tr-TR", { maximumFractionDigits: 1 })}`;
const day = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleDateString("tr-TR", { day: "numeric", month: "long" }) : "";

/** Design: WebPremium (PlanPricing). Trials only, until a payment provider exists. */
export function Premium() {
  const t = useT();
  const auth = useAuth();
  const plan = auth.me!.plan;
  const catalog = useQuery({
    queryKey: ["plans"],
    staleTime: Infinity,
    queryFn: async () => {
      const { data, response } = await api.GET("/api/v1/plans");
      if (!response.ok || !data) throw new Error(String(response.status));
      return data as unknown as PlansCatalog;
    },
  });
  const [audience, setAudience] = useState<"member" | "trainer">("member");
  const [period, setPeriod] = useState<"month" | "year">("year");
  const [confirming, setConfirming] = useState(false);
  const [agree, setAgree] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [buying, setBuying] = useState(false);
  async function buy() {
    setBuying(true);
    setError(null);
    try {
      const co = await unwrap(api.POST("/api/v1/payments/premium", { body: { period } }));
      goToCheckout(co.page_url);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
      setBuying(false);
    }
  }

  async function startTrial() {
    setBusy(true);
    setError(null);
    try {
      await unwrap(api.POST("/api/v1/subscription/trial", { body: { plan: "premium", period } }));
      await auth.reload();
      setConfirming(false);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  async function cancel() {
    setBusy(true);
    try {
      await unwrap(api.POST("/api/v1/subscription/cancel", { body: { audience: "member" } }));
      await auth.reload();
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  if (catalog.isPending)
    return (
      <Page title={t.premium.title}>
        <LoadingState />
      </Page>
    );
  if (catalog.isError)
    return (
      <Page title={t.premium.title}>
        <ErrorState onRetry={() => void catalog.refetch()} />
      </Page>
    );
  const c = catalog.data;
  const [freeSlug, paidSlug] = audience === "member" ? ["free", "premium"] : ["standard", "pro"];
  const free = c.plans[freeSlug]!;
  const paid = c.plans[paidSlug]!;
  const rows = c.comparison[audience];
  const perMonth = period === "year" ? Math.round(paid.price_year / 12) : paid.price_month;
  const onPremium = plan.plan === "premium";

  const list = (isPaid: boolean) => (
    <ul
      style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 10 }}
    >
      {rows.map((r) => {
        const on = isPaid || r.feature === null;
        const note = isPaid ? r.paid_note : r.free_note;
        return (
          <li
            key={r.label}
            style={{
              display: "flex",
              gap: 10,
              fontSize: 14,
              color: on ? undefined : "var(--color-text-secondary)",
            }}
          >
            <span
              aria-hidden="true"
              style={{
                width: 20,
                height: 20,
                flexShrink: 0,
                borderRadius: 999,
                display: "grid",
                placeItems: "center",
                fontSize: 12,
                fontWeight: 600,
                background: isPaid
                  ? "var(--color-lime)"
                  : on
                    ? "var(--color-brand-light)"
                    : "var(--color-disabled)",
                color: isPaid
                  ? "var(--color-on-lime)"
                  : on
                    ? "var(--color-brand-on-light)"
                    : "var(--color-text-secondary)",
              }}
            >
              {on ? "✓" : "–"}
            </span>
            <span>
              {note ? `${r.label} · ${note}` : r.label}
              {!on && <span className="visually-hidden"> (yok)</span>}
            </span>
          </li>
        );
      })}
    </ul>
  );

  return (
    <Page title={t.premium.title} heading={<Hero title={t.premium.title} lead={t.premium.lead} />}>
      {onPremium && (
        <Card as="section" aria-labelledby="sub-h" style={{ borderColor: "var(--color-brand)" }}>
          <h2 id="sub-h" style={{ fontSize: 20 }}>
            {fill(t.premium.successTitle, { plan: plan.name })}
          </h2>
          <span>
            {fill(t.premium[`status_${plan.status as "trialing" | "active" | "canceled"}`] ?? "", {
              date: day(plan.access_until),
            })}
          </span>
          <span style={{ fontSize: 14, color: "var(--color-text-secondary)" }}>
            {fill(t.premium.successBody, { date: day(plan.access_until) })}
          </span>
          <ul style={{ margin: 0 }}>
            {plan.features.map((f) => (
              <li key={f}>{t.premium[`feature_${f}` as "feature_program_chat"] ?? f}</li>
            ))}
          </ul>
          {plan.store ? (
            <span style={{ fontSize: 14 }}>{t.premium.storeManaged}</span>
          ) : (
            plan.status === "active" && <span style={{ fontSize: 14 }}>{t.pay.noRenew}</span>
          )}
          {plan.status === "trialing" && (
            <Button
              variant="secondary"
              loading={busy}
              onClick={() => void cancel()}
              style={{ alignSelf: "flex-start" }}
            >
              {t.premium.cancel}
            </Button>
          )}
        </Card>
      )}

      <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
        <Segmented
          label={t.premium.badge}
          value={audience}
          onChange={setAudience}
          options={[
            ["member", t.premium.forMembers],
            ["trainer", t.premium.forTrainers],
          ]}
        />
        <Segmented
          label={t.premium.yearly}
          value={period}
          onChange={setPeriod}
          options={[
            ["month", t.premium.monthly],
            ["year", `${t.premium.yearly} · ${t.premium.save}`],
          ]}
        />
      </div>

      {error && (
        <div
          role="alert"
          style={{
            padding: "12px 14px",
            borderRadius: 12,
            background: "var(--color-warning-bg)",
            color: "var(--color-warning-text)",
          }}
        >
          {error}
        </div>
      )}

      {confirming ? (
        <Card as="section" aria-labelledby="confirm-h" style={{ maxWidth: 560 }}>
          <h2 id="confirm-h" style={{ fontSize: 22 }}>
            {fill(t.premium.confirmTitle, { plan: paid.name })}
          </h2>
          <p style={{ margin: 0 }}>{fill(t.premium.confirmBody, { plan: paid.name })}</p>
          <Checkbox checked={agree} onChange={setAgree}>
            {t.premium.agree}
          </Checkbox>
          <div style={{ display: "flex", gap: 8 }}>
            <Button onClick={() => void startTrial()} disabled={!agree} loading={busy}>
              {t.premium.start}
            </Button>
            <Button variant="ghost" onClick={() => setConfirming(false)}>
              {t.premium.back}
            </Button>
          </div>
        </Card>
      ) : (
        <div
          style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: 16 }}
        >
          <Card as="article" aria-labelledby="free-h">
            <h2 id="free-h" style={{ fontSize: 20 }}>
              {free.name}
            </h2>
            <span style={{ fontSize: 36, fontWeight: 600, letterSpacing: "-0.03em" }}>
              ₺0{" "}
              <span style={{ fontSize: 15, fontWeight: 500, color: "var(--color-text-secondary)" }}>
                {t.premium.perMonth}
              </span>
            </span>
            <span style={{ fontSize: 14, color: "var(--color-text-secondary)" }}>
              {free.commission_pct
                ? fill(t.premium.commission, { n: free.commission_pct })
                : t.premium.startFree}
            </span>
            {list(false)}
            <Button variant="secondary" disabled>
              {audience === "member" && !onPremium ? t.premium.current : free.name}
            </Button>
          </Card>
          <article
            aria-labelledby="paid-h"
            style={{
              background: "var(--color-brand-dark)",
              color: "#fff",
              borderRadius: "var(--radius-card)",
              padding: 24,
              display: "flex",
              flexDirection: "column",
              gap: 12,
            }}
          >
            <h2 id="paid-h" style={{ fontSize: 20 }}>
              {paid.name}
            </h2>
            <span style={{ fontSize: 36, fontWeight: 600, letterSpacing: "-0.03em" }}>
              {tl(perMonth)}{" "}
              <span style={{ fontSize: 15, fontWeight: 500, color: "rgba(255,255,255,0.7)" }}>
                {t.premium.perMonth}
              </span>
            </span>
            <span style={{ fontSize: 14, color: "rgba(255,255,255,0.74)" }}>
              {period === "year"
                ? fill(t.premium.billedYearly, { price: tl(paid.price_year) })
                : t.premium.billedMonthly}
              {paid.commission_pct ? ` · ${fill(t.premium.commission, { n: paid.commission_pct })}` : ""}
            </span>
            {list(true)}
            {audience === "trainer" ? (
              <Button variant="onHero" disabled>
                {t.premium.trainerSoon}
              </Button>
            ) : (
              <>
                {/* Buying is always possible: a paid period starts where the current access ends. */}
                <Button variant="onHero" loading={buying} onClick={() => void buy()}>
                  {fill(period === "year" ? t.pay.buyYear : t.pay.buyMonth, {
                    price: tl(period === "year" ? paid.price_year : paid.price_month),
                  })}
                </Button>
                {!onPremium && plan.trial_available && (
                  <Button variant="secondary" onClick={() => setConfirming(true)}>
                    {t.premium.tryFree}
                  </Button>
                )}
              </>
            )}
          </article>
        </div>
      )}
      <PaymentHistory />
      <p style={{ margin: 0, fontSize: 12, color: "var(--color-text-secondary)" }}>{t.premium.legal}</p>
    </Page>
  );
}
