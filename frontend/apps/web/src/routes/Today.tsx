import { dayCategory, doseText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import type { CoachSlug } from "@forma/shared/tokens";
import type { CSSProperties } from "react";
import { Link } from "react-router";

import { Button, ButtonLink } from "../components/Button/Button";
import { Card } from "../components/Card/Card";
import { CoachMark } from "../components/CoachMark/CoachMark";
import { Page } from "../components/Page/Page";
import { EmptyState, ErrorState, LoadingState } from "../components/StateScreen/StateScreen";
import { useAuth } from "../lib/auth";
import { useT } from "../lib/i18n";
import { greeting, useToday, useWriteProgram } from "../lib/training";
import s from "./training/Training.module.css";

export const coachName = (slug: string | null | undefined) =>
  slug ? slug[0]!.toUpperCase() + slug.slice(1) : "";

export function dayStyle(dayType: string): CSSProperties {
  const cat = dayCategory(dayType);
  return cat
    ? {
        background: `var(--cat-${cat}-bg)`,
        color: `var(--cat-${cat}-text)`,
        borderColor: `color-mix(in srgb, var(--cat-${cat}-accent) 35%, transparent)`,
      }
    : {
        background: "var(--color-page)",
        color: "var(--color-text-secondary)",
        borderColor: "var(--color-line)",
      };
}

/** Design: Main ("Bugün"). */
export function Today() {
  const t = useT();
  const { me } = useAuth();
  const today = useToday();
  const write = useWriteProgram();
  const name = me?.user.display_name?.split(" ")[0];
  const days = t.training.weekdays.split("|");
  const title = `${greeting(t.training)}${name ? `, ${name}` : ""}`;

  if (today.isPending)
    return (
      <Page title={t.nav.today}>
        <LoadingState />
      </Page>
    );
  if (today.isError)
    return (
      <Page title={t.nav.today}>
        <ErrorState onRetry={() => void today.refetch()} />
      </Page>
    );
  const d = today.data;
  const coach = (d.coach ?? "atlas") as CoachSlug;
  const date = new Date(d.date).toLocaleDateString("tr-TR", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });
  const session = d.session;

  return (
    <Page
      title={t.nav.today}
      heading={
        <header className={s.hero}>
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <h1 className={s.heroTitle}>{title}</h1>
            <p className={s.heroLead}>
              {date}
              {d.streak_days > 0 ? ` · ${fill(t.training.streak, { n: d.streak_days })}` : ""}
            </p>
          </div>
          {d.has_program && session ? (
            <div className={s.workoutCard}>
              <span className={s.eyebrow}>
                {fill(t.training.dayOf, { n: d.program_day, total: d.program_total })} ·{" "}
                {t.training.todayWorkout}
              </span>
              <strong style={{ fontSize: 26, letterSpacing: "-0.02em" }}>{session.title}</strong>
              <span style={{ color: "rgba(255,255,255,0.74)", fontSize: 14 }}>
                {fill(t.training.minutes, { n: session.minutes })} ·{" "}
                {fill(t.training.moves, { n: session.items.length })}
                {session.items[0] ? ` · ${fill(t.training.startsWith, { name: session.items[0].name })}` : ""}
              </span>
              <div
                style={{
                  display: "flex",
                  gap: 10,
                  alignItems: "flex-start",
                  fontSize: 14,
                  color: "rgba(255,255,255,0.86)",
                }}
              >
                <CoachMark who={coach} size={28} />
                <span>{session.note}</span>
              </div>
              {session.done ? (
                <span className={s.eyebrow}>{t.training.doneToday}</span>
              ) : (
                <ButtonLink
                  to={`/workout/${session.session_id}`}
                  variant="onHero"
                  style={{ alignSelf: "flex-start" }}
                >
                  {t.training.start}
                </ButtonLink>
              )}
              <Link to="/program/edit" style={{ color: "rgba(255,255,255,0.8)", fontSize: 14 }}>
                {t.training.editByChat} →
              </Link>
            </div>
          ) : d.has_program ? (
            <div className={s.workoutCard}>
              <strong style={{ fontSize: 22 }}>{t.training.restDay}</strong>
              <span style={{ color: "rgba(255,255,255,0.74)" }}>{t.training.restBody}</span>
            </div>
          ) : null}
        </header>
      }
    >
      {!d.has_program ? (
        <EmptyState
          title={t.training.noProgramTitle}
          body={t.training.noProgramBody}
          action={
            <Button loading={write.isPending} onClick={() => write.mutate()}>
              {t.training.writeProgram}
            </Button>
          }
        />
      ) : (
        <>
          <div className={s.stats}>
            <div className={s.stat}>
              <span className={s.meta}>{t.training.thisWeek}</span>
              <span className={s.statValue}>
                {d.week_done} / {d.week_planned}
              </span>
            </div>
            <div className={s.stat}>
              <span className={s.meta}>{t.training.program}</span>
              <span className={s.statValue}>
                {d.program_day} / {d.program_total}
              </span>
            </div>
            <div className={s.stat}>
              <span className={s.meta}>{t.training.streakLabel}</span>
              <span className={s.statValue}>
                {d.streak_days} {t.training.days}
              </span>
            </div>
          </div>

          <Card as="section" aria-labelledby="week-h">
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: 12,
                flexWrap: "wrap",
              }}
            >
              <h2 id="week-h" style={{ fontSize: 20 }}>
                {t.training.thisWeek}
              </h2>
              <Link to="/program">{t.training.openProgram} →</Link>
            </div>
            <ol className={s.week} style={{ listStyle: "none", margin: 0, padding: 0 }}>
              {d.week.map((w, i) => (
                <li
                  key={w.date}
                  className={`${s.day} ${w.status === "today" ? s.dayToday : ""}`}
                  style={w.status === "today" ? undefined : dayStyle(w.day_type)}
                  aria-current={w.status === "today" ? "date" : undefined}
                >
                  <span style={{ fontSize: 12, fontWeight: 600 }}>
                    {days[i]} {new Date(w.date).getDate()}
                  </span>
                  <span style={{ fontSize: 14, fontWeight: 600 }}>
                    {w.day_type === "rest" ? t.training.rest : w.title}
                  </span>
                  {w.status !== "rest" && w.status !== "planned" && (
                    <span
                      style={{ fontSize: 12, color: w.status === "today" ? "var(--color-lime)" : undefined }}
                    >
                      {t.training[`status_${w.status}`]}
                    </span>
                  )}
                </li>
              ))}
            </ol>
          </Card>

          {session && (
            <Card as="section" aria-labelledby="moves-h">
              <h2 id="moves-h" style={{ fontSize: 20 }}>
                {t.training.todaysMoves}
              </h2>
              <ol className={s.list}>
                {session.items.slice(0, 5).map((it, i) => (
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
              {session.items.length > 5 && (
                <span className={s.meta}>{fill(t.training.more, { n: session.items.length - 5 })}</span>
              )}
            </Card>
          )}
          <p className={s.meta}>{t.medical}</p>
        </>
      )}
    </Page>
  );
}
