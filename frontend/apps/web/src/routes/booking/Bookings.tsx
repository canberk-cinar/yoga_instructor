import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button, ButtonLink } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Tag } from "../../components/Chip/Chip";
import { Page } from "../../components/Page/Page";
import { EmptyState, ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { useToast } from "../../components/Toast/Toast";
import { api } from "../../lib/api";
import { useT } from "../../lib/i18n";
import { roomOpen } from "../../lib/live";
import { goToCheckout } from "../../lib/payments";
import { errorText } from "../auth/AuthLayout";

const TZ = "Europe/Istanbul";
export const when = (iso: string) =>
  new Date(iso).toLocaleString("tr-TR", {
    timeZone: TZ,
    day: "numeric",
    month: "long",
    weekday: "short",
    hour: "2-digit",
    minute: "2-digit",
  });

type B = {
  booking_id: string;
  other_id: string;
  other_name: string;
  mode: string;
  gym: { name: string } | null;
  starts_at: string;
  minutes: number;
  price: number;
  status: string;
  free_cancel: boolean;
  ended: boolean;
  can_review: boolean;
  note: string | null;
  shared_summary: string | null;
  paid: boolean;
};

export function StatusTag({ status }: { status: string }) {
  const t = useT();
  const tone =
    status === "confirmed" || status === "completed"
      ? "brand"
      : status === "requested"
        ? "warning"
        : "negative";
  return <Tag tone={tone}>{t.booking[`status_${status as "requested"}`] ?? status}</Tag>;
}

/** The member's bookings: cancel before the lesson, review after it. */
export function Bookings() {
  const t = useT();
  const q = useQuery({
    queryKey: ["bookings", "member"],
    queryFn: () => unwrap(api.GET("/api/v1/bookings", { params: { query: { role: "member" } } })),
  });
  if (q.isPending)
    return (
      <Page title={t.booking.bookingsTitle}>
        <LoadingState />
      </Page>
    );
  if (q.isError)
    return (
      <Page title={t.booking.bookingsTitle}>
        <ErrorState onRetry={() => void q.refetch()} />
      </Page>
    );
  const live = q.data.filter((b) => !b.ended && (b.status === "requested" || b.status === "confirmed"));
  const rest = q.data.filter((b) => !live.includes(b));
  return (
    <Page title={t.booking.bookingsTitle}>
      {q.data.length === 0 ? (
        <EmptyState
          title={t.booking.bookingsEmpty}
          action={<ButtonLink to="/explore?tab=trainers">{t.booking.findTrainer}</ButtonLink>}
        />
      ) : (
        <>
          <Section title={t.booking.upcoming} items={[...live].reverse()} />
          <Section title={t.booking.past} items={rest} />
        </>
      )}
    </Page>
  );
}

function Section({ title, items }: { title: string; items: B[] }) {
  if (items.length === 0) return null;
  return (
    <section aria-label={title} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <h2 style={{ fontSize: 20 }}>{title}</h2>
      {items.map((b) => (
        <Item key={b.booking_id} b={b} />
      ))}
    </section>
  );
}

function Item({ b }: { b: B }) {
  const t = useT();
  const qc = useQueryClient();
  const toast = useToast();
  const [asking, setAsking] = useState(false);
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const [reviewing, setReviewing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const refresh = () => qc.invalidateQueries({ queryKey: ["bookings"] });

  async function cancel() {
    setBusy(true);
    try {
      await unwrap(
        api.POST("/api/v1/bookings/{booking_id}/cancel", { params: { path: { booking_id: b.booking_id } } }),
      );
      await refresh();
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
      setAsking(false);
    }
  }

  async function review() {
    setBusy(true);
    try {
      await unwrap(
        api.POST("/api/v1/bookings/{booking_id}/review", {
          params: { path: { booking_id: b.booking_id } },
          body: { rating, comment: comment.trim() || null },
        }),
      );
      toast(t.booking.reviewed);
      setReviewing(false);
      await refresh();
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  const [paying, setPaying] = useState(false);
  async function pay() {
    setPaying(true);
    setError(null);
    try {
      const co = await unwrap(
        api.POST("/api/v1/payments/booking/{booking_id}", { params: { path: { booking_id: b.booking_id } } }),
      );
      goToCheckout(co.page_url);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
      setPaying(false);
    }
  }

  const cancellable = !b.ended && (b.status === "requested" || b.status === "confirmed");
  return (
    <Card as="article" aria-label={`${b.other_name} · ${when(b.starts_at)}`}>
      <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
        <strong style={{ fontWeight: 600, flex: 1 }}>{b.other_name}</strong>
        {b.paid && <Tag tone="brand">{t.pay.paid}</Tag>}
        <StatusTag status={b.status} />
      </div>
      <span>
        {when(b.starts_at)} · {b.minutes} dk · {t.booking[`mode_${b.mode as "online"}`]}
        {b.gym ? ` · ${b.gym.name}` : ""} · {fill(t.booking.price, { n: b.price })}
      </span>
      {error && <div role="alert">{error}</div>}
      {b.status === "confirmed" && !b.paid && b.price > 0 && !b.ended && (
        <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <Button size="small" loading={paying} onClick={() => void pay()}>
            {fill(t.pay.pay, { n: b.price })}
          </Button>
          <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>{t.pay.payDeadline}</span>
        </div>
      )}
      {b.mode === "online" && b.status === "confirmed" && roomOpen(b.starts_at, b.minutes) && (
        <div>
          <ButtonLink size="small" to={`/room/booking/${b.booking_id}`}>
            {t.live.enter}
          </ButtonLink>
        </div>
      )}
      {cancellable && !asking && (
        <div>
          <Button variant="secondary" size="small" onClick={() => setAsking(true)}>
            {t.booking.cancel}
          </Button>
        </div>
      )}
      {asking && (
        <div
          role="group"
          aria-label={t.booking.cancelConfirm}
          style={{
            display: "flex",
            flexDirection: "column",
            gap: 8,
            padding: 12,
            borderRadius: 12,
            background: "var(--color-subtle)",
          }}
        >
          <span>{t.booking.cancelConfirm}</span>
          {b.paid && (
            <span style={{ color: b.free_cancel ? undefined : "var(--color-warning-text)" }}>
              {b.free_cancel ? t.pay.refundFull : t.booking.cancelLate}
            </span>
          )}
          <div style={{ display: "flex", gap: 8 }}>
            <Button size="small" loading={busy} onClick={() => void cancel()}>
              {t.booking.cancelYes}
            </Button>
            <Button size="small" variant="ghost" onClick={() => setAsking(false)}>
              {t.booking.cancelNo}
            </Button>
          </div>
        </div>
      )}
      {b.can_review && !reviewing && (
        <div>
          <Button size="small" onClick={() => setReviewing(true)}>
            {t.booking.review}
          </Button>
        </div>
      )}
      {reviewing && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void review();
          }}
          style={{ display: "flex", flexDirection: "column", gap: 8 }}
        >
          <fieldset style={{ border: 0, padding: 0, margin: 0, display: "flex", gap: 4 }}>
            <legend style={{ fontWeight: 600, marginBottom: 4 }}>{t.booking.rating}</legend>
            {[1, 2, 3, 4, 5].map((n) => (
              <button
                key={n}
                type="button"
                aria-label={fill(t.booking.star, { n })}
                aria-pressed={rating === n}
                onClick={() => setRating(n)}
                style={{
                  fontSize: 24,
                  background: "none",
                  border: 0,
                  cursor: "pointer",
                  color: n <= rating ? "#C99A00" : "var(--color-line-input)",
                  padding: 2,
                }}
              >
                ★
              </button>
            ))}
          </fieldset>
          <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <span>{t.booking.comment}</span>
            <textarea
              value={comment}
              maxLength={600}
              rows={3}
              onChange={(e) => setComment(e.target.value)}
              style={{
                font: "inherit",
                padding: 12,
                borderRadius: 12,
                border: "1px solid var(--color-line-input)",
                background: "var(--color-card)",
                color: "inherit",
              }}
            />
          </label>
          <div>
            <Button type="submit" size="small" disabled={rating === 0} loading={busy}>
              {t.booking.sendReview}
            </Button>
          </div>
        </form>
      )}
    </Card>
  );
}
