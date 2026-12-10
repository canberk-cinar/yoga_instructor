import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { useSearchParams } from "react-router";

import { Button, ButtonLink } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { BarChart, LineChart } from "../../components/Chart/Chart";
import { Chip } from "../../components/Chip/Chip";
import { Field } from "../../components/Field/Field";
import { Segmented } from "../../components/Form/Form";
import { Hero } from "../../components/Hero/Hero";
import { Page } from "../../components/Page/Page";
import { EmptyState, ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { useToast } from "../../components/Toast/Toast";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useT } from "../../lib/i18n";
import { errorText } from "../auth/AuthLayout";
import { coachName } from "../Today";
import s from "../training/Training.module.css";

type Tab = "week" | "body" | "records" | "photos";
const KINDS = ["weight", "waist", "hip", "chest", "arm", "thigh"] as const;
const POSES = ["front", "side", "back"] as const;
const num = (n: number, d = 1) => n.toLocaleString("tr-TR", { maximumFractionDigits: d });
const short = (iso: string) => new Date(iso).toLocaleDateString("tr-TR", { day: "numeric", month: "short" });

/** Design: WebProgress (ProgressTracker). */
export function Progress() {
  const t = useT();
  const [params, setParams] = useSearchParams();
  const tab = (params.get("tab") as Tab) || "week";
  return (
    <Page title={t.progress.title} heading={<Hero title={t.progress.title} lead={t.progress.lead} />}>
      <Segmented
        label={t.progress.title}
        value={tab}
        onChange={(v) => setParams(v === "week" ? {} : { tab: v }, { replace: true })}
        options={[
          ["week", t.progress.tabWeek],
          ["body", t.progress.tabBody],
          ["records", t.progress.tabRecords],
          ["photos", t.progress.tabPhotos],
        ]}
      />
      {tab === "week" && <Weekly />}
      {tab === "body" && (
        <HealthGate>
          <Body />
        </HealthGate>
      )}
      {tab === "records" && <Records />}
      {tab === "photos" && (
        <HealthGate>
          <Photos />
        </HealthGate>
      )}
    </Page>
  );
}

function HealthGate({ children }: { children: React.ReactNode }) {
  const t = useT();
  const { me } = useAuth();
  return me?.health_processing_allowed ? (
    <>{children}</>
  ) : (
    <EmptyState
      title={t.progress.consentTitle}
      body={t.progress.consentBody}
      action={<ButtonLink to="/settings/privacy">{t.progress.toPrivacy}</ButtonLink>}
    />
  );
}

function Weekly() {
  const t = useT();
  const { me } = useAuth();
  const weeks = useQuery({
    queryKey: ["progress-weeks"],
    queryFn: () => unwrap(api.GET("/api/v1/progress/weeks", { params: { query: { count: 8 } } })),
  });
  const [i, setI] = useState(0);
  if (weeks.isPending) return <LoadingState />;
  if (weeks.isError) return <ErrorState onRetry={() => void weeks.refetch()} />;
  const w = weeks.data[i]!;
  const prev = weeks.data[i + 1];
  const label = (n: number) =>
    n === 0 ? t.progress.thisWeek : n === 1 ? t.progress.lastWeek : fill(t.progress.weeksAgo, { n });
  const change = prev?.volume_kg ? Math.round((100 * (w.volume_kg - prev.volume_kg)) / prev.volume_kg) : null;
  const kpis: Array<[string, string, string | null, string]> = [
    [t.progress.workouts, w.planned ? `${w.done} / ${w.planned}` : String(w.done), null, "yoga"],
    [
      t.progress.volume,
      `${num(w.volume_kg, 0)} kg`,
      change === null ? null : `${change >= 0 ? "+" : "−"}%${Math.abs(change)}`,
      "strength",
    ],
    [t.progress.avgRpe, w.avg_rpe === null ? "—" : `${num(w.avg_rpe)} / 10`, null, "cardio"],
    [t.progress.adherence, w.adherence === null ? t.progress.noPlan : `%${w.adherence}`, null, "health"],
  ];
  return (
    <>
      <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }} role="group" aria-label={t.progress.tabWeek}>
        {weeks.data.slice(0, 3).map((_, n) => (
          <Chip key={n} selected={n === i} onClick={() => setI(n)}>
            {label(n)}
          </Chip>
        ))}
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))", gap: 12 }}>
        {kpis.map(([k, v, sub, cat]) => (
          <Card key={k} category={cat as "yoga"}>
            <span style={{ fontSize: 13, fontWeight: 600 }}>{k}</span>
            <span
              style={{ fontSize: 26, fontWeight: 600, letterSpacing: "-0.02em", color: "var(--color-text)" }}
            >
              {v}
            </span>
            {sub && <span style={{ fontSize: 13 }}>{sub}</span>}
          </Card>
        ))}
      </div>
      <div className={s.grid2}>
        <Card as="section" aria-labelledby="vol-h">
          <h2 id="vol-h" style={{ fontSize: 18 }}>
            {t.progress.weeklyVolume}
          </h2>
          <BarChart
            title={t.progress.weeklyVolume}
            points={[...weeks.data].reverse().map((x) => ({
              label: short(x.start),
              value: x.volume_kg,
              display: `${num(x.volume_kg, 0)} kg`,
            }))}
          />
        </Card>
        <Card as="section" aria-labelledby="comment-h">
          <h2 id="comment-h" style={{ fontSize: 18 }}>
            {fill(t.progress.coachComment, { coach: coachName(me?.profile.coach ?? "atlas") })}
          </h2>
          <p style={{ margin: 0 }}>{w.comment}</p>
          <div className={s.note}>{fill(t.progress.nextGoal, { goal: w.goal })}</div>
        </Card>
      </div>
    </>
  );
}

function Body() {
  const t = useT();
  const toast = useToast();
  const qc = useQueryClient();
  const metrics = useQuery({ queryKey: ["body"], queryFn: () => unwrap(api.GET("/api/v1/progress/body")) });
  const [kind, setKind] = useState<(typeof KINDS)[number]>("weight");
  const [value, setValue] = useState("");
  const [day, setDay] = useState(() => new Date().toISOString().slice(0, 10));
  const [error, setError] = useState<string | null>(null);
  const names = t.progress.kinds.split("|");
  const unit = (k: string) => (k === "weight" ? t.progress.unitKg : t.progress.unitCm);

  async function add(e: FormEvent) {
    e.preventDefault();
    const v = Number(value.replace(",", "."));
    if (!(v > 0 && v < 400)) return setError(t.progress.invalidValue);
    setError(null);
    try {
      await unwrap(api.POST("/api/v1/progress/body", { body: { kind, value: v, measured_on: day } }));
      setValue("");
      toast(t.progress.saved);
      await qc.invalidateQueries({ queryKey: ["body"] });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    }
  }

  async function remove(id: string) {
    await unwrap(
      api.DELETE("/api/v1/progress/body/{metric_id}", { params: { path: { metric_id: id } } }),
    ).catch(() => undefined);
    await qc.invalidateQueries({ queryKey: ["body"] });
  }

  if (metrics.isPending) return <LoadingState />;
  if (metrics.isError) return <ErrorState onRetry={() => void metrics.refetch()} />;
  const by = (k: string) => metrics.data.filter((m) => m.kind === k);
  const weight = by("weight");
  return (
    <div className={s.grid2}>
      <Card as="section" aria-labelledby="w-h">
        <h2 id="w-h" style={{ fontSize: 18 }}>
          {t.progress.weight}
        </h2>
        {weight.length ? (
          <>
            <span style={{ fontSize: 28, fontWeight: 600 }}>{num(weight.at(-1)!.value)} kg</span>
            {weight.length > 1 && (
              <span className={s.meta}>
                {fill(t.progress.since, {
                  delta: `${weight.at(-1)!.value - weight[0]!.value >= 0 ? "+" : "−"}${num(Math.abs(weight.at(-1)!.value - weight[0]!.value))} kg`,
                })}
              </span>
            )}
            <LineChart
              title={t.progress.weight}
              points={weight.map((m) => ({
                label: short(m.measured_on),
                value: m.value,
                display: `${num(m.value)} kg`,
              }))}
            />
          </>
        ) : (
          <p className={s.meta}>{t.progress.noWeight}</p>
        )}
        <form onSubmit={add} style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "flex-end" }}>
          <label style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 13, fontWeight: 500 }}>
            {t.progress.measurements}
            <select
              value={kind}
              onChange={(e) => setKind(e.target.value as (typeof KINDS)[number])}
              style={{
                minHeight: 46,
                borderRadius: 12,
                border: "1px solid var(--color-line-input)",
                background: "var(--color-card)",
                color: "var(--color-text)",
                padding: "0 10px",
              }}
            >
              {KINDS.map((k, i) => (
                <option key={k} value={k}>
                  {names[i]} ({unit(k)})
                </option>
              ))}
            </select>
          </label>
          <div style={{ width: 120 }}>
            <Field
              label={`${t.progress.value} (${unit(kind)})`}
              inputMode="decimal"
              value={value}
              onChange={(e) => setValue(e.target.value)}
            />
          </div>
          <div style={{ width: 170 }}>
            <Field label={t.progress.date} type="date" value={day} onChange={(e) => setDay(e.target.value)} />
          </div>
          <Button type="submit" disabled={!value}>
            {t.progress.add}
          </Button>
        </form>
        {error && (
          <div
            role="alert"
            className={s.note}
            style={{ background: "var(--color-warning-bg)", color: "var(--color-warning-text)" }}
          >
            {error}
          </div>
        )}
      </Card>
      <Card as="section" aria-labelledby="m-h">
        <h2 id="m-h" style={{ fontSize: 18 }}>
          {t.progress.measurements}
        </h2>
        <ul className={s.list}>
          {KINDS.slice(1).map((k) => {
            const rows = by(k);
            const last = rows.at(-1);
            const delta = rows.length > 1 ? last!.value - rows[0]!.value : null;
            return (
              <li key={k}>
                <span style={{ flex: 1, fontWeight: 500 }}>{names[KINDS.indexOf(k)]}</span>
                <span>{last ? `${num(last.value)} cm` : "—"}</span>
                {delta !== null && (
                  <span className={s.meta}>
                    {delta >= 0 ? "+" : "−"}
                    {num(Math.abs(delta))} cm
                  </span>
                )}
                {last && (
                  <Button
                    size="small"
                    variant="ghost"
                    onClick={() => void remove(last.metric_id)}
                    aria-label={`${t.progress.remove}: ${names[KINDS.indexOf(k)]} ${short(last.measured_on)}`}
                  >
                    {t.progress.remove}
                  </Button>
                )}
              </li>
            );
          })}
        </ul>
      </Card>
    </div>
  );
}

function Records() {
  const t = useT();
  const recs = useQuery({
    queryKey: ["records"],
    queryFn: () => unwrap(api.GET("/api/v1/progress/records")),
  });
  if (recs.isPending) return <LoadingState />;
  if (recs.isError) return <ErrorState onRetry={() => void recs.refetch()} />;
  return (
    <Card as="section" aria-labelledby="rec-h">
      <h2 id="rec-h" style={{ fontSize: 18 }}>
        {t.progress.records}
      </h2>
      <p className={s.meta} style={{ margin: 0 }}>
        {t.progress.recordsLead}
      </p>
      {!recs.data.length ? (
        <p>{t.progress.noRecords}</p>
      ) : (
        <ul className={s.list}>
          {recs.data.map((r) => (
            <li key={r.exercise}>
              <span style={{ flex: 1 }}>
                <strong>{r.name}</strong>
                <span className={s.meta} style={{ display: "block" }}>
                  {short(r.on)} · {fill(t.progress.e1rm, { kg: num(r.e1rm) })}
                </span>
              </span>
              <span style={{ fontWeight: 600 }}>
                {num(r.load_kg)} kg × {r.reps}
              </span>
              <span className={s.meta}>
                {r.previous_e1rm
                  ? fill(t.progress.improved, { kg: num(r.e1rm - r.previous_e1rm) })
                  : t.progress.first}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

/** Photos come from an authenticated endpoint: fetched as a blob, shown via an object URL. */
function PrivatePhoto({ id, alt }: { id: string; alt: string }) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let revoked: string | null = null;
    let live = true;
    void api
      .GET("/api/v1/progress/photos/{photo_id}/file", { params: { path: { photo_id: id } }, parseAs: "blob" })
      .then(({ data }) => {
        if (!live || !(data instanceof Blob)) return;
        revoked = URL.createObjectURL(data);
        setUrl(revoked);
      });
    return () => {
      live = false;
      if (revoked) URL.revokeObjectURL(revoked);
    };
  }, [id]);
  return url ? (
    <img
      src={url}
      alt={alt}
      style={{
        width: "100%",
        aspectRatio: "3 / 4",
        objectFit: "cover",
        borderRadius: 16,
        background: "var(--color-subtle)",
      }}
    />
  ) : (
    <div
      role="img"
      aria-label={alt}
      style={{ width: "100%", aspectRatio: "3 / 4", borderRadius: 16, background: "var(--color-subtle)" }}
    />
  );
}

function Photos() {
  const t = useT();
  const toast = useToast();
  const qc = useQueryClient();
  const photos = useQuery({
    queryKey: ["photos"],
    queryFn: () => unwrap(api.GET("/api/v1/progress/photos")),
  });
  const [before, setBefore] = useState<string | null>(null);
  const [after, setAfter] = useState<string | null>(null);
  const [pose, setPose] = useState<(typeof POSES)[number]>("front");
  const [file, setFile] = useState<File | null>(null);
  const [day, setDay] = useState(() => new Date().toISOString().slice(0, 10));
  const [busy, setBusy] = useState(false);
  const poses = t.progress.poses.split("|");
  const poseName = (p: string) => poses[POSES.indexOf(p as (typeof POSES)[number])] ?? p;

  async function upload(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("taken_on", day);
      form.append("pose", pose);
      await unwrap(
        api.POST("/api/v1/progress/photos", {
          body: form as never,
          bodySerializer: (b) => b as unknown as FormData,
          // Let the browser set multipart/form-data with its boundary (the client defaults to JSON).
          headers: { "Content-Type": null },
        }),
      );
      setFile(null);
      toast(t.progress.saved);
      await qc.invalidateQueries({ queryKey: ["photos"] });
    } catch (err) {
      toast(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    await unwrap(
      api.DELETE("/api/v1/progress/photos/{photo_id}", { params: { path: { photo_id: id } } }),
    ).catch(() => undefined);
    await qc.invalidateQueries({ queryKey: ["photos"] });
  }

  if (photos.isPending) return <LoadingState />;
  if (photos.isError) return <ErrorState onRetry={() => void photos.refetch()} />;
  const list = photos.data;
  const a = list.find((p) => p.photo_id === before) ?? list[0];
  const b = list.find((p) => p.photo_id === after) ?? list.at(-1);
  const pick = (current: string | undefined, set: (id: string) => void, label: string) => (
    <div role="group" aria-label={label} style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
      {list.map((p) => (
        <Chip key={p.photo_id} selected={p.photo_id === current} onClick={() => set(p.photo_id)}>
          {short(p.taken_on)} · {poseName(p.pose)}
        </Chip>
      ))}
    </div>
  );
  return (
    <Card as="section" aria-labelledby="ph-h">
      <h2 id="ph-h" style={{ fontSize: 18 }}>
        {t.progress.photos}
      </h2>
      <p className={s.meta} style={{ margin: 0 }}>
        {t.progress.photosLead}
      </p>
      {!list.length ? (
        <p>{t.progress.noPhotos}</p>
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
          {[[t.progress.before, a, setBefore] as const, [t.progress.after, b, setAfter] as const].map(
            ([label, p, set]) => (
              <div key={label} style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <strong>{label}</strong>
                {pick(p?.photo_id, set, label)}
                {p && (
                  <PrivatePhoto
                    id={p.photo_id}
                    alt={fill(t.progress.photoAlt, {
                      date: short(p.taken_on),
                      pose: poseName(p.pose).toLocaleLowerCase("tr"),
                    })}
                  />
                )}
                {p && (
                  <Button
                    size="small"
                    variant="ghost"
                    onClick={() => void remove(p.photo_id)}
                    style={{ alignSelf: "flex-start" }}
                  >
                    {t.progress.deletePhoto}
                  </Button>
                )}
              </div>
            ),
          )}
        </div>
      )}
      <form onSubmit={upload} style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
        <label style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 13, fontWeight: 500 }}>
          {t.progress.photoFile}
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </label>
        <div style={{ width: 170 }}>
          <Field label={t.progress.date} type="date" value={day} onChange={(e) => setDay(e.target.value)} />
        </div>
        <Segmented
          label={t.progress.pose}
          value={pose}
          onChange={setPose}
          options={POSES.map((p, i) => [p, poses[i]!] as [typeof p, string])}
        />
        <Button type="submit" disabled={!file} loading={busy}>
          {busy ? t.progress.uploading : t.progress.addPhoto}
        </Button>
      </form>
    </Card>
  );
}
