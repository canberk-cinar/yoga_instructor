import { ApiError, unwrap } from "@forma/shared/api";
import { type Catalog, type ProfileUpdate, recommendCoach } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import type { CoachSlug } from "@forma/shared/tokens";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router";

import { Button } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Chip, Tag } from "../../components/Chip/Chip";
import { CoachMark } from "../../components/CoachMark/CoachMark";
import { Choice, Stepper } from "../../components/Form/Form";
import { ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useCatalog } from "../../lib/catalog";
import { useT } from "../../lib/i18n";
import s from "./Onboarding.module.css";

type Step = "goal" | "level" | "sport" | "place" | "equip" | "coach" | "done";

interface Answers {
  goals: string[];
  level: string;
  days_per_week: number;
  session_minutes: number;
  pain_areas: string[];
  sports: string[];
  place: string;
  equipment: Record<string, string | null>;
  coach: CoachSlug | null;
}

const toggle = (list: string[], v: string) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);

/** Design: Onboarding (goal → level → sport → place → equipment → coach → done). Each step saves. */
export function Onboarding() {
  const t = useT();
  const auth = useAuth();
  const navigate = useNavigate();
  const catalog = useCatalog();
  const coaches = useQuery({ queryKey: ["coaches"], queryFn: () => unwrap(api.GET("/api/v1/coaches")) });
  const p = auth.me!.profile;
  const healthOk = auth.me!.health_processing_allowed;

  const [a, setA] = useState<Answers>(() => ({
    goals: p.goals.length ? p.goals : ["muscle"],
    level: p.level ?? "new",
    days_per_week: p.days_per_week ?? 3,
    session_minutes: p.session_minutes ?? 45,
    pain_areas: p.pain_areas,
    sports: p.sports.length ? p.sports : ["kuvvet"],
    place: p.place ?? "home",
    equipment: p.equipment ?? {},
    coach: (p.coach as CoachSlug | null) ?? null,
  }));
  const [i, setI] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const steps: Step[] = useMemo(
    () => [
      "goal",
      "level",
      "sport",
      "place",
      ...(a.place !== "gym" ? (["equip"] as const) : []),
      "coach",
      "done",
    ],
    [a.place],
  );
  const step = steps[Math.min(i, steps.length - 1)]!;
  const recommended = recommendCoach(a.sports, a.goals);
  const coach = a.coach ?? recommended;

  useEffect(() => {
    document.title = `${t.onboarding.step.replace("{n}", String(i + 1)).replace("{total}", String(steps.length))} · Forma`;
  }, [i, steps.length, t]);

  if (catalog.isPending) return <LoadingState />;
  if (catalog.isError) return <ErrorState onRetry={() => void catalog.refetch()} />;
  const c: Catalog = catalog.data;

  const patchFor = (st: Step): ProfileUpdate | null => {
    switch (st) {
      case "goal":
        return { goals: a.goals };
      case "level":
        return {
          level: a.level,
          days_per_week: a.days_per_week,
          session_minutes: a.session_minutes,
          ...(healthOk ? { pain_areas: a.pain_areas } : {}),
        };
      case "sport":
        return { sports: a.sports };
      case "place":
        return { place: a.place };
      case "equip":
        return { equipment: a.equipment };
      case "coach":
        return { coach };
      default:
        return null;
    }
  };

  async function next(save = true) {
    setError(null);
    const body = save ? patchFor(step) : null;
    setBusy(true);
    try {
      if (body) auth.setMe(await unwrap(api.PATCH("/api/v1/me/profile", { body })));
      if (step === "done") {
        auth.setMe(await unwrap(api.POST("/api/v1/me/profile/complete", {})));
        navigate("/", { replace: true });
        return;
      }
      setI(i + 1);
      window.scrollTo?.(0, 0);
    } catch (err) {
      setError(
        err instanceof ApiError && typeof err.detail === "string" ? err.detail : t.onboarding.saveError,
      );
    } finally {
      setBusy(false);
    }
  }

  const header: Record<Step, [string, string]> = {
    goal: [t.onboarding.goalTitle, t.onboarding.goalLead],
    level: [t.onboarding.levelTitle, t.onboarding.levelLead],
    sport: [t.onboarding.sportTitle, t.onboarding.sportLead],
    place: [t.onboarding.placeTitle, t.onboarding.placeLead],
    equip: [t.onboarding.equipTitle, t.onboarding.equipLead],
    coach: [t.onboarding.coachTitle, t.onboarding.coachLead],
    done: [t.onboarding.doneTitle, t.onboarding.doneLead],
  };
  const canNext = (step !== "goal" || a.goals.length > 0) && (step !== "sport" || a.sports.length > 0);

  const equipGroups = a.sports.flatMap((sp) => c.sports[sp]?.groups ?? []);
  const equipItems = [...new Set(equipGroups.flatMap((g) => g.items))];

  return (
    <div className={s.root}>
      <header className={s.top}>
        <strong style={{ fontSize: 20, letterSpacing: "-0.03em" }}>{t.brand}</strong>
        <div
          className={s.progress}
          role="progressbar"
          aria-label={fill(t.onboarding.step, { n: i + 1, total: steps.length })}
          aria-valuemin={1}
          aria-valuemax={steps.length}
          aria-valuenow={i + 1}
        >
          <span style={{ width: `${((i + 1) / steps.length) * 100}%` }} />
        </div>
        <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>
          {fill(t.onboarding.step, { n: i + 1, total: steps.length })}
        </span>
      </header>

      <main id="main" className={s.body}>
        <div>
          <h1 className={s.title}>{header[step][0]}</h1>
          <p className={s.lead}>{header[step][1]}</p>
        </div>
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

        {step === "goal" && (
          <>
            <div className={s.grid}>
              {Object.entries(c.goals).map(([k, g]) => (
                <Choice
                  key={k}
                  title={g.tr}
                  hint={g.hint}
                  selected={a.goals.includes(k)}
                  disabled={!a.goals.includes(k) && a.goals.length >= c.max_goals}
                  onClick={() => setA({ ...a, goals: toggle(a.goals, k) })}
                />
              ))}
            </div>
            <span aria-live="polite" style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>
              {fill(t.onboarding.goalCount, { n: a.goals.length })}
            </span>
          </>
        )}

        {step === "level" && (
          <>
            <div className={s.grid}>
              {Object.entries(c.levels).map(([k, l]) => (
                <Choice
                  key={k}
                  title={l.tr}
                  hint={l.hint}
                  selected={a.level === k}
                  onClick={() => setA({ ...a, level: k })}
                />
              ))}
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 24 }}>
              <div className={s.group}>
                <span className={s.groupTitle}>{t.onboarding.days}</span>
                <Stepper
                  label={t.onboarding.days}
                  value={a.days_per_week}
                  min={c.days_per_week[0]}
                  max={c.days_per_week[1]}
                  onChange={(v) => setA({ ...a, days_per_week: v })}
                />
              </div>
              <div className={s.group}>
                <span className={s.groupTitle}>{t.onboarding.minutes}</span>
                <Stepper
                  label={t.onboarding.minutes}
                  value={a.session_minutes}
                  min={c.session_minutes[0]}
                  max={c.session_minutes[1]}
                  step={15}
                  onChange={(v) => setA({ ...a, session_minutes: v })}
                />
              </div>
            </div>
            <div className={s.group}>
              <span className={s.groupTitle}>{t.onboarding.pain}</span>
              {healthOk ? (
                <div className={s.chips}>
                  {Object.entries(c.pain_areas).map(([k, v]) => (
                    <Chip
                      key={k}
                      selected={a.pain_areas.includes(k)}
                      onClick={() => setA({ ...a, pain_areas: toggle(a.pain_areas, k) })}
                    >
                      {v.tr}
                    </Chip>
                  ))}
                  <Chip selected={a.pain_areas.length === 0} onClick={() => setA({ ...a, pain_areas: [] })}>
                    {t.onboarding.painNone}
                  </Chip>
                </div>
              ) : (
                <p style={{ margin: 0, fontSize: 14, color: "var(--color-text-secondary)" }}>
                  {t.onboarding.painNeedsConsent}
                </p>
              )}
              <p style={{ margin: 0, fontSize: 12, color: "var(--color-text-secondary)" }}>
                {t.auth.medicalNote}
              </p>
            </div>
          </>
        )}

        {step === "sport" && (
          <>
            <div className={s.chips}>
              {Object.entries(c.sports).map(([k, sp]) => (
                <Chip
                  key={k}
                  selected={a.sports.includes(k)}
                  onClick={() => setA({ ...a, sports: toggle(a.sports, k) })}
                >
                  {sp.tr}
                </Chip>
              ))}
            </div>
            <span aria-live="polite" style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>
              {fill(t.onboarding.sportCount, { n: a.sports.length })}
            </span>
          </>
        )}

        {step === "place" && (
          <div className={s.grid}>
            {Object.entries(c.places).map(([k, pl]) => (
              <Choice
                key={k}
                title={pl.tr}
                hint={pl.hint}
                selected={a.place === k}
                onClick={() => setA({ ...a, place: k })}
              />
            ))}
          </div>
        )}

        {step === "equip" && (
          <>
            <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <Button
                variant="secondary"
                size="small"
                onClick={() =>
                  setA({
                    ...a,
                    equipment: Object.fromEntries(
                      [...new Set(a.sports.flatMap((sp) => c.sports[sp]?.basic ?? []))].map((k) => [
                        k,
                        a.equipment[k] ?? null,
                      ]),
                    ),
                  })
                }
              >
                {t.onboarding.quickStart}
              </Button>
              <span aria-live="polite" style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>
                {fill(t.onboarding.equipCount, { n: Object.keys(a.equipment).length })}
              </span>
            </div>
            {a.sports.map((sp) => (
              <section key={sp} className={s.group} aria-label={c.sports[sp]?.tr}>
                <h2 style={{ fontSize: 18 }}>{c.sports[sp]?.tr}</h2>
                {(c.sports[sp]?.groups ?? []).map((g) => (
                  <div key={g.tr} className={s.group}>
                    <span className={s.groupTitle}>{g.tr}</span>
                    <div className={s.chips}>
                      {g.items.map((item) => {
                        const spec = c.equipment[item];
                        const on = item in a.equipment;
                        return (
                          <span
                            key={item}
                            style={{ display: "inline-flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}
                          >
                            <Chip
                              selected={on}
                              title={spec?.hint || undefined}
                              onClick={() => {
                                const next = { ...a.equipment };
                                if (on) delete next[item];
                                else next[item] = null;
                                setA({ ...a, equipment: next });
                              }}
                            >
                              {spec?.tr ?? item}
                            </Chip>
                            {on && spec?.details && (
                              <select
                                aria-label={`${spec.tr}: ${t.onboarding.equipTitle}`}
                                value={a.equipment[item] ?? ""}
                                onChange={(e) =>
                                  setA({
                                    ...a,
                                    equipment: { ...a.equipment, [item]: e.target.value || null },
                                  })
                                }
                                style={{
                                  minHeight: 40,
                                  borderRadius: 10,
                                  border: "1px solid var(--color-line-input)",
                                  background: "var(--color-card)",
                                  color: "var(--color-text)",
                                  padding: "0 8px",
                                }}
                              >
                                <option value="">—</option>
                                {spec.details.map((d) => (
                                  <option key={d} value={d}>
                                    {d}
                                  </option>
                                ))}
                              </select>
                            )}
                          </span>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </section>
            ))}
            {equipItems.length === 0 && <p>{t.onboarding.sportCount.replace("{n}", "0")}</p>}
          </>
        )}

        {step === "coach" && (
          <div
            style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 12 }}
          >
            {(coaches.data ?? []).map((co) => {
              const slug = co.slug as CoachSlug;
              const on = coach === slug;
              return (
                <Card
                  key={slug}
                  as="article"
                  coach={slug}
                  style={on ? { borderWidth: 2, borderColor: `var(--coach-${slug}-strong)` } : undefined}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                    <CoachMark who={slug} size={48} />
                    {slug === recommended && <Tag tone="brand">{t.onboarding.recommended}</Tag>}
                  </div>
                  <h2 style={{ fontSize: 20 }}>{co.name}</h2>
                  <span style={{ fontSize: 14, fontWeight: 600, color: `var(--coach-${slug}-text)` }}>
                    {co.focus.tr}
                  </span>
                  <p style={{ margin: 0, fontSize: 14, color: "var(--color-text-body)" }}>
                    {co.description.tr}
                  </p>
                  {!co.ready && <Tag tone="warning">{t.coaches.soon}</Tag>}
                  <Button
                    variant={on ? "primary" : "secondary"}
                    aria-pressed={on}
                    style={{ marginTop: "auto" }}
                    onClick={() => setA({ ...a, coach: slug })}
                  >
                    {on ? t.coaches.picked : t.coaches.pick}
                  </Button>
                </Card>
              );
            })}
          </div>
        )}

        {step === "done" && (
          <Card>
            <div className={s.coachTip}>
              <CoachMark who={coach} size={40} />
              <span>{t.onboarding.changeLater}</span>
            </div>
            <dl className={s.summary}>
              <dt>{t.onboarding.goalTitle}</dt>
              <dd>{a.goals.map((g) => c.goals[g]?.tr).join(", ")}</dd>
              <dt>{t.onboarding.levelTitle}</dt>
              <dd>
                {c.levels[a.level]?.tr} · {a.days_per_week}× · {a.session_minutes} dk
              </dd>
              <dt>{t.onboarding.sportTitle}</dt>
              <dd>{a.sports.map((x) => c.sports[x]?.tr).join(", ")}</dd>
              <dt>{t.onboarding.placeTitle}</dt>
              <dd>{c.places[a.place]?.tr}</dd>
              <dt>{t.onboarding.coachTitle}</dt>
              <dd>{coach[0]!.toUpperCase() + coach.slice(1)}</dd>
            </dl>
            <p style={{ margin: 0, fontSize: 12, color: "var(--color-text-secondary)" }}>{t.medical}</p>
          </Card>
        )}
      </main>

      <footer className={s.footer}>
        <Button variant="ghost" onClick={() => setI(Math.max(0, i - 1))} disabled={i === 0 || busy}>
          {t.onboarding.back}
        </Button>
        <div style={{ display: "flex", gap: 8 }}>
          {step !== "done" && (
            <Button variant="secondary" onClick={() => void next(false)} disabled={busy}>
              {t.onboarding.skip}
            </Button>
          )}
          <Button onClick={() => void next()} loading={busy} disabled={!canNext}>
            {step === "done" ? t.onboarding.finish : t.onboarding.next}
          </Button>
        </div>
      </footer>
    </div>
  );
}
