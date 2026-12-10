import { type Schemas, unwrap } from "@forma/shared/api";
import { doseText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router";

import { Button } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Stepper } from "../../components/Form/Form";
import { Page } from "../../components/Page/Page";
import { ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { api } from "../../lib/api";
import { useT } from "../../lib/i18n";
import { useProgram } from "../../lib/training";
import { errorText } from "../auth/AuthLayout";
import s from "./Training.module.css";

type SetIn = Schemas["SetIn"];
type Item = Schemas["ItemOut"];

const targetReps = (it: Item) => it.reps ?? 0;
const targetSeconds = (it: Item) => it.seconds ?? (it.minutes ? it.minutes * 60 : 0);

/** Design: WebWorkout (one exercise at a time, set logging, rest timer). */
export function Workout() {
  const t = useT();
  const { sessionId } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const program = useProgram();
  const session = program.data?.sessions.find((x) => x.session_id === sessionId);
  const [startedAt] = useState(() => new Date());
  const [ex, setEx] = useState(0);
  const [logged, setLogged] = useState<SetIn[]>([]);
  const [kg, setKg] = useState<number | null>(null);
  const [reps, setReps] = useState<number | null>(null);
  const [rest, setRest] = useState(0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  useEffect(() => {
    if (rest <= 0) return;
    const id = setTimeout(() => setRest(rest - 1), 1000);
    return () => clearTimeout(id);
  }, [rest]);

  if (program.isPending)
    return (
      <Page title={t.training.start}>
        <LoadingState />
      </Page>
    );
  if (program.isError || !session)
    return (
      <Page title={t.training.start}>
        <ErrorState onRetry={() => void program.refetch()} />
      </Page>
    );

  const items = session.items;
  const item = items[ex];
  const doneOf = (i: number) => logged.filter((x) => x.exercise === items[i]!.exercise).length;
  const setNo = item ? doneOf(ex) + 1 : 0;
  const finishedItem = item ? doneOf(ex) >= item.sets : true;
  const allDone = items.every((_, i) => doneOf(i) >= items[i]!.sets);
  const load = kg ?? item?.suggested_load_kg ?? 0;
  const repCount = reps ?? (item ? targetReps(item) : 0);
  const elapsed = Math.floor((now - startedAt.getTime()) / 60000);

  function completeSet() {
    if (!item) return;
    const entry: SetIn = { exercise: item.exercise, set_no: setNo };
    if (item.reps != null) entry.reps = repCount;
    else entry.seconds = targetSeconds(item);
    if (item.loadable && load > 0) entry.load_kg = load;
    setLogged((l) => [...l, entry]);
    if (setNo < item.sets && item.rest_s > 0) setRest(item.rest_s);
  }

  function next() {
    setEx(Math.min(items.length - 1, ex + 1));
    setKg(null);
    setReps(null);
    setRest(0);
  }

  async function finish() {
    setSaving(true);
    setError(null);
    try {
      const out = await unwrap(
        api.POST("/api/v1/workouts", {
          body: {
            session_id: session!.session_id,
            started_at: startedAt.toISOString(),
            finished_at: new Date().toISOString(),
            sets: logged,
          },
        }),
      );
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["program"] }),
        qc.invalidateQueries({ queryKey: ["today"] }),
      ]);
      navigate(`/workouts/${out.log_id}`, { replace: true });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
      setSaving(false);
    }
  }

  return (
    <Page
      title={session.title}
      heading={
        <header
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 12,
            flexWrap: "wrap",
          }}
        >
          <div>
            <span className={s.meta}>{t.nav.today}</span>
            <h1 style={{ fontSize: 32, letterSpacing: "-0.03em" }}>{session.title}</h1>
            <span className={s.meta}>
              {fill(t.training.exerciseOf, { n: ex + 1, total: items.length })} ·{" "}
              {fill(t.training.elapsed, { m: elapsed })}
            </span>
          </div>
          <Button
            variant={allDone ? "primary" : "secondary"}
            loading={saving}
            onClick={() => void finish()}
            disabled={!logged.length}
          >
            {t.training.finish}
          </Button>
        </header>
      }
    >
      {error && (
        <div
          role="alert"
          className={s.note}
          style={{ background: "var(--color-warning-bg)", color: "var(--color-warning-text)" }}
        >
          {error}
        </div>
      )}
      <div className={s.grid2}>
        {item && (
          <Card as="section" aria-labelledby="ex-h">
            <h2 id="ex-h" style={{ fontSize: 28, letterSpacing: "-0.02em" }}>
              {item.name}
            </h2>
            <span className={s.meta} aria-live="polite">
              {fill(t.training.setOf, { n: Math.min(setNo, item.sets), total: item.sets })} ·{" "}
              {fill(t.training.target, {
                dose: doseText({ ...item, sets: 1 }, t.training).replace(/^1 × /, ""),
              })}
            </span>
            <ul
              style={{
                margin: 0,
                paddingLeft: 18,
                display: "flex",
                flexDirection: "column",
                gap: 6,
                color: "var(--color-text-body)",
              }}
            >
              {item.cues.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ul>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }} aria-label={t.training.setsLabel}>
              {Array.from({ length: item.sets }, (_, i) => {
                const entry = logged.filter((x) => x.exercise === item.exercise)[i];
                return (
                  <span
                    key={i}
                    style={{
                      padding: "6px 12px",
                      borderRadius: 999,
                      fontSize: 13,
                      fontWeight: 600,
                      border: entry
                        ? "1px solid var(--color-brand)"
                        : i === setNo - 1
                          ? "2px solid var(--color-text)"
                          : "1px dashed var(--color-line-muted)",
                      background: entry ? "var(--color-brand-light)" : "var(--color-card)",
                      color: entry ? "var(--color-brand-on-light)" : "var(--color-text)",
                    }}
                  >
                    {entry
                      ? `${entry.reps ?? ""}${entry.load_kg ? `×${entry.load_kg}` : ""} ✓`
                      : `Set ${i + 1}`}
                  </span>
                );
              })}
            </div>
            {!finishedItem && (
              <div style={{ display: "flex", gap: 24, flexWrap: "wrap" }}>
                {item.loadable && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                    <span className={s.meta}>{t.training.load}</span>
                    <Stepper
                      label={t.training.load}
                      value={load}
                      min={0}
                      max={500}
                      step={2.5}
                      onChange={setKg}
                    />
                  </div>
                )}
                {item.reps != null && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                    <span className={s.meta}>{t.training.repsLabel}</span>
                    <Stepper
                      label={t.training.repsLabel}
                      value={repCount}
                      min={0}
                      max={100}
                      onChange={setReps}
                    />
                  </div>
                )}
              </div>
            )}
            {rest > 0 ? (
              <div className={s.note} role="timer" aria-live="off">
                <strong>
                  {t.training.resting} {Math.floor(rest / 60)}:{String(rest % 60).padStart(2, "0")}
                </strong>
                <Button size="small" variant="ghost" onClick={() => setRest(0)}>
                  {t.training.skipRest}
                </Button>
              </div>
            ) : finishedItem ? (
              ex < items.length - 1 ? (
                <Button onClick={next} style={{ alignSelf: "flex-start" }}>
                  {fill(t.training.nextExercise, { name: items[ex + 1]!.name })}
                </Button>
              ) : (
                <Button onClick={() => void finish()} loading={saving} style={{ alignSelf: "flex-start" }}>
                  {t.training.finish}
                </Button>
              )
            ) : (
              <Button onClick={completeSet} style={{ alignSelf: "flex-start" }}>
                {t.training.completeSet}
              </Button>
            )}
            <p className={s.meta} style={{ margin: 0 }}>
              {t.training.painWarning}
            </p>
          </Card>
        )}
        <Card as="section" aria-labelledby="list-h">
          <h2 id="list-h" style={{ fontSize: 18 }}>
            {t.training.exercises}
          </h2>
          <ol className={s.list}>
            {items.map((it, i) => (
              <li
                key={it.index}
                style={
                  i === ex
                    ? { background: "var(--color-brand-light)", borderRadius: 12, padding: "12px 10px" }
                    : undefined
                }
              >
                <span className={s.num}>{i + 1}</span>
                <button
                  type="button"
                  onClick={() => {
                    setEx(i);
                    setKg(null);
                    setReps(null);
                    setRest(0);
                  }}
                  aria-current={i === ex ? "step" : undefined}
                  style={{
                    flex: 1,
                    textAlign: "left",
                    background: "none",
                    border: 0,
                    padding: 0,
                    font: "inherit",
                    color: "inherit",
                    fontWeight: i === ex ? 600 : 500,
                    cursor: "pointer",
                  }}
                >
                  {it.name}
                  <span className={s.meta} style={{ display: "block" }}>
                    {doseText(it, t.training)}
                  </span>
                </button>
                {doneOf(i) >= it.sets ? (
                  <span className={s.meta}>{t.training.doneMark}</span>
                ) : i === ex ? (
                  <span className={s.meta}>{t.training.now}</span>
                ) : null}
              </li>
            ))}
          </ol>
        </Card>
      </div>
    </Page>
  );
}
