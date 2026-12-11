import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button, ButtonLink } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Hero } from "../../components/Hero/Hero";
import { Page } from "../../components/Page/Page";
import { ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { useToast } from "../../components/Toast/Toast";
import { api } from "../../lib/api";
import { useT } from "../../lib/i18n";
import { roomOpen } from "../../lib/live";
import { errorText } from "../auth/AuthLayout";
import { StatusTag, when } from "./Bookings";

const DAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"];
const HOURS = Array.from({ length: 15 }, (_, i) => (7 + i) * 60); // 07:00 … 21:00
const key = (w: number, m: number) => `${w}-${m}`;
const label = (m: number) =>
  `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;

/** Design: WebTrainer (calendar): weekly availability, new requests, upcoming lessons. */
export function TrainerHome() {
  const t = useT();
  return (
    <Page
      title={t.booking.calendarTitle}
      heading={<Hero title={t.booking.calendarTitle} lead={t.booking.calendarLead} />}
    >
      <PayoutWarning />
      <Requests />
      <AvailabilityGrid />
    </Page>
  );
}

function AvailabilityGrid() {
  const t = useT();
  const toast = useToast();
  const q = useQuery({
    queryKey: ["availability"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/availability")),
  });
  const [draft, setDraft] = useState<Set<string> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (q.isPending) return <LoadingState />;
  if (q.isError) return <ErrorState onRetry={() => void q.refetch()} />;
  const on = draft ?? new Set(q.data.slots.map((s) => key(s.weekday, s.minute)));
  const extra = q.data.slots.filter((s) => !HOURS.includes(s.minute)); // kept as they are (e.g. 18:30 set elsewhere)

  function flip(k: string) {
    const next = new Set(on);
    if (next.has(k)) next.delete(k);
    else next.add(k);
    setDraft(next);
  }

  async function save() {
    setBusy(true);
    setError(null);
    try {
      const slots = [...on].map((k) => {
        const [w, m] = k.split("-").map(Number);
        return { weekday: w!, minute: m! };
      });
      for (const s of extra) if (!on.has(key(s.weekday, s.minute))) slots.push(s);
      await unwrap(api.PUT("/api/v1/trainer/availability", { body: { slots } }));
      await q.refetch();
      setDraft(null);
      toast(t.trainer.saved);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card as="section" aria-labelledby="av-h">
      <h2 id="av-h" style={{ fontSize: 20 }}>
        {t.booking.availability}
      </h2>
      <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>{t.booking.availabilityHint}</span>
      <div style={{ overflowX: "auto" }}>
        <table style={{ borderCollapse: "separate", borderSpacing: 4 }}>
          <thead>
            <tr>
              <th />
              {DAYS.map((d) => (
                <th key={d} scope="col" style={{ fontSize: 13, fontWeight: 600 }}>
                  {d}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {HOURS.map((m) => (
              <tr key={m}>
                <th
                  scope="row"
                  style={{
                    fontSize: 12,
                    fontWeight: 500,
                    color: "var(--color-text-secondary)",
                    paddingRight: 6,
                  }}
                >
                  {label(m)}
                </th>
                {DAYS.map((d, w) => {
                  const k = key(w, m);
                  const open = on.has(k);
                  return (
                    <td key={k}>
                      <button
                        type="button"
                        aria-pressed={open}
                        aria-label={`${d} ${label(m)} · ${open ? t.booking.open : t.booking.closed}`}
                        onClick={() => flip(k)}
                        style={{
                          width: 44,
                          height: 28,
                          borderRadius: 8,
                          cursor: "pointer",
                          border: open ? "0" : "1px solid var(--color-line-input)",
                          background: open ? "var(--color-brand)" : "var(--color-card)",
                        }}
                      />
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {error && <div role="alert">{error}</div>}
      <div>
        <Button disabled={!draft} loading={busy} onClick={() => void save()}>
          {t.booking.saveAvailability}
        </Button>
      </div>
    </Card>
  );
}

function Requests() {
  const t = useT();
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["bookings", "trainer"],
    queryFn: () => unwrap(api.GET("/api/v1/bookings", { params: { query: { role: "trainer" } } })),
  });
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  if (q.isPending) return <LoadingState />;
  if (q.isError) return <ErrorState onRetry={() => void q.refetch()} />;
  const pending = q.data.filter((b) => b.status === "requested" && !b.ended).reverse();
  const upcoming = q.data.filter((b) => b.status === "confirmed" && !b.ended).reverse();

  async function act(id: string, what: "accept" | "decline") {
    setBusy(id + what);
    setError(null);
    try {
      const path =
        what === "accept" ? "/api/v1/bookings/{booking_id}/accept" : "/api/v1/bookings/{booking_id}/decline";
      await unwrap(api.POST(path, { params: { path: { booking_id: id } } }));
      await qc.invalidateQueries({ queryKey: ["bookings"] });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 16 }}>
      <Card as="section" aria-labelledby="rq-h">
        <h2 id="rq-h" style={{ fontSize: 20 }}>
          {t.booking.requests} {pending.length > 0 && `· ${pending.length}`}
        </h2>
        {error && <div role="alert">{error}</div>}
        {pending.length === 0 ? (
          <span style={{ color: "var(--color-text-secondary)" }}>{t.booking.requestsEmpty}</span>
        ) : (
          <ul
            style={{
              margin: 0,
              padding: 0,
              listStyle: "none",
              display: "flex",
              flexDirection: "column",
              gap: 12,
            }}
          >
            {pending.map((b) => (
              <li
                key={b.booking_id}
                style={{
                  borderTop: "1px solid var(--color-line)",
                  paddingTop: 12,
                  display: "flex",
                  flexDirection: "column",
                  gap: 6,
                }}
              >
                <strong style={{ fontWeight: 600 }}>{b.other_name}</strong>
                <span style={{ fontSize: 14 }}>
                  {when(b.starts_at)} · {t.booking[`mode_${b.mode as "online"}`]}
                  {b.gym ? ` · ${b.gym.name}` : ""} · {fill(t.booking.price, { n: b.price })}
                </span>
                {b.note && <span style={{ fontSize: 14 }}>“{b.note}”</span>}
                {b.shared_summary && (
                  <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>
                    {t.booking.sharedSummary}: {b.shared_summary}
                  </span>
                )}
                <div style={{ display: "flex", gap: 8 }}>
                  <Button
                    size="small"
                    loading={busy === b.booking_id + "accept"}
                    onClick={() => void act(b.booking_id, "accept")}
                  >
                    {t.booking.accept}
                  </Button>
                  <Button
                    size="small"
                    variant="secondary"
                    loading={busy === b.booking_id + "decline"}
                    onClick={() => void act(b.booking_id, "decline")}
                  >
                    {t.booking.decline}
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Card as="section" aria-labelledby="ls-h">
        <h2 id="ls-h" style={{ fontSize: 20 }}>
          {t.booking.lessons}
        </h2>
        {upcoming.length === 0 ? (
          <span style={{ color: "var(--color-text-secondary)" }}>{t.booking.lessonsEmpty}</span>
        ) : (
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
            {upcoming.map((b) => (
              <li
                key={b.booking_id}
                style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}
              >
                <span style={{ flex: 1 }}>
                  <strong style={{ fontWeight: 600 }}>{b.other_name}</strong> · {when(b.starts_at)}
                  {b.gym ? ` · ${b.gym.name}` : ` · ${t.booking.mode_online}`}
                </span>
                {b.mode === "online" && roomOpen(b.starts_at, b.minutes) ? (
                  <ButtonLink size="small" to={`/room/booking/${b.booking_id}`}>
                    {t.live.enter}
                  </ButtonLink>
                ) : (
                  <StatusTag status={b.status} />
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

function PayoutWarning() {
  const t = useT();
  const q = useQuery({ queryKey: ["earnings"], queryFn: () => unwrap(api.GET("/api/v1/trainer/earnings")) });
  if (!q.data || q.data.account) return null;
  return (
    <Card
      as="section"
      role="note"
      style={{
        flexDirection: "row",
        alignItems: "center",
        gap: 12,
        flexWrap: "wrap",
        borderColor: "var(--cat-strength-accent)",
      }}
    >
      <span style={{ flex: 1, color: "var(--color-warning-text)" }}>{t.income.warnCalendar}</span>
      <ButtonLink size="small" to="/trainer/income">
        {t.income.setup}
      </ButtonLink>
    </Card>
  );
}
