import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { type category, coach as coachTokens, type CoachSlug } from "@forma/shared/tokens";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { StyleSheet, View } from "react-native";

import { BarChart } from "../components/Charts";
import { CoachMark } from "../components/CoachMark";
import { Notice } from "../components/Form";
import { StateScreen } from "../components/StateScreen";
import { Card, Chip } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useAuth, useT } from "../lib/auth";
import { useFormat } from "../lib/format";
import { coachName } from "../lib/training";
import { categoryColors, useTheme } from "../theme";

/** Weekly report: four numbers, the volume of eight weeks and the coach's comment. */
export function Weekly() {
  const t = useT();
  const { me } = useAuth();
  const { scheme } = useTheme();
  const { num, day } = useFormat();
  const weeks = useQuery({
    queryKey: ["progress-weeks"],
    queryFn: () => unwrap(api.GET("/api/v1/progress/weeks", { params: { query: { count: 8 } } })),
  });
  const [i, setI] = useState(0);
  if (weeks.isPending) return <StateScreen kind="loading" compact />;
  if (weeks.isError) return <StateScreen kind="error" compact onAction={() => void weeks.refetch()} />;
  const w = weeks.data[i]!;
  const prev = weeks.data[i + 1];
  const slug = (me?.profile.coach ?? "atlas") as CoachSlug;
  const change = prev?.volume_kg ? Math.round((100 * (w.volume_kg - prev.volume_kg)) / prev.volume_kg) : null;
  const names = [t.progress.thisWeek, t.progress.lastWeek, fill(t.progress.weeksAgo, { n: 2 })];
  const kpis: Array<[string, string, string | null, keyof typeof category]> = [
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
      <View style={styles.chips} accessibilityLabel={t.progress.tabWeek}>
        {weeks.data.slice(0, 3).map((week, n) => (
          <Chip key={week.start} label={names[n]!} selected={n === i} onPress={() => setI(n)} />
        ))}
      </View>
      <View style={styles.grid}>
        {kpis.map(([label, value, sub, cat]) => {
          const colors = categoryColors(cat, scheme);
          return (
            <View
              key={label}
              accessible
              accessibilityLabel={[label, value, sub].filter(Boolean).join(", ")}
              style={[styles.kpi, { backgroundColor: colors.bg }]}
            >
              <Text variant="small" color={colors.text}>
                {label}
              </Text>
              <Text variant="h2">{value}</Text>
              {sub ? (
                <Text variant="small" tone="body">
                  {sub}
                </Text>
              ) : null}
            </View>
          );
        })}
      </View>
      <Card>
        <View style={styles.between}>
          <Text variant="h3">{t.mobile.weeklyVolume}</Text>
          <Text variant="small" tone="secondary">
            {t.mobile.tonnes}
          </Text>
        </View>
        <BarChart
          title={t.progress.weeklyVolume}
          points={[...weeks.data].reverse().map((x) => ({
            label: day(x.start),
            value: x.volume_kg,
            short: num(x.volume_kg / 1000),
            display: `${num(x.volume_kg, 0)} kg`,
          }))}
        />
      </Card>
      <Card style={[styles.comment, { borderLeftColor: coachTokens[slug].strong }]}>
        <View style={styles.coach}>
          <CoachMark who={slug} size={36} />
          <Text variant="bodyStrong" style={styles.fill}>
            {fill(t.progress.coachComment, { coach: coachName(slug) })}
          </Text>
        </View>
        <Text tone="body">{w.comment}</Text>
        <Notice>{fill(t.progress.nextGoal, { goal: w.goal })}</Notice>
      </Card>
    </>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 12 },
  kpi: { flexGrow: 1, flexBasis: "45%", borderRadius: 18, padding: 14, gap: 3 },
  between: { flexDirection: "row", justifyContent: "space-between", alignItems: "baseline", gap: 8 },
  comment: { borderLeftWidth: 6, gap: 10 },
  coach: { flexDirection: "row", alignItems: "center", gap: 10 },
});
