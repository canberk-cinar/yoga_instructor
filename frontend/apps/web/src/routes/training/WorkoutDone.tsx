import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useParams } from "react-router";

import { Button, ButtonLink } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Chip } from "../../components/Chip/Chip";
import { Page } from "../../components/Page/Page";
import { ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useCatalog } from "../../lib/catalog";
import { useT } from "../../lib/i18n";
import { useProgram } from "../../lib/training";
import { errorText } from "../auth/AuthLayout";
import { coachName } from "../Today";
import s from "./Training.module.css";

/** Design: WebWorkoutDone / WorkoutSummary (stats, sets, RPE, mood, pain, coach feedback). */
export function WorkoutDone() {
  const t = useT();
  const { logId } = useParams();
  const { me } = useAuth();
  const qc = useQueryClient();
  const catalog = useCatalog();
  const program = useProgram();
  const workout = useQuery({
    queryKey: ["workout", logId],
    queryFn: () => unwrap(api.GET("/api/v1/workouts/{log_id}", { params: { path: { log_id: logId! } } })),
  });
  const [rpe, setRpe] = useState<number | null>(null);
  const [mood, setMood] = useState<"great" | "ok" | "tired" | null>(null);
  const [pain, setPain] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{
    feedback: string;
    adjustment: string;
    pain_needs_consent: boolean;
  } | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (workout.isPending)
    return (
      <Page title={t.training.summaryTitle}>
        <LoadingState />
      </Page>
    );
  if (workout.isError)
    return (
      <Page title={t.training.summaryTitle}>
        <ErrorState onRetry={() => void workout.refetch()} />
      </Page>
    );
  const w = workout.data;
  const coach = coachName(program.data?.coach ?? me?.profile.coach ?? "atlas");
  const session = program.data?.sessions.find((x) => x.session_id === w.session_id);
  const healthOk = !!me?.health_processing_allowed;
  const labels = t.training.rpeLabels.split("|");
  const names = new Map(session?.items.map((i) => [i.exercise, i.name]) ?? []);
  const grouped = new Map<string, typeof w.sets>();
  for (const x of w.sets) grouped.set(x.exercise, [...(grouped.get(x.exercise) ?? []), x]);
  const records = new Set(w.records.map((r) => r.exercise));

  async function send() {
    if (!rpe) return;
    setBusy(true);
    setError(null);
    try {
      const out = await unwrap(
        api.POST("/api/v1/workouts/{log_id}/review", {
          params: { path: { log_id: w.log_id } },
          body: { rpe, mood, pain_areas: pain },
        }),
      );
      setResult(out);
      await qc.invalidateQueries({ queryKey: ["program"] });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Page
      title={t.training.summaryTitle}
      heading={
        <header className={s.hero} style={{ gridTemplateColumns: "1fr" }}>
          <span className={s.eyebrow}>{session?.title ?? t.training.todayWorkout}</span>
          <h1 className={s.heroTitle}>{t.training.summaryTitle}</h1>
          <dl
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))",
              gap: 16,
              margin: 0,
            }}
          >
            {[
              [t.training.duration, fill(t.training.minutes, { n: w.duration_min })],
              [t.training.volume, `${w.volume_kg.toLocaleString("tr-TR")} kg`],
              [
                t.training.setsLabel,
                w.sets_planned ? `${w.sets_done} / ${w.sets_planned}` : String(w.sets_done),
              ],
              [t.training.records, fill(t.training.newRecords, { n: w.records.length })],
            ].map(([k, v], i) => (
              <div key={k}>
                <dt style={{ fontSize: 13, color: "rgba(255,255,255,0.7)" }}>{k}</dt>
                <dd
                  style={{
                    margin: 0,
                    fontSize: 24,
                    fontWeight: 600,
                    color: i === 3 && w.records.length ? "var(--color-lime)" : undefined,
                  }}
                >
                  {v}
                </dd>
              </div>
            ))}
          </dl>
        </header>
      }
    >
      <div className={s.grid2}>
        <Card as="section" aria-labelledby="sets-h">
          <h2 id="sets-h" style={{ fontSize: 20 }}>
            {t.training.yourSets}
          </h2>
          <ul className={s.list}>
            {Array.from(grouped).map(([ex, sets]) => (
              <li key={ex}>
                <span style={{ flex: 1, fontWeight: 500 }}>{names.get(ex) ?? ex}</span>
                <span className={s.meta}>
                  {sets.length} set{sets[0]?.load_kg ? ` · ${sets[0].load_kg} kg` : ""}
                </span>
                {records.has(ex) && (
                  <span
                    style={{
                      fontSize: 12,
                      fontWeight: 600,
                      padding: "3px 8px",
                      borderRadius: 999,
                      background: "var(--cat-nutrition-bg)",
                      color: "var(--cat-nutrition-text)",
                    }}
                  >
                    {t.training.pr}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </Card>

        <Card as="section" aria-labelledby="rpe-h">
          {!result ? (
            <>
              <h2 id="rpe-h" style={{ fontSize: 20 }}>
                {t.training.howHard}
              </h2>
              <p className={s.meta} style={{ margin: 0 }}>
                {t.training.howHardHint}
              </p>
              <div
                role="group"
                aria-labelledby="rpe-h"
                style={{ display: "grid", gridTemplateColumns: "repeat(5, 1fr)", gap: 6 }}
              >
                {Array.from({ length: 10 }, (_, i) => i + 1).map((n) => (
                  <Chip
                    key={n}
                    selected={rpe === n}
                    onClick={() => setRpe(n)}
                    aria-label={`${n} · ${labels[n - 1]}`}
                  >
                    {n}
                  </Chip>
                ))}
              </div>
              {rpe && (
                <span className={s.meta} aria-live="polite">
                  {labels[rpe - 1]}
                </span>
              )}
              <h3 style={{ fontSize: 16 }}>{t.training.feel}</h3>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {(["great", "ok", "tired"] as const).map((m) => (
                  <Chip key={m} selected={mood === m} onClick={() => setMood(m)}>
                    {t.training[m === "great" ? "moodGreat" : m === "ok" ? "moodOk" : "moodTired"]}
                  </Chip>
                ))}
              </div>
              <h3 style={{ fontSize: 16 }}>{t.training.pain}</h3>
              {healthOk ? (
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  {Object.entries(catalog.data?.pain_areas ?? {}).map(([k, v]) => (
                    <Chip
                      key={k}
                      selected={pain.includes(k)}
                      onClick={() => setPain(pain.includes(k) ? pain.filter((x) => x !== k) : [...pain, k])}
                    >
                      {v.tr}
                    </Chip>
                  ))}
                  <Chip selected={pain.length === 0} onClick={() => setPain([])}>
                    {t.training.painNone}
                  </Chip>
                </div>
              ) : (
                <p className={s.meta} style={{ margin: 0 }}>
                  {t.training.painNeedsConsent}
                </p>
              )}
              {error && (
                <div
                  role="alert"
                  className={s.note}
                  style={{ background: "var(--color-warning-bg)", color: "var(--color-warning-text)" }}
                >
                  {error}
                </div>
              )}
              <Button
                onClick={() => void send()}
                disabled={!rpe}
                loading={busy}
                style={{ alignSelf: "flex-start" }}
              >
                {t.training.send}
              </Button>
            </>
          ) : (
            <>
              <h2 id="rpe-h" style={{ fontSize: 20 }}>
                {fill(t.training.feedbackTitle, { coach })}
              </h2>
              <p style={{ margin: 0 }} role="status">
                {result.feedback}
              </p>
              <div className={s.note}>{fill(t.training.adjustment, { text: result.adjustment })}</div>
              {result.pain_needs_consent && (
                <p className={s.meta} style={{ margin: 0 }}>
                  {t.training.painNeedsConsent}
                </p>
              )}
            </>
          )}
          <p className={s.meta} style={{ margin: 0 }}>
            {t.training.painWarning}
          </p>
        </Card>
      </div>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <ButtonLink to="/progress" variant="secondary">
          {t.training.toProgress}
        </ButtonLink>
        <ButtonLink to="/">{t.training.toToday}</ButtonLink>
      </div>
    </Page>
  );
}
