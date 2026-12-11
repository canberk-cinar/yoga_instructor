import { unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { category } from "@forma/shared/tokens";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { type ReactNode, useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../../src/components/Button";
import { Notice } from "../../src/components/Form";
import { RequireAccount } from "../../src/components/RequireAccount";
import { StateScreen } from "../../src/components/StateScreen";
import { Card, Chip, Header, Screen } from "../../src/components/Surface";
import { Text } from "../../src/components/Text";
import { api } from "../../src/lib/api";
import { useAuth, useLocale, useT } from "../../src/lib/auth";
import { useCatalog } from "../../src/lib/catalog";
import { coachName, useProgram } from "../../src/lib/training";
import { fontFor, radius, useTheme } from "../../src/theme";

type Review = { feedback: string; adjustment: string; pain_needs_consent: boolean };

/** MobileWorkoutDone (WorkoutSummary): stats, sets and records, then RPE, mood and pain for the coach. */
function WorkoutDone() {
  const t = useT();
  const { c, scheme } = useTheme();
  const locale = useLocale();
  const router = useRouter();
  const qc = useQueryClient();
  const { me } = useAuth();
  const { logId } = useLocalSearchParams<{ logId: string }>();
  const catalog = useCatalog();
  const program = useProgram();
  const workout = useQuery({
    queryKey: ["workout", logId],
    queryFn: () => unwrap(api.GET("/api/v1/workouts/{log_id}", { params: { path: { log_id: logId } } })),
  });
  const [rpe, setRpe] = useState<number | null>(null);
  const [mood, setMood] = useState<"great" | "ok" | "tired" | null>(null);
  const [pain, setPain] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Review | null>(null);
  const [error, setError] = useState<string | null>(null);

  const frame = (body: ReactNode) => (
    <Screen padded={false} scroll={false}>
      <Header title={t.training.summaryTitle} onBack={() => router.navigate("/")} backLabel={t.mobile.back} />
      <Screen edges={["bottom"]}>{body}</Screen>
    </Screen>
  );
  if (workout.isPending) return frame(<StateScreen kind="loading" compact />);
  if (workout.isError)
    return frame(<StateScreen kind="error" compact onAction={() => void workout.refetch()} />);

  const w = workout.data;
  const coach = coachName(program.data?.coach ?? me?.profile.coach ?? "atlas");
  const session = program.data?.sessions.find((x) => x.session_id === w.session_id);
  const healthOk = !!me?.health_processing_allowed;
  const labels = t.training.rpeLabels.split("|");
  const names = new Map(session?.items.map((i) => [i.exercise, i.name]) ?? []);
  const grouped = new Map<string, typeof w.sets>();
  for (const x of w.sets) grouped.set(x.exercise, [...(grouped.get(x.exercise) ?? []), x]);
  const records = new Set(w.records.map((r) => r.exercise));
  const pr = {
    bg: category.nutrition.bg[scheme === "dark" ? 1 : 0],
    text: category.nutrition.text[scheme === "dark" ? 1 : 0],
  };

  const send = async () => {
    if (!rpe) return;
    setBusy(true);
    setError(null);
    try {
      setResult(
        await unwrap(
          api.POST("/api/v1/workouts/{log_id}/review", {
            params: { path: { log_id: w.log_id } },
            body: { rpe, mood, pain_areas: pain },
          }),
        ),
      );
      await qc.invalidateQueries({ queryKey: ["program"] });
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  };

  const stats: Array<[string, string, boolean]> = [
    [t.training.duration, fill(t.training.minutes, { n: w.duration_min }), false],
    [t.training.volume, `${w.volume_kg.toLocaleString(locale)} kg`, false],
    [
      t.training.setsLabel,
      w.sets_planned ? `${w.sets_done} / ${w.sets_planned}` : String(w.sets_done),
      false,
    ],
    [t.training.records, fill(t.training.newRecords, { n: w.records.length }), w.records.length > 0],
  ];

  return frame(
    <>
      <View style={[styles.hero, { backgroundColor: c.brandDark }]}>
        <Text variant="small" color={c.lime} style={styles.strong}>
          {session?.title ?? t.training.todayWorkout}
        </Text>
        <Text variant="title" color="#FFFFFF">
          {t.training.summaryTitle}
        </Text>
        <View style={styles.stats}>
          {stats.map(([k, v, hi]) => (
            <View key={k} style={styles.stat} accessible accessibilityLabel={`${k}: ${v}`}>
              <Text variant="small" color="rgba(255,255,255,0.7)">
                {k}
              </Text>
              <Text variant="h2" color={hi ? c.lime : "#FFFFFF"}>
                {v}
              </Text>
            </View>
          ))}
        </View>
      </View>

      <Card>
        <Text variant="h3">{t.training.yourSets}</Text>
        {Array.from(grouped).map(([ex, sets]) => (
          <View key={ex} style={[styles.row, styles.line, { borderTopColor: c.line }]}>
            <Text variant="bodyStrong" style={styles.fill}>
              {names.get(ex) ?? ex}
            </Text>
            <Text variant="label" tone="secondary">
              {sets.length} set{sets[0]?.load_kg ? ` · ${sets[0].load_kg.toLocaleString(locale)} kg` : ""}
            </Text>
            {records.has(ex) ? (
              <View style={[styles.pr, { backgroundColor: pr.bg }]}>
                <Text variant="small" color={pr.text} style={styles.strong}>
                  {t.training.pr}
                </Text>
              </View>
            ) : null}
          </View>
        ))}
      </Card>

      <Card>
        {!result ? (
          <>
            <Text variant="h3">{t.training.howHard}</Text>
            <Text variant="label" tone="secondary">
              {t.training.howHardHint}
            </Text>
            <View style={styles.rpe}>
              {Array.from({ length: 10 }, (_, i) => i + 1).map((n) => (
                <View key={n} style={styles.rpeCell}>
                  <Chip label={String(n)} selected={rpe === n} onPress={() => setRpe(n)} />
                </View>
              ))}
            </View>
            {rpe ? (
              <Text variant="label" tone="brand" accessibilityLiveRegion="polite">
                {rpe} · {labels[rpe - 1]}
              </Text>
            ) : null}
            <Text variant="bodyStrong">{t.training.feel}</Text>
            <View style={styles.chips}>
              {(["great", "ok", "tired"] as const).map((m) => (
                <Chip
                  key={m}
                  label={t.training[m === "great" ? "moodGreat" : m === "ok" ? "moodOk" : "moodTired"]}
                  selected={mood === m}
                  onPress={() => setMood(m)}
                />
              ))}
            </View>
            <Text variant="bodyStrong">{t.training.pain}</Text>
            {healthOk ? (
              <View style={styles.chips}>
                {Object.entries(catalog.data?.pain_areas ?? {}).map(([k, v]) => (
                  <Chip
                    key={k}
                    label={v.tr}
                    selected={pain.includes(k)}
                    onPress={() => setPain(pain.includes(k) ? pain.filter((x) => x !== k) : [...pain, k])}
                  />
                ))}
                <Chip label={t.training.painNone} selected={pain.length === 0} onPress={() => setPain([])} />
              </View>
            ) : (
              <Text variant="label" tone="secondary">
                {t.training.painNeedsConsent}
              </Text>
            )}
            {error ? <Notice>{error}</Notice> : null}
            <Button label={t.training.send} disabled={!rpe} loading={busy} onPress={() => void send()} />
          </>
        ) : (
          <>
            <Text variant="h3">{fill(t.training.feedbackTitle, { coach })}</Text>
            <Text accessibilityLiveRegion="polite">{result.feedback}</Text>
            <Notice tone="ok">{fill(t.training.adjustment, { text: result.adjustment })}</Notice>
            {result.pain_needs_consent ? (
              <Text variant="label" tone="secondary">
                {t.training.painNeedsConsent}
              </Text>
            ) : null}
          </>
        )}
        <Text variant="small" tone="secondary">
          {t.training.painWarning}
        </Text>
      </Card>
      <Button
        label={t.training.toProgress}
        variant="secondary"
        onPress={() => router.push({ pathname: "/soon", params: { title: t.mobile.progressCard } })}
      />
      <Button label={t.training.toToday} onPress={() => router.navigate("/")} />
    </>,
  );
}

export default function WorkoutDoneScreen() {
  return (
    <RequireAccount>
      <WorkoutDone />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  strong: { fontFamily: fontFor[600] },
  row: { flexDirection: "row", alignItems: "center", gap: 10 },
  line: { borderTopWidth: 1, paddingVertical: 10 },
  hero: { borderRadius: 24, padding: 20, gap: 10 },
  stats: { flexDirection: "row", flexWrap: "wrap", rowGap: 12 },
  stat: { width: "50%", gap: 2 },
  pr: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: radius.chip },
  rpe: { flexDirection: "row", flexWrap: "wrap", rowGap: 6 },
  rpeCell: { width: "20%", alignItems: "center" },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
});
