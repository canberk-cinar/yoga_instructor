import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useParams } from "react-router";

import { Button, ButtonLink } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Chip } from "../../components/Chip/Chip";
import { Checkbox, Segmented } from "../../components/Form/Form";
import { Page } from "../../components/Page/Page";
import { ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { api } from "../../lib/api";
import { useT } from "../../lib/i18n";
import { errorText } from "../auth/AuthLayout";

type Mode = "online" | "in_person";
const TZ = "Europe/Istanbul";
const dayKey = (iso: string) => new Date(iso).toLocaleDateString("sv-SE", { timeZone: TZ }); // YYYY-MM-DD
const hhmm = (iso: string) =>
  new Date(iso).toLocaleTimeString("tr-TR", { timeZone: TZ, hour: "2-digit", minute: "2-digit" });
const dayLabel = (key: string) => {
  const d = new Date(`${key}T12:00:00Z`);
  return {
    w: d.toLocaleDateString("tr-TR", { weekday: "short", timeZone: TZ }),
    n: d.toLocaleDateString("tr-TR", { day: "numeric", timeZone: TZ }),
    long: d.toLocaleDateString("tr-TR", { day: "numeric", month: "long", weekday: "long", timeZone: TZ }),
  };
};

/** Design: WebBooking (no payment step until W8: the price is paid to the trainer). */
export function Book() {
  const t = useT();
  const { trainerId } = useParams();
  const profile = useQuery({
    queryKey: ["trainer", trainerId],
    queryFn: () =>
      unwrap(api.GET("/api/v1/trainers/{trainer_id}", { params: { path: { trainer_id: trainerId! } } })),
  });
  const slots = useQuery({
    queryKey: ["slots", trainerId],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/trainers/{trainer_id}/slots", {
          params: { path: { trainer_id: trainerId! }, query: { days: 14 } },
        }),
      ),
  });
  const [mode, setMode] = useState<Mode | null>(null);
  const [gym, setGym] = useState<string | null>(null);
  const [day, setDay] = useState<string | null>(null);
  const [slot, setSlot] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [share, setShare] = useState(false);
  const [agree, setAgree] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  if (profile.isPending || slots.isPending)
    return (
      <Page title={t.booking.bookTitle}>
        <LoadingState />
      </Page>
    );
  if (profile.isError || slots.isError)
    return (
      <Page title={t.booking.bookTitle}>
        <ErrorState onRetry={() => void Promise.all([profile.refetch(), slots.refetch()])} />
      </Page>
    );
  const p = profile.data;
  const s = slots.data;
  const modes = Object.keys(s.modes) as Mode[];
  const m = mode ?? modes[0] ?? null;
  const days = [...new Set(s.slots.map((x) => dayKey(x.starts_at)))];
  const d = day ?? days[0] ?? null;
  const daySlots = s.slots.filter((x) => d && dayKey(x.starts_at) === d);
  const g = gym ?? s.gyms[0]?.gym_id ?? null;
  const price = m ? s.modes[m] : undefined;
  const ready = !!m && !!slot && agree && (m === "online" || !!g);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      await unwrap(
        api.POST("/api/v1/bookings", {
          body: {
            trainer_id: p.user_id,
            starts_at: slot!,
            mode: m!,
            gym_id: m === "in_person" ? g : null,
            note: note.trim() || null,
            share_program: share,
            accept_policy: true,
          },
        }),
      );
      setDone(true);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
      void slots.refetch();
    } finally {
      setBusy(false);
    }
  }

  if (done)
    return (
      <Page title={t.booking.requested} heading={null}>
        <Card
          as="section"
          aria-labelledby="done-h"
          style={{ maxWidth: 640, margin: "0 auto", width: "100%" }}
        >
          <h1 id="done-h" style={{ fontSize: 28 }}>
            {t.booking.requested}
          </h1>
          <p style={{ margin: 0 }}>{fill(t.booking.requestedBody, { name: p.display_name })}</p>
          <p style={{ margin: 0, fontWeight: 600 }}>
            {dayLabel(dayKey(slot!)).long}, {hhmm(slot!)} · {t.booking[`mode_${m!}`]} ·{" "}
            {fill(t.booking.price, { n: price ?? 0 })}
          </p>
          <ButtonLink to="/bookings">{t.booking.myBookings}</ButtonLink>
        </Card>
      </Page>
    );

  return (
    <Page title={t.booking.bookTitle} heading={null}>
      <Card as="section" aria-labelledby="book-h" style={{ maxWidth: 760, margin: "0 auto", width: "100%" }}>
        <h1 id="book-h" style={{ fontSize: 28 }}>
          {t.booking.bookTitle}
        </h1>
        <p style={{ margin: 0, color: "var(--color-text-secondary)" }}>
          {fill(t.booking.bookLead, { name: p.display_name, min: s.minutes })}
        </p>

        {modes.length > 1 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <span style={{ fontWeight: 600 }}>{t.booking.mode}</span>
            <Segmented
              label={t.booking.mode}
              value={m!}
              onChange={(v) => setMode(v)}
              options={modes.map(
                (x) =>
                  [x, `${t.booking[`mode_${x}`]} · ${fill(t.booking.price, { n: s.modes[x]! })}`] as [
                    Mode,
                    string,
                  ],
              )}
            />
          </div>
        )}
        {modes.length === 1 && (
          <span>
            {t.booking[`mode_${modes[0]!}`]} · {fill(t.booking.price, { n: s.modes[modes[0]!]! })}
          </span>
        )}

        {m === "in_person" && s.gyms.length > 0 && (
          <div role="group" aria-label={t.booking.gym} style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {s.gyms.map((x) => (
              <Chip key={x.gym_id} selected={g === x.gym_id} onClick={() => setGym(x.gym_id)}>
                {x.name}
              </Chip>
            ))}
          </div>
        )}

        <span style={{ fontWeight: 600 }}>{t.booking.date}</span>
        <div role="group" aria-label={t.booking.date} style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          {days.map((k) => {
            const l = dayLabel(k);
            return (
              <Chip
                key={k}
                selected={d === k}
                aria-label={`${l.w} ${l.n}, ${l.long}`}
                onClick={() => {
                  setDay(k);
                  setSlot(null);
                }}
              >
                {l.w} {l.n}
              </Chip>
            );
          })}
        </div>
        <span style={{ fontWeight: 600 }}>{t.booking.time}</span>
        {daySlots.length === 0 ? (
          <span style={{ color: "var(--color-text-secondary)" }}>{t.booking.noSlots}</span>
        ) : (
          <div role="group" aria-label={t.booking.time} style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {daySlots.map((x) => (
              <Chip
                key={x.starts_at}
                selected={slot === x.starts_at}
                disabled={x.taken}
                onClick={() => setSlot(x.starts_at)}
                style={x.taken ? { textDecoration: "line-through" } : undefined}
              >
                {hhmm(x.starts_at)}
              </Chip>
            ))}
          </div>
        )}
        <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>{t.booking.takenNote}</span>

        <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span style={{ fontWeight: 600 }}>{t.booking.note}</span>
          <textarea
            value={note}
            maxLength={400}
            rows={3}
            onChange={(e) => setNote(e.target.value)}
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
        <Checkbox checked={share} onChange={setShare}>
          {t.booking.shareProgram}
        </Checkbox>

        <div style={{ background: "var(--color-subtle)", borderRadius: 16, padding: 16 }}>
          <strong style={{ fontWeight: 600 }}>{t.booking.policyTitle}</strong>
          <ul style={{ margin: "8px 0 0", paddingLeft: 18, fontSize: 14 }}>
            <li>{t.booking.policy1}</li>
            <li>{t.booking.policy2}</li>
            <li>{t.booking.policy3}</li>
          </ul>
          <p style={{ margin: "8px 0 0", fontSize: 13 }}>{t.booking.payNote}</p>
        </div>
        <Checkbox checked={agree} onChange={setAgree}>
          {t.booking.acceptPolicy}
        </Checkbox>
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
        <div style={{ display: "flex", justifyContent: "flex-end", alignItems: "center", gap: 12 }}>
          {slot && price !== undefined && (
            <span style={{ fontWeight: 600 }}>{fill(t.booking.price, { n: price })}</span>
          )}
          <Button disabled={!ready} loading={busy} onClick={() => void submit()}>
            {t.booking.request}
          </Button>
        </div>
      </Card>
    </Page>
  );
}
