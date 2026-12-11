import { ApiError, unwrap } from "@forma/shared/api";
import { type Catalog, type ProfileUpdate, recommendCoach } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import type { CoachSlug } from "@forma/shared/tokens";
import { useQuery } from "@tanstack/react-query";
import { Redirect, useRouter } from "expo-router";
import { type ComponentRef, useMemo, useRef, useState } from "react";
import { ScrollView, StyleSheet, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { Button } from "../src/components/Button";
import { CoachMark } from "../src/components/CoachMark";
import { Choice, Notice, Stepper } from "../src/components/Form";
import { StateScreen } from "../src/components/StateScreen";
import { Card, Chip } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { api } from "../src/lib/api";
import { useAuth, useT } from "../src/lib/auth";
import { useCatalog } from "../src/lib/catalog";
import { coachColors, radius, useTheme } from "../src/theme";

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

/** MobileOnboarding: goal → level → sport → place → equipment → coach → done; each step saves. */
export default function Onboarding() {
  const { status, me } = useAuth();
  const catalog = useCatalog();
  if (status === "anonymous") return <Redirect href="/welcome" />;
  if (!me) return <StateScreen kind="loading" />;
  if (me.profile.onboarding_completed_at) return <Redirect href="/" />;
  if (catalog.isPending) return <StateScreen kind="loading" />;
  if (catalog.isError) return <StateScreen kind="error" onAction={() => void catalog.refetch()} />;
  return <Wizard c={catalog.data} />;
}

function Wizard({ c }: { c: Catalog }) {
  const t = useT();
  const theme = useTheme();
  const router = useRouter();
  const auth = useAuth();
  const scroll = useRef<ComponentRef<typeof ScrollView>>(null);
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
  const stepLabel = fill(t.onboarding.step, { n: i + 1, total: steps.length });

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

  const next = async (save = true) => {
    setError(null);
    const body = save ? patchFor(step) : null;
    setBusy(true);
    try {
      if (body) auth.setMe(await unwrap(api.PATCH("/api/v1/me/profile", { body })));
      if (step === "done") {
        auth.setMe(await unwrap(api.POST("/api/v1/me/profile/complete", {})));
        router.replace("/");
        return;
      }
      setI(i + 1);
      scroll.current?.scrollTo({ y: 0, animated: false });
    } catch (e) {
      setError(e instanceof ApiError && typeof e.detail === "string" ? e.detail : t.onboarding.saveError);
    } finally {
      setBusy(false);
    }
  };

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
  const { c: col } = theme;

  return (
    <SafeAreaView edges={["top", "bottom"]} style={[styles.fill, { backgroundColor: col.page }]}>
      <View style={styles.top}>
        <Text variant="h3" tone="brand">
          {t.brand}
        </Text>
        <View
          accessibilityRole="progressbar"
          accessibilityLabel={stepLabel}
          accessibilityValue={{ min: 1, max: steps.length, now: i + 1 }}
          style={[styles.track, { backgroundColor: col.line }]}
        >
          <View
            style={[styles.bar, { width: `${((i + 1) / steps.length) * 100}%`, backgroundColor: col.brand }]}
          />
        </View>
        <Text variant="small" tone="secondary">
          {stepLabel}
        </Text>
      </View>

      <ScrollView ref={scroll} contentContainerStyle={styles.body} keyboardShouldPersistTaps="handled">
        <Text variant="title">{header[step][0]}</Text>
        <Text tone="secondary">{header[step][1]}</Text>
        {error ? <Notice>{error}</Notice> : null}

        {step === "goal" ? (
          <>
            {Object.entries(c.goals).map(([k, g]) => (
              <Choice
                key={k}
                multi
                title={g.tr}
                hint={g.hint}
                selected={a.goals.includes(k)}
                disabled={!a.goals.includes(k) && a.goals.length >= c.max_goals}
                onPress={() => setA({ ...a, goals: toggle(a.goals, k) })}
              />
            ))}
            <Text variant="label" tone="secondary" accessibilityLiveRegion="polite">
              {fill(t.onboarding.goalCount, { n: a.goals.length })}
            </Text>
          </>
        ) : null}

        {step === "level" ? (
          <>
            {Object.entries(c.levels).map(([k, l]) => (
              <Choice
                key={k}
                title={l.tr}
                hint={l.hint}
                selected={a.level === k}
                onPress={() => setA({ ...a, level: k })}
              />
            ))}
            <View style={styles.pair}>
              <View style={styles.group}>
                <Text variant="label" tone="body">
                  {t.onboarding.days}
                </Text>
                <Stepper
                  label={t.onboarding.days}
                  value={a.days_per_week}
                  min={c.days_per_week[0]}
                  max={c.days_per_week[1]}
                  onChange={(v) => setA({ ...a, days_per_week: v })}
                />
              </View>
              <View style={styles.group}>
                <Text variant="label" tone="body">
                  {t.onboarding.minutes}
                </Text>
                <Stepper
                  label={t.onboarding.minutes}
                  value={a.session_minutes}
                  min={c.session_minutes[0]}
                  max={c.session_minutes[1]}
                  step={15}
                  onChange={(v) => setA({ ...a, session_minutes: v })}
                />
              </View>
            </View>
            <Text variant="bodyStrong">{t.onboarding.pain}</Text>
            {healthOk ? (
              <View style={styles.chips}>
                {Object.entries(c.pain_areas).map(([k, v]) => (
                  <Chip
                    key={k}
                    label={v.tr}
                    selected={a.pain_areas.includes(k)}
                    onPress={() => setA({ ...a, pain_areas: toggle(a.pain_areas, k) })}
                  />
                ))}
                <Chip
                  label={t.onboarding.painNone}
                  selected={a.pain_areas.length === 0}
                  onPress={() => setA({ ...a, pain_areas: [] })}
                />
              </View>
            ) : (
              <Text variant="label" tone="secondary">
                {t.onboarding.painNeedsConsent}
              </Text>
            )}
            <Text variant="small" tone="secondary">
              {t.auth.medicalNote}
            </Text>
          </>
        ) : null}

        {step === "sport" ? (
          <>
            <View style={styles.chips}>
              {Object.entries(c.sports).map(([k, sp]) => (
                <Chip
                  key={k}
                  label={sp.tr}
                  selected={a.sports.includes(k)}
                  onPress={() => setA({ ...a, sports: toggle(a.sports, k) })}
                />
              ))}
            </View>
            <Text variant="label" tone="secondary" accessibilityLiveRegion="polite">
              {fill(t.onboarding.sportCount, { n: a.sports.length })}
            </Text>
          </>
        ) : null}

        {step === "place"
          ? Object.entries(c.places).map(([k, pl]) => (
              <Choice
                key={k}
                title={pl.tr}
                hint={pl.hint}
                selected={a.place === k}
                onPress={() => setA({ ...a, place: k })}
              />
            ))
          : null}

        {step === "equip" ? (
          <>
            <View style={styles.row}>
              <Button
                label={t.onboarding.quickStart}
                variant="secondary"
                onPress={() =>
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
              />
              <Text variant="label" tone="secondary" accessibilityLiveRegion="polite">
                {fill(t.onboarding.equipCount, { n: Object.keys(a.equipment).length })}
              </Text>
            </View>
            {a.sports.map((sp) => (
              <View key={sp} style={styles.group}>
                <Text variant="h3">{c.sports[sp]?.tr}</Text>
                {(c.sports[sp]?.groups ?? []).map((g) => (
                  <View key={g.tr} style={styles.group}>
                    <Text variant="label" tone="secondary">
                      {g.tr}
                    </Text>
                    <View style={styles.chips}>
                      {g.items.map((item) => {
                        const spec = c.equipment[item];
                        const on = item in a.equipment;
                        return (
                          <Chip
                            key={item}
                            label={spec?.tr ?? item}
                            selected={on}
                            onPress={() => {
                              const nextEq = { ...a.equipment };
                              if (on) delete nextEq[item];
                              else nextEq[item] = null;
                              setA({ ...a, equipment: nextEq });
                            }}
                          />
                        );
                      })}
                    </View>
                    {g.items
                      .filter((item) => item in a.equipment && c.equipment[item]?.details)
                      .map((item) => (
                        <View key={item} style={styles.details}>
                          <Text variant="small" tone="secondary">
                            {c.equipment[item]!.tr}
                          </Text>
                          <View style={styles.chips}>
                            {c.equipment[item]!.details!.map((d) => (
                              <Chip
                                key={d}
                                label={d}
                                selected={a.equipment[item] === d}
                                onPress={() =>
                                  setA({
                                    ...a,
                                    equipment: { ...a.equipment, [item]: a.equipment[item] === d ? null : d },
                                  })
                                }
                              />
                            ))}
                          </View>
                        </View>
                      ))}
                  </View>
                ))}
              </View>
            ))}
          </>
        ) : null}

        {step === "coach"
          ? (coaches.data ?? []).map((co) => {
              const slug = co.slug as CoachSlug;
              const on = coach === slug;
              const cc = coachColors(slug, theme.scheme);
              return (
                <Card
                  key={slug}
                  tint={cc.bg}
                  style={
                    on ? { borderWidth: 2, borderColor: cc.strong } : { borderWidth: 1, borderColor: cc.line }
                  }
                >
                  <View style={styles.coachTop}>
                    <CoachMark who={slug} size={48} />
                    {slug === recommended ? (
                      <View style={[styles.tag, { backgroundColor: col.card }]}>
                        <Text variant="small" tone="brand">
                          {t.onboarding.recommended}
                        </Text>
                      </View>
                    ) : null}
                  </View>
                  <Text variant="h2">{co.name}</Text>
                  <Text variant="label" color={cc.text}>
                    {co.focus.tr}
                  </Text>
                  <Text variant="label" tone="body">
                    {co.description.tr}
                  </Text>
                  {!co.ready ? (
                    <Text variant="small" tone="warning">
                      {t.coaches.soon}
                    </Text>
                  ) : null}
                  <Button
                    label={on ? t.coaches.picked : t.coaches.pick}
                    variant={on ? "primary" : "secondary"}
                    onPress={() => setA({ ...a, coach: slug })}
                  />
                </Card>
              );
            })
          : null}

        {step === "done" ? (
          <Card>
            <View style={styles.row}>
              <CoachMark who={coach} size={40} />
              <Text variant="label" tone="body" style={styles.fill}>
                {t.onboarding.changeLater}
              </Text>
            </View>
            {(
              [
                [t.onboarding.goalTitle, a.goals.map((g) => c.goals[g]?.tr).join(", ")],
                [
                  t.onboarding.levelTitle,
                  `${c.levels[a.level]?.tr} · ${a.days_per_week}× · ${a.session_minutes} dk`,
                ],
                [t.onboarding.sportTitle, a.sports.map((x) => c.sports[x]?.tr).join(", ")],
                [t.onboarding.placeTitle, c.places[a.place]?.tr ?? ""],
                [t.onboarding.coachTitle, coach[0]!.toUpperCase() + coach.slice(1)],
              ] as const
            ).map(([k, v]) => (
              <View key={k} style={styles.summary}>
                <Text variant="small" tone="secondary">
                  {k}
                </Text>
                <Text variant="bodyStrong">{v}</Text>
              </View>
            ))}
            <Text variant="small" tone="secondary">
              {t.medical}
            </Text>
          </Card>
        ) : null}
      </ScrollView>

      <View style={[styles.footer, { borderTopColor: col.line, backgroundColor: col.card }]}>
        <Button
          label={t.onboarding.back}
          variant="ghost"
          disabled={i === 0 || busy}
          onPress={() => setI(Math.max(0, i - 1))}
        />
        <View style={styles.footerRight}>
          {step !== "done" ? (
            <Button
              label={t.onboarding.skip}
              variant="secondary"
              disabled={busy}
              onPress={() => void next(false)}
            />
          ) : null}
          <Button
            label={step === "done" ? t.onboarding.finish : t.onboarding.next}
            loading={busy}
            disabled={!canNext}
            onPress={() => void next()}
          />
        </View>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  top: { flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 20, height: 56 },
  track: { flex: 1, height: 6, borderRadius: 3, overflow: "hidden" },
  bar: { height: 6, borderRadius: 3 },
  body: { padding: 20, gap: 12, paddingBottom: 32 },
  pair: { flexDirection: "row", flexWrap: "wrap", gap: 24 },
  group: { gap: 8 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  row: { flexDirection: "row", alignItems: "center", gap: 12, flexWrap: "wrap" },
  details: { gap: 6, paddingLeft: 8 },
  coachTop: { flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start" },
  tag: { paddingHorizontal: 10, paddingVertical: 4, borderRadius: radius.chip },
  summary: { gap: 2, paddingVertical: 4 },
  footer: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 8,
    paddingHorizontal: 16,
    paddingVertical: 10,
    borderTopWidth: 1,
  },
  footerRight: { flexDirection: "row", gap: 8 },
});
