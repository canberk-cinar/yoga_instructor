import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button, ButtonLink } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Checkbox, Segmented } from "../../components/Form/Form";
import { Field } from "../../components/Field/Field";
import { Tag } from "../../components/Chip/Chip";
import { Hero } from "../../components/Hero/Hero";
import { Page } from "../../components/Page/Page";
import { ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { useToast } from "../../components/Toast/Toast";
import { api } from "../../lib/api";
import { useCatalog } from "../../lib/catalog";
import { useT } from "../../lib/i18n";
import { branchLabel } from "../../lib/trainers";
import { errorText } from "../auth/AuthLayout";
import { when } from "../booking/Bookings";

type Level = "all" | "beginner" | "intermediate" | "advanced";
const selectStyle = {
  height: 44,
  padding: "0 12px",
  borderRadius: 12,
  border: "1px solid var(--color-line-input)",
  background: "var(--color-card)",
  color: "inherit",
  font: "inherit",
} as const;

/** Design: WebGroupManage. Open a class, then remind, cancel, take attendance, enter the room. */
export function Groups() {
  const t = useT();
  const q = useQuery({
    queryKey: ["trainer-classes"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/classes")),
  });
  return (
    <Page title={t.live.groupsTitle} heading={<Hero title={t.live.groupsTitle} lead={t.live.groupsLead} />}>
      <NewClass />
      <Card as="section" aria-labelledby="mc-h">
        <h2 id="mc-h" style={{ fontSize: 20 }}>
          {t.live.myClasses}
        </h2>
        {q.isPending ? (
          <LoadingState />
        ) : q.isError ? (
          <ErrorState onRetry={() => void q.refetch()} />
        ) : q.data.length === 0 ? (
          <span style={{ color: "var(--color-text-secondary)" }}>{t.live.noClasses}</span>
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
            {q.data.map((c) => (
              <li key={c.class_id}>
                <Managed id={c.class_id} />
              </li>
            ))}
          </ul>
        )}
      </Card>
    </Page>
  );
}

function NewClass() {
  const t = useT();
  const qc = useQueryClient();
  const toast = useToast();
  const catalog = useCatalog();
  const profile = useQuery({
    queryKey: ["my-trainer-profile"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/profile")),
  });
  const [f, setF] = useState({
    title: "",
    branch: "",
    level: "all" as Level,
    mode: "online" as "online" | "in_person",
    gym: "",
    at: "",
    minutes: 60,
    capacity: 8,
    min: 3,
    price: 250,
    description: "",
    lesson: "",
  });
  const lessons = useQuery({
    queryKey: ["my-lessons"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/lessons")),
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (p: Partial<typeof f>) => setF({ ...f, ...p });
  const gyms = profile.data?.gyms ?? [];
  const ok =
    f.title.trim().length >= 3 && f.branch && f.at && f.min <= f.capacity && (f.mode === "online" || f.gym);

  async function create() {
    setBusy(true);
    setError(null);
    try {
      await unwrap(
        api.POST("/api/v1/trainer/classes", {
          body: {
            title: f.title.trim(),
            branch: f.branch,
            level: f.level,
            description: f.description.trim(),
            mode: f.mode,
            gym_id: f.mode === "in_person" ? f.gym : null,
            starts_at: new Date(f.at).toISOString(),
            minutes: f.minutes,
            capacity: f.capacity,
            min_participants: f.min,
            price: f.price,
            lesson_id: f.lesson || null,
          },
        }),
      );
      toast(t.live.created);
      setF({ ...f, title: "", at: "", description: "" });
      await qc.invalidateQueries({ queryKey: ["trainer-classes"] });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card as="section" aria-labelledby="nc-h">
      <h2 id="nc-h" style={{ fontSize: 20 }}>
        {t.live.newClass}
      </h2>
      {!!lessons.data?.length && (
        <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span style={{ fontWeight: 600, fontSize: 13 }}>{t.live.lessonPlan}</span>
          <select
            value={f.lesson}
            onChange={(e) => {
              const l = lessons.data!.find((x) => x.lesson_id === e.target.value);
              set(
                l
                  ? {
                      lesson: l.lesson_id,
                      title: l.title.slice(0, 80),
                      minutes: Math.min(120, Math.max(20, l.minutes)),
                      description: l.blurb.slice(0, 600),
                    }
                  : { lesson: "" },
              );
            }}
            style={selectStyle}
          >
            <option value="">—</option>
            {lessons.data.map((l) => (
              <option key={l.lesson_id} value={l.lesson_id}>
                {l.title}
              </option>
            ))}
          </select>
        </label>
      )}
      <Field
        label={t.live.classTitle}
        value={f.title}
        maxLength={80}
        onChange={(e) => set({ title: e.target.value })}
      />
      <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
        <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span style={{ fontWeight: 600, fontSize: 13 }}>{t.live.branch}</span>
          <select value={f.branch} onChange={(e) => set({ branch: e.target.value })} style={selectStyle}>
            <option value="">—</option>
            {(profile.data?.branches ?? []).map((b) => (
              <option key={b} value={b}>
                {branchLabel(catalog.data, b)}
              </option>
            ))}
          </select>
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span style={{ fontWeight: 600, fontSize: 13 }}>{t.live.level}</span>
          <select
            value={f.level}
            onChange={(e) => set({ level: e.target.value as Level })}
            style={selectStyle}
          >
            {(["all", "beginner", "intermediate", "advanced"] as const).map((l) => (
              <option key={l} value={l}>
                {t.live[`level_${l}`]}
              </option>
            ))}
          </select>
        </label>
        <Field
          label={t.live.startsAt}
          type="datetime-local"
          value={f.at}
          onChange={(e) => set({ at: e.target.value })}
        />
      </div>
      <Segmented
        label={t.live.mode}
        value={f.mode}
        onChange={(v) => set({ mode: v })}
        options={[
          ["online", t.booking.mode_online],
          ["in_person", t.booking.mode_in_person],
        ]}
      />
      {f.mode === "in_person" &&
        (gyms.length === 0 ? (
          <span style={{ color: "var(--color-warning-text)" }}>{t.live.noGyms}</span>
        ) : (
          <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <span style={{ fontWeight: 600, fontSize: 13 }}>{t.live.gym}</span>
            <select value={f.gym} onChange={(e) => set({ gym: e.target.value })} style={selectStyle}>
              <option value="">—</option>
              {gyms.map((g) => (
                <option key={g.gym_id} value={g.gym_id}>
                  {g.name}
                </option>
              ))}
            </select>
          </label>
        ))}
      <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
        <Field
          label={t.live.minutes}
          type="number"
          min={20}
          max={120}
          value={f.minutes}
          onChange={(e) => set({ minutes: Number(e.target.value) })}
        />
        <Field
          label={t.live.capacity}
          type="number"
          min={2}
          max={50}
          value={f.capacity}
          onChange={(e) => set({ capacity: Number(e.target.value) })}
        />
        <Field
          label={t.live.minParticipants}
          type="number"
          min={1}
          max={50}
          value={f.min}
          onChange={(e) => set({ min: Number(e.target.value) })}
        />
        <Field
          label={t.live.price}
          type="number"
          min={0}
          max={20000}
          value={f.price}
          onChange={(e) => set({ price: Number(e.target.value) })}
        />
      </div>
      <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>{t.live.minWarning}</span>
      <Field
        label={t.live.description}
        value={f.description}
        maxLength={600}
        onChange={(e) => set({ description: e.target.value })}
      />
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
      <div>
        <Button disabled={!ok} loading={busy} onClick={() => void create()}>
          {t.live.create}
        </Button>
      </div>
    </Card>
  );
}

function Managed({ id }: { id: string }) {
  const t = useT();
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({
    queryKey: ["trainer-class", id],
    queryFn: () => unwrap(api.GET("/api/v1/classes/{class_id}", { params: { path: { class_id: id } } })),
  });
  const [canceling, setCanceling] = useState(false);
  const [reason, setReason] = useState("");
  const [present, setPresent] = useState<Set<string> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [now] = useState(() => Date.now()); // render must stay pure; the page is refreshed after actions
  if (!q.data) return <LoadingState />;
  const c = q.data;
  const started = new Date(c.starts_at).getTime() <= now;
  const refresh = () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: ["trainer-class", id] }),
      qc.invalidateQueries({ queryKey: ["trainer-classes"] }),
    ]);
  const attendees =
    present ?? new Set((c.participants ?? []).filter((p) => p.attended).map((p) => p.member_id));

  async function run(fn: () => Promise<unknown>, note?: string) {
    setError(null);
    try {
      await fn();
      if (note) toast(note);
      await refresh();
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    }
  }

  return (
    <article
      aria-labelledby={`mc-${id}`}
      style={{
        borderTop: "1px solid var(--color-line)",
        paddingTop: 12,
        display: "flex",
        flexDirection: "column",
        gap: 8,
      }}
    >
      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
        <h3 id={`mc-${id}`} style={{ fontSize: 17, flex: 1 }}>
          {c.title}
        </h3>
        <Tag tone={c.status === "scheduled" ? "brand" : c.status === "canceled" ? "negative" : undefined}>
          {t.live[`status_${c.status as "scheduled"}`]}
        </Tag>
      </div>
      <span style={{ fontSize: 14 }}>
        {when(c.starts_at)} · {c.mode === "online" ? t.booking.mode_online : c.gym?.name} ·{" "}
        {fill(t.live.spots, { n: c.enrolled, cap: c.capacity })}
        {c.waitlisted ? ` · ${fill(t.live.waitlist, { n: c.waitlisted })}` : ""}
      </span>
      {c.status === "scheduled" && (
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {c.room_open && (
            <ButtonLink size="small" to={`/room/class/${id}`}>
              {t.live.enter}
            </ButtonLink>
          )}
          <Button
            size="small"
            variant="secondary"
            onClick={() =>
              void run(
                () =>
                  unwrap(
                    api.POST("/api/v1/trainer/classes/{class_id}/remind", {
                      params: { path: { class_id: id } },
                    }),
                  ),
                t.live.reminded,
              )
            }
          >
            {t.live.remind}
          </Button>
          {!canceling && (
            <Button size="small" variant="ghost" onClick={() => setCanceling(true)}>
              {t.live.cancel}
            </Button>
          )}
        </div>
      )}
      {canceling && c.status === "scheduled" && (
        <div style={{ display: "flex", gap: 8, alignItems: "flex-end", flexWrap: "wrap" }}>
          <Field
            label={t.live.cancelReason}
            value={reason}
            maxLength={200}
            onChange={(e) => setReason(e.target.value)}
          />
          <Button
            size="small"
            disabled={reason.trim().length < 3}
            onClick={() =>
              void run(() =>
                unwrap(
                  api.POST("/api/v1/trainer/classes/{class_id}/cancel", {
                    params: { path: { class_id: id } },
                    body: { reason: reason.trim() },
                  }),
                ),
              )
            }
          >
            {t.live.cancelYes}
          </Button>
        </div>
      )}
      {(c.participants ?? []).length > 0 && (
        <details>
          <summary style={{ cursor: "pointer", fontWeight: 600 }}>
            {t.live.participants} ({c.participants!.length})
          </summary>
          <ul
            style={{
              margin: "8px 0",
              paddingLeft: 0,
              listStyle: "none",
              display: "flex",
              flexDirection: "column",
              gap: 6,
            }}
          >
            {c.participants!.map((p) => (
              <li key={p.member_id} style={{ display: "flex", gap: 8, alignItems: "center" }}>
                {started && p.status === "enrolled" ? (
                  <Checkbox
                    checked={attendees.has(p.member_id)}
                    onChange={(v) => {
                      const next = new Set(attendees);
                      if (v) next.add(p.member_id);
                      else next.delete(p.member_id);
                      setPresent(next);
                    }}
                  >
                    {p.name} · {t.live.attended}
                  </Checkbox>
                ) : (
                  <span>
                    {p.name} · {p.status === "enrolled" ? t.live.enrolled : t.live.waitlisted}
                  </span>
                )}
              </li>
            ))}
          </ul>
          {started && (
            <Button
              size="small"
              disabled={!present}
              onClick={() =>
                void run(() =>
                  unwrap(
                    api.PUT("/api/v1/trainer/classes/{class_id}/attendance", {
                      params: { path: { class_id: id } },
                      body: { present: [...attendees] },
                    }),
                  ),
                )
              }
            >
              {t.live.saveAttendance}
            </Button>
          )}
        </details>
      )}
      {error && <div role="alert">{error}</div>}
    </article>
  );
}
