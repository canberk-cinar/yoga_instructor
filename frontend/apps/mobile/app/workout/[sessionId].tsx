import { type Schemas, unwrap } from "@forma/shared/api";
import { doseText, errorText } from "@forma/shared/domain";
import { dativeTr, fill } from "@forma/shared/i18n";
import { matchMove } from "@forma/shared/poses";
import type { CoachSlug } from "@forma/shared/tokens";
import { useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Pressable, StyleSheet, View } from "react-native";

import { Button } from "../../src/components/Button";
import { CoachMark } from "../../src/components/CoachMark";
import { Notice, Stepper } from "../../src/components/Form";
import { OfflineNotice } from "../../src/components/OfflineNotice";
import { Icon } from "../../src/components/Icon";
import { RequireAccount } from "../../src/components/RequireAccount";
import { StateScreen } from "../../src/components/StateScreen";
import { StickFigure } from "../../src/components/StickFigure";
import { Card, Screen } from "../../src/components/Surface";
import { Text } from "../../src/components/Text";
import { api } from "../../src/lib/api";
import { useLocale, useT } from "../../src/lib/auth";
import { coachName, useProgram } from "../../src/lib/training";
import { fontFor, radius, useTheme } from "../../src/theme";

type SetIn = Schemas["SetIn"];
type Item = Schemas["ItemOut"];

const targetSeconds = (it: Item) => it.seconds ?? (it.minutes ? it.minutes * 60 : 0);
const clock = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

/** MobileExercise: one move at a time, its stick figure by phase, set logging and the rest timer. */
function Workout() {
  const t = useT();
  const { c } = useTheme();
  const locale = useLocale();
  const router = useRouter();
  const qc = useQueryClient();
  const { sessionId } = useLocalSearchParams<{ sessionId: string }>();
  const program = useProgram();
  const session = program.data?.sessions.find((x) => x.session_id === sessionId);
  const [startedAt] = useState(() => new Date());
  const [ex, setEx] = useState(0);
  const [phase, setPhase] = useState(0);
  const [logged, setLogged] = useState<SetIn[]>([]);
  const [kg, setKg] = useState<number | null>(null);
  const [reps, setReps] = useState<number | null>(null);
  const [rest, setRest] = useState(0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (rest <= 0) return;
    const id = setTimeout(() => setRest(rest - 1), 1000);
    return () => clearTimeout(id);
  }, [rest]);

  if (program.isPending)
    return (
      <Screen>
        <StateScreen kind="loading" compact />
      </Screen>
    );
  if (!session)
    return (
      <Screen>
        <StateScreen kind="error" compact onAction={() => void program.refetch()} />
      </Screen>
    );

  const coach = (program.data?.coach ?? "atlas") as CoachSlug;
  const items = session.items;
  const item = items[ex]!;
  const move = matchMove(item.name);
  const doneOf = (i: number) => logged.filter((x) => x.exercise === items[i]!.exercise).length;
  const setNo = doneOf(ex) + 1;
  const finishedItem = doneOf(ex) >= item.sets;
  const load = kg ?? item.suggested_load_kg ?? 0;
  const repCount = reps ?? item.reps ?? 0;
  const cue = move ? move.steps[phase] : item.cues[0];

  const goTo = (i: number) => {
    setEx(i);
    setPhase(0);
    setKg(null);
    setReps(null);
    setRest(0);
  };

  const completeSet = () => {
    const entry: SetIn = { exercise: item.exercise, set_no: setNo };
    if (item.reps != null) entry.reps = repCount;
    else entry.seconds = targetSeconds(item);
    if (item.loadable && load > 0) entry.load_kg = load;
    setLogged((l) => [...l, entry]);
    if (setNo < item.sets && item.rest_s > 0) setRest(item.rest_s);
  };

  const finish = async () => {
    setSaving(true);
    setError(null);
    try {
      const out = await unwrap(
        api.POST("/api/v1/workouts", {
          body: {
            session_id: session.session_id,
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
      router.replace(`/workout-done/${out.log_id}`);
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
      setSaving(false);
    }
  };

  const dose = doseText({ ...item, sets: 1 }, t.training).replace(/^1 × /, "");

  return (
    <Screen edges={["top", "bottom"]}>
      <OfflineNotice />
      <View style={styles.row}>
        <Pressable
          onPress={() => router.back()}
          accessibilityRole="button"
          accessibilityLabel={t.mobile.back}
          style={[styles.square, { borderColor: c.lineInput, backgroundColor: c.card }]}
        >
          <Icon name="back" size={20} color={c.text} strokeWidth={2} />
        </Pressable>
        <Text variant="label" tone="secondary" style={styles.center}>
          {session.title} ·{" "}
          {fill(t.training.exerciseOf, { n: ex + 1, total: items.length }).toLocaleLowerCase("tr")}
        </Text>
        <View style={styles.square} />
      </View>

      {move ? (
        <Card>
          <StickFigure move={move} step={phase} label={`${move.name}: ${cue}`} />
          <View
            accessibilityRole="tablist"
            accessibilityLabel={t.mobile.moveSteps}
            style={[styles.tabs, { backgroundColor: c.subtle }]}
          >
            {move.poses.map((_, i) => (
              <Pressable
                key={i}
                onPress={() => setPhase(i)}
                accessibilityRole="tab"
                accessibilityState={{ selected: i === phase }}
                style={[styles.tab, i === phase ? { backgroundColor: c.card } : null]}
              >
                <Text variant="label" style={i === phase ? styles.strong : null}>
                  {fill(t.mobile.stepN, { n: i + 1 })}
                </Text>
              </Pressable>
            ))}
          </View>
        </Card>
      ) : null}

      <View style={styles.titleRow}>
        <View style={styles.fill}>
          <Text variant="title">{item.name}</Text>
          <Text variant="label" tone="secondary" accessibilityLiveRegion="polite">
            {fill(t.training.setOf, { n: Math.min(setNo, item.sets), total: item.sets })} · {dose}
            {item.loadable && load > 0 ? ` · ${load.toLocaleString(locale)} kg` : ""}
          </Text>
        </View>
        {rest > 0 ? (
          <View style={[styles.restChip, { backgroundColor: c.subtle }]} accessibilityRole="timer">
            <Text variant="label" style={styles.strong}>
              {t.training.resting} {clock(rest)}
            </Text>
          </View>
        ) : null}
      </View>

      {cue ? (
        <View style={[styles.cue, { backgroundColor: c.brandLight }]}>
          <CoachMark who={coach} size={32} />
          <View style={styles.fill}>
            <Text variant="small" color={c.brandOnLight} style={styles.strong}>
              {coachName(coach)}
            </Text>
            <Text variant="label">{cue}</Text>
          </View>
        </View>
      ) : null}
      {!move && item.cues.length > 1
        ? item.cues.slice(1).map((x) => (
            <Text key={x} variant="label" tone="body">
              • {x}
            </Text>
          ))
        : null}

      <View style={styles.sets} accessibilityLabel={t.training.setsLabel}>
        {Array.from({ length: item.sets }, (_, i) => {
          const entry = logged.filter((x) => x.exercise === item.exercise)[i];
          return (
            <View
              key={i}
              style={[
                styles.setChip,
                entry
                  ? { borderColor: c.brand, backgroundColor: c.brandLight }
                  : i === setNo - 1
                    ? { borderColor: c.text, borderWidth: 2, backgroundColor: c.card }
                    : { borderColor: c.lineMuted, borderStyle: "dashed", backgroundColor: c.card },
              ]}
            >
              <Text variant="small" color={entry ? c.brandOnLight : c.text} style={styles.strong}>
                {entry
                  ? `${entry.reps ?? ""}${entry.load_kg ? `×${entry.load_kg.toLocaleString(locale)}` : ""} ✓`
                  : `Set ${i + 1}`}
              </Text>
            </View>
          );
        })}
      </View>

      {!finishedItem ? (
        <View style={styles.steppers}>
          {item.loadable ? (
            <View style={styles.gap6}>
              <Text variant="label" tone="secondary">
                {t.training.load}
              </Text>
              <Stepper label={t.training.load} value={load} min={0} max={500} step={2.5} onChange={setKg} />
            </View>
          ) : null}
          {item.reps != null ? (
            <View style={styles.gap6}>
              <Text variant="label" tone="secondary">
                {t.training.repsLabel}
              </Text>
              <Stepper label={t.training.repsLabel} value={repCount} min={0} max={100} onChange={setReps} />
            </View>
          ) : null}
        </View>
      ) : null}

      <View style={styles.row}>
        <Button
          label={fill(t.mobile.askCoach, { to: dativeTr(coachName(coach)) })}
          variant="secondary"
          style={styles.fill}
          onPress={() => router.navigate("/coach")}
        />
        <Button
          label={t.mobile.showTrainer}
          variant="secondary"
          style={styles.fill}
          onPress={() => router.navigate("/live")}
        />
      </View>

      {error ? <Notice>{error}</Notice> : null}
      {rest > 0 ? (
        <Button label={t.training.skipRest} variant="secondary" size="lg" onPress={() => setRest(0)} />
      ) : finishedItem ? (
        ex < items.length - 1 ? (
          <Button
            label={fill(t.training.nextExercise, { name: items[ex + 1]!.name })}
            size="lg"
            onPress={() => goTo(ex + 1)}
          />
        ) : (
          <Button label={t.training.finish} size="lg" loading={saving} onPress={() => void finish()} />
        )
      ) : (
        <Button label={t.training.completeSet} size="lg" onPress={completeSet} />
      )}
      {!(finishedItem && ex === items.length - 1) ? (
        <Button
          label={t.training.finish}
          variant="secondary"
          loading={saving}
          disabled={!logged.length}
          onPress={() => void finish()}
        />
      ) : null}

      <Card>
        <Text variant="h3">{t.training.exercises}</Text>
        {items.map((it, i) => (
          <Pressable
            key={it.index}
            onPress={() => goTo(i)}
            accessibilityRole="button"
            accessibilityState={{ selected: i === ex }}
            style={[styles.listRow, i === ex ? { backgroundColor: c.brandLight } : null]}
          >
            <Text variant="label" tone="secondary" style={styles.num}>
              {i + 1}
            </Text>
            <View style={styles.fill}>
              <Text variant="bodyStrong">{it.name}</Text>
              <Text variant="small" tone="secondary">
                {doseText(it, t.training)}
              </Text>
            </View>
            <Text variant="small" tone="secondary">
              {doneOf(i) >= it.sets ? t.training.doneMark : i === ex ? t.training.now : ""}
            </Text>
          </Pressable>
        ))}
      </Card>
      <Text variant="small" tone="secondary">
        {t.training.painWarning}
      </Text>
    </Screen>
  );
}

export default function WorkoutScreen() {
  return (
    <RequireAccount>
      <Workout />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  gap6: { gap: 6 },
  strong: { fontFamily: fontFor[600] },
  center: { flex: 1, textAlign: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 8 },
  square: {
    width: 44,
    height: 44,
    borderRadius: radius.input,
    borderWidth: 1,
    borderColor: "transparent",
    alignItems: "center",
    justifyContent: "center",
  },
  tabs: { flexDirection: "row", padding: 3, borderRadius: 10, gap: 4 },
  tab: { flex: 1, minHeight: 40, borderRadius: 8, alignItems: "center", justifyContent: "center" },
  titleRow: { flexDirection: "row", alignItems: "flex-end", gap: 10 },
  restChip: { paddingHorizontal: 12, paddingVertical: 7, borderRadius: radius.chip },
  cue: { flexDirection: "row", gap: 12, padding: 14, borderRadius: radius.inner },
  sets: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  setChip: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: radius.chip, borderWidth: 1 },
  steppers: { flexDirection: "row", flexWrap: "wrap", gap: 24 },
  listRow: { flexDirection: "row", alignItems: "center", gap: 10, padding: 10, borderRadius: 12 },
  num: { width: 18, textAlign: "center" },
});
