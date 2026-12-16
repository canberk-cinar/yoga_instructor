import { unwrap } from "@forma/shared/api";
import { dayCategory, doseText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import type { CoachSlug } from "@forma/shared/tokens";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button, ButtonLink } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { CoachMark } from "../../components/CoachMark/CoachMark";
import { Hero } from "../../components/Hero/Hero";
import { Page } from "../../components/Page/Page";
import { EmptyState, ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { useToast } from "../../components/Toast/Toast";
import { api } from "../../lib/api";
import { useT } from "../../lib/i18n";
import { useProgram, useWriteProgram } from "../../lib/training";
import { errorText } from "../auth/AuthLayout";
import { coachName, dayStyle } from "../Today";
import s from "./Training.module.css";

const iso = (d: Date) => d.toISOString().slice(0, 10);

/** Design: WebProgram (calendar of the 4-week block, day details, move a day). */
export function Program() {
  const t = useT();
  const toast = useToast();
  const qc = useQueryClient();
  const program = useProgram();
  const write = useWriteProgram();
  const todayIso = iso(new Date());
  const [selected, setSelected] = useState<string | null>(null);
  const [moving, setMoving] = useState(false);
  const days = t.training.weekdays.split("|");
  const longDays = t.training.weekdaysLong.split("|");

  if (program.isPending)
    return (
      <Page title={t.training.program}>
        <LoadingState />
      </Page>
    );
  if (program.isError)
    return (
      <Page title={t.training.program}>
        <ErrorState onRetry={() => void program.refetch()} />
      </Page>
    );
  const p = program.data;
  if (!p) {
    return (
      <Page title={t.training.program}>
        <EmptyState
          title={t.training.noProgramTitle}
          body={t.training.noProgramBody}
          action={
            <Button loading={write.isPending} onClick={() => write.mutate()}>
              {t.training.writeProgram}
            </Button>
          }
        />
      </Page>
    );
  }

  const coach = p.coach as CoachSlug;
  const byDay = new Map(p.sessions.map((x) => [x.scheduled_on, x]));
  const start = new Date(p.starts_on);
  const monday = new Date(start);
  monday.setDate(start.getDate() - ((start.getDay() + 6) % 7));
  const cells: string[] = [];
  for (const d = new Date(monday); iso(d) <= p.ends_on || cells.length % 7 !== 0; d.setDate(d.getDate() + 1))
    cells.push(iso(d));
  const current =
    selected ??
    (byDay.has(todayIso)
      ? todayIso
      : (p.sessions.find((x) => x.scheduled_on >= todayIso)?.scheduled_on ?? p.sessions[0]!.scheduled_on));
  const session = byDay.get(current);
  const done = p.sessions.filter((x) => x.done).length;
  const pct = Math.round((done / p.sessions.length) * 100);

  async function moveTo(target: string) {
    if (!session) return;
    try {
      await unwrap(
        api.PATCH("/api/v1/program/sessions/{session_id}", {
          params: { path: { session_id: session.session_id } },
          body: { scheduled_on: target },
        }),
      );
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["program"] }),
        qc.invalidateQueries({ queryKey: ["today"] }),
      ]);
      setSelected(target);
      setMoving(false);
      toast(t.training.moved);
    } catch (err) {
      toast(errorText(err, t.states.errorBody));
    }
  }

  return (
    <Page
      title={p.title}
      heading={
        <Hero
          title={p.title}
          lead={`${fill(t.training.progress, { p: pct })} · ${fill(t.training.writtenBy, { coach: coachName(coach) })}`}
        >
          <ButtonLink to="/program/edit" variant="onHero">
            {t.training.editByChat}
          </ButtonLink>
          <ButtonLink to="/program/equipment" variant="secondary">
            {t.training.equipment}
          </ButtonLink>
        </Hero>
      }
    >
      <div className={s.grid2}>
        <Card as="section" aria-labelledby="cal-h">
          <h2 id="cal-h" style={{ fontSize: 20 }}>
            {t.nav.calendar}
          </h2>
          <div className={s.calendar} role="group" aria-labelledby="cal-h">
            {days.map((d) => (
              <span key={d} className={s.calHead} aria-hidden="true">
                {d}
              </span>
            ))}
            {cells.map((c) => {
              const x = byDay.get(c);
              const inRange = c >= p.starts_on && c <= p.ends_on;
              const label = `${new Date(c).getDate()} · ${x ? x.title : t.training.rest}`;
              if (moving && inRange && c !== current) {
                return (
                  <button
                    key={c}
                    type="button"
                    className={s.day}
                    style={{ ...dayStyle(x?.day_type ?? "rest"), minHeight: 64 }}
                    onClick={() => void moveTo(c)}
                    aria-label={`${t.training.moveTo} ${label}`}
                  >
                    <span style={{ fontSize: 12, fontWeight: 600 }}>{new Date(c).getDate()}</span>
                  </button>
                );
              }
              return x ? (
                <button
                  key={c}
                  type="button"
                  className={s.day}
                  style={{ ...dayStyle(x.day_type), minHeight: 64 }}
                  aria-pressed={c === current}
                  onClick={() => setSelected(c)}
                >
                  <span style={{ fontSize: 12, fontWeight: 600 }}>
                    {new Date(c).getDate()}
                    {c === todayIso && <span className={s.calTitle}> · {t.training.status_today}</span>}
                  </span>
                  {x.done && <span aria-hidden="true">✓</span>}
                  <span className={s.calTitle} style={{ fontSize: 12 }}>
                    {x.done ? `✓ ${x.title}` : x.title}
                  </span>
                </button>
              ) : (
                <span
                  key={c}
                  className={s.day}
                  style={{
                    ...dayStyle("rest"),
                    minHeight: 64,
                    ...(inRange ? {} : { background: "transparent", color: "var(--color-text-secondary)" }),
                  }}
                  aria-label={label}
                >
                  <span style={{ fontSize: 12 }}>{new Date(c).getDate()}</span>
                </span>
              );
            })}
          </div>
          {moving && (
            <div className={s.note} role="status">
              <span>{t.training.moveTo}</span>
              <Button size="small" variant="ghost" onClick={() => setMoving(false)}>
                {t.settings.cancel}
              </Button>
            </div>
          )}
        </Card>

        {session ? (
          <Card
            as="section"
            aria-labelledby="day-h"
            style={
              dayCategory(session.day_type)
                ? { borderTop: `6px solid var(--cat-${dayCategory(session.day_type)}-accent)` }
                : undefined
            }
          >
            <span className={s.meta}>
              {longDays[(new Date(session.scheduled_on).getDay() + 6) % 7]} ·{" "}
              {new Date(session.scheduled_on).toLocaleDateString("tr-TR", { day: "numeric", month: "long" })}{" "}
              ·{" "}
              {session.done
                ? t.training.status_done
                : session.scheduled_on < todayIso
                  ? t.training.status_missed
                  : t.training.status_planned}
            </span>
            <h2 id="day-h" style={{ fontSize: 24, letterSpacing: "-0.02em" }}>
              {session.title}
            </h2>
            <span className={s.meta}>
              {fill(t.training.minutes, { n: session.minutes })} ·{" "}
              {fill(t.training.moves, { n: session.items.length })}
            </span>
            <ol className={s.list}>
              {session.items.map((it, i) => (
                <li key={it.index}>
                  <span className={s.num}>{i + 1}</span>
                  <span style={{ flex: 1, fontWeight: 500 }}>{it.name}</span>
                  <span className={s.meta}>
                    {doseText(it, t.training)}
                    {it.suggested_load_kg ? ` · ${it.suggested_load_kg} kg` : ""}
                  </span>
                </li>
              ))}
            </ol>
            <div className={s.note}>
              <CoachMark who={coach} size={24} />
              <span>
                <strong>{fill(t.training.coachNote, { coach: coachName(coach) })}</strong> {session.note}
              </span>
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <ButtonLink to={`/workout/${session.session_id}`}>{t.training.openWorkout}</ButtonLink>
              {!session.done && (
                <Button variant="secondary" onClick={() => setMoving(true)}>
                  {t.training.move}
                </Button>
              )}
            </div>
          </Card>
        ) : (
          <EmptyState title={t.training.rest} body={t.training.restBody} />
        )}
      </div>
      <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
        <Button
          variant="ghost"
          loading={write.isPending}
          onClick={() => {
            if (window.confirm(t.training.rewriteConfirm)) write.mutate();
          }}
        >
          {t.training.rewrite}
        </Button>
        <span className={s.meta}>{t.medical}</span>
      </div>
    </Page>
  );
}
