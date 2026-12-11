import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { Button, ButtonLink } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Page } from "../../components/Page/Page";
import { LoadingState } from "../../components/StateScreen/StateScreen";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useT } from "../../lib/i18n";
import { lira } from "../../lib/payments";
import { errorText } from "../auth/AuthLayout";

const box = { maxWidth: 560, margin: "0 auto", width: "100%" } as const;

/** Where the provider sends the browser back: the outcome is read from the API (which asks the provider). */
export function PayResult() {
  const t = useT();
  const auth = useAuth();
  const { orderId } = useParams();
  const known = orderId && orderId !== "unknown";
  const q = useQuery({
    queryKey: ["order", orderId],
    enabled: !!known,
    queryFn: async () => {
      const o = await unwrap(
        api.GET("/api/v1/payments/orders/{order_id}", { params: { path: { order_id: orderId! } } }),
      );
      if (o.status === "paid" && o.purpose === "premium") await auth.reload(); // the plan changed
      return o;
    },
  });
  if (!known)
    return (
      <Page title={t.pay.resultTitle}>
        <Card as="section" role="alert" style={box}>
          {t.pay.unknown}
        </Card>
      </Page>
    );
  if (q.isPending)
    return (
      <Page title={t.pay.resultTitle}>
        <LoadingState />
      </Page>
    );
  if (q.isError)
    return (
      <Page title={t.pay.resultTitle}>
        <Card as="section" role="alert" style={box}>
          {t.pay.unknown}
        </Card>
      </Page>
    );
  const o = q.data;
  const ok = o.status === "paid" || o.status === "refunded" || o.status === "partially_refunded";
  const title = ok ? t.pay.success : o.status === "pending" ? t.pay.pending : t.pay.failed;
  const body = ok
    ? fill(t.pay.successBody, { what: o.description })
    : o.status === "pending"
      ? t.pay.pendingBody
      : t.pay.failedBody;
  return (
    <Page title={title} heading={null}>
      <Card as="section" aria-labelledby="pr-h" style={box}>
        <h1 id="pr-h" style={{ fontSize: 28 }}>
          {title}
        </h1>
        <p style={{ margin: 0 }} role={ok ? "status" : "alert"}>
          {body}
        </p>
        <strong style={{ fontWeight: 600 }}>
          {o.description} · {fill(t.pay.amount, { n: lira(o.amount) })}
        </strong>
        {o.status === "pending" ? (
          <Button onClick={() => void q.refetch()}>{t.pay.refresh}</Button>
        ) : (
          <ButtonLink to={o.return_to}>{ok ? t.pay.continue : t.pay.retry}</ButtonLink>
        )}
      </Card>
    </Page>
  );
}

/** Development only: stands in for the provider's card page. */
export function FakeCheckout() {
  const t = useT();
  const navigate = useNavigate();
  const { token } = useParams();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function finish(success: boolean) {
    setBusy(true);
    try {
      const o = await unwrap(
        api.POST("/api/v1/payments/fake/{token}/complete", {
          params: { path: { token: token! } },
          body: { success },
        }),
      );
      void navigate(`/pay/result/${o.order_id}`, { replace: true });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
      setBusy(false);
    }
  }
  return (
    <Page title={t.pay.fakeTitle} heading={null}>
      <Card as="section" aria-labelledby="fk-h" style={{ ...box, borderStyle: "dashed" }}>
        <h1 id="fk-h" style={{ fontSize: 28 }}>
          {t.pay.fakeTitle}
        </h1>
        <p style={{ margin: 0 }}>{t.pay.fakeBody}</p>
        {error && <div role="alert">{error}</div>}
        <div style={{ display: "flex", gap: 8 }}>
          <Button loading={busy} onClick={() => void finish(true)}>
            {t.pay.fakePay}
          </Button>
          <Button variant="secondary" disabled={busy} onClick={() => void finish(false)}>
            {t.pay.fakeFail}
          </Button>
        </div>
      </Card>
    </Page>
  );
}

/** "Ödemelerim": every order with its refunds. */
export function PaymentHistory() {
  const t = useT();
  const q = useQuery({ queryKey: ["orders"], queryFn: () => unwrap(api.GET("/api/v1/payments/orders")) });
  if (!q.data) return null;
  return (
    <Card as="section" aria-labelledby="ph-h">
      <h2 id="ph-h" style={{ fontSize: 20 }}>
        {t.pay.history}
      </h2>
      {q.data.length === 0 ? (
        <span style={{ color: "var(--color-text-secondary)" }}>{t.pay.historyEmpty}</span>
      ) : (
        <ul
          style={{
            margin: 0,
            padding: 0,
            listStyle: "none",
            display: "flex",
            flexDirection: "column",
            gap: 8,
          }}
        >
          {q.data.map((o) => (
            <li
              key={o.order_id}
              style={{
                display: "flex",
                gap: 8,
                flexWrap: "wrap",
                fontSize: 14,
                borderTop: "1px solid var(--color-line)",
                paddingTop: 8,
              }}
            >
              <span style={{ flex: 1 }}>
                {new Date(o.created_at).toLocaleDateString("tr-TR")} · {o.description}
              </span>
              <span>{fill(t.pay.amount, { n: lira(o.amount) })}</span>
              {o.status !== "pending" && o.status !== "failed" && (
                <Link to={`/pay/receipt/${o.order_id}`}>{t.income.receipt}</Link>
              )}
              <span style={{ color: "var(--color-text-secondary)" }}>
                {t.pay[`status_${o.status as "paid"}`]}
                {o.refunded_amount > 0 ? ` · ${fill(t.pay.refunded, { n: lira(o.refunded_amount) })}` : ""}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

/** A printable receipt (informational; the official e-archive invoice is issued separately). */
export function Receipt() {
  const t = useT();
  const { me } = useAuth();
  const { orderId } = useParams();
  const q = useQuery({
    queryKey: ["order", orderId],
    queryFn: () =>
      unwrap(api.GET("/api/v1/payments/orders/{order_id}", { params: { path: { order_id: orderId! } } })),
  });
  if (!q.data)
    return (
      <Page title={t.income.receiptTitle}>
        <LoadingState />
      </Page>
    );
  const o = q.data;
  const row = (k: string, v: string) => (
    <div
      style={{
        display: "flex",
        justifyContent: "space-between",
        gap: 16,
        padding: "8px 0",
        borderTop: "1px solid var(--color-line)",
      }}
    >
      <span style={{ color: "var(--color-text-secondary)" }}>{k}</span>
      <span style={{ textAlign: "right" }}>{v}</span>
    </div>
  );
  return (
    <Page title={t.income.receiptTitle} heading={null}>
      <Card as="article" aria-labelledby="rc-h" style={box}>
        <h1 id="rc-h" style={{ fontSize: 28 }}>
          {t.income.receiptTitle}
        </h1>
        <div>
          {row(t.income.orderNo, o.order_id.slice(0, 8).toUpperCase())}
          {row(t.income.date, new Date(o.paid_at ?? o.created_at).toLocaleString("tr-TR"))}
          {row(t.income.seller, "Forma")}
          {row(t.income.buyer, me?.user.display_name ?? me?.user.email ?? "")}
          {row(t.income.item, o.description)}
          {row(t.income.total, `₺${lira(o.amount)}`)}
          {o.refunded_amount > 0 &&
            row(t.pay[`status_${o.status as "refunded"}`], `₺${lira(o.refunded_amount)}`)}
        </div>
        <p style={{ margin: 0, fontSize: 12, color: "var(--color-text-secondary)" }}>
          {t.income.receiptNote}
        </p>
        <div className="no-print">
          <Button variant="secondary" onClick={() => window.print()}>
            {t.income.print}
          </Button>
        </div>
      </Card>
    </Page>
  );
}
