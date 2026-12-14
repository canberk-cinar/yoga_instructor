import { unwrap } from "@forma/shared/api";
import { doseText, errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import type { CoachSlug } from "@forma/shared/tokens";
import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useState } from "react";
import { Pressable, StyleSheet, View } from "react-native";

import { Button } from "../../src/components/Button";
import { CoachMark } from "../../src/components/CoachMark";
import { Notice } from "../../src/components/Form";
import { OfflineNotice } from "../../src/components/OfflineNotice";
import { StateScreen } from "../../src/components/StateScreen";
import { Card, Screen } from "../../src/components/Surface";
import { Text } from "../../src/components/Text";
import { api } from "../../src/lib/api";
import { useLocale, useT } from "../../src/lib/auth";
import { confirm } from "../../src/lib/confirm";
import { coachName, dayColors, isoDay, useProgram, useWriteProgram } from "../../src/lib/training";
import { fontFor, radius, useTheme } from "../../src/theme";

const WHITE = "#FFFFFF";
const LEGEND = ["upper", "lower", "full", "mobility", "cardio"] as const;

/** MobileProgram: the 4-week block as a calendar, the chosen day's workout, move a day. */
export default function ProgramTab() {
  const t = useT();
  const { c, scheme } = useTheme();
  const locale = useLocale();
  const router = useRouter();
  const qc = useQueryClient();
  const program = useProgram();
  const write = useWriteProgram();
  const todayIso = isoDay(new Date());
  const [selected, setSelected] = useState<string | null>(null);
  const [moving, setMoving] = useState(false);
  const [msg, setMsg] = useState<{ tone: "ok" | "warning"; text: string } | null>(null);
  const days = t.training.weekdays.split("|");
  const longDays = t.training.weekdaysLong.split("|");

  if (program.isPending)
    return (
      <Screen>
        <StateScreen kind="loading" compact />
      </Screen>
    );
  if (program.data === undefined)
    return (
      <Screen>
        <StateScreen kind="error" compact onAction={() => void program.refetch()} />
      </Screen>
    );
  const p = program.data;
  if (!p)
    return (
      <Screen>
        <Text variant="title">{t.nav.program}</Text>
        <StateScreen
          kind="empty"
          compact
          title={t.training.noProgramTitle}
          body={t.training.noProgramBody}
          actionLabel={t.training.writeProgram}
          onAction={write.isPending ? undefined : () => write.mutate()}
        />
      </Screen>
    );

  const coach = p.coach as CoachSlug;
  const byDay = new Map(p.sessions.map((x) => [x.scheduled_on, x]));
  const start = new Date(p.starts_on);
  const monday = new Date(start);
  monday.setDate(start.getDate() - ((start.getDay() + 6) % 7));
  const cells: string[] = [];
  for (
    const d = new Date(monday);
    isoDay(d) <= p.ends_on || cells.length % 7 !== 0;
    d.setDate(d.getDate() + 1)
  )
    cells.push(isoDay(d));
  const current =
    selected ??
    (byDay.has(todayIso)
      ? todayIso
      : (p.sessions.find((x) => x.scheduled_on >= todayIso)?.scheduled_on ?? p.sessions[0]!.scheduled_on));
  const session = byDay.get(current);
  const done = p.sessions.filter((x) => x.done).length;
  const pct = Math.round((done / p.sessions.length) * 100);
  const dayIndex = Math.min(p.sessions.length, done + 1);
  const dayName = (iso: string) => longDays[(new Date(iso).getDay() + 6) % 7];
  const dateLong = (iso: string) =>
    new Date(iso).toLocaleDateString(locale, { day: "numeric", month: "long" });

  const moveTo = async (target: string) => {
    if (!session) return;
    setMsg(null);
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
      setMsg({ tone: "ok", text: t.training.moved });
    } catch (e) {
      setMsg({ tone: "warning", text: errorText(e, t.states.errorBody) });
    }
  };

  const rewrite = async () => {
    if (await confirm(t.training.rewriteConfirm, t.mobile.confirm, t.settings.cancel)) write.mutate();
  };

  const status = (iso: string, isDone: boolean) =>
    isDone
      ? t.training.status_done
      : iso === todayIso
        ? t.training.status_today
        : iso < todayIso
          ? t.training.status_missed
          : t.training.status_planned;

  return (
    <Screen>
      <OfflineNotice />
      <View style={[styles.hero, { backgroundColor: c.brandDark }]}>
        <View style={styles.chip}>
          <Text variant="small" color={c.lime} style={styles.strong}>
            {fill(t.training.dayOf, { n: dayIndex, total: p.sessions.length })} · %{pct}
          </Text>
        </View>
        <Text variant="display" color={WHITE}>
          {p.title}
        </Text>
        <View style={styles.row}>
          <CoachMark who={coach} size={22} />
          <Text variant="label" color="rgba(255,255,255,0.75)" style={styles.fill}>
            {fill(t.training.writtenBy, { coach: coachName(coach) })}
          </Text>
        </View>
        <View style={styles.heroButtons}>
          <Button
            label={t.mobile.editShort}
            variant="lime"
            style={styles.fill}
            onPress={() => router.push("/program-chat")}
          />
          <Pressable
            onPress={() => router.push("/equipment")}
            accessibilityRole="button"
            style={styles.outline}
          >
            <Text variant="label" color={WHITE}>
              {t.training.equipment}
            </Text>
          </Pressable>
        </View>
      </View>

      <Card>
        <View style={styles.grid}>
          {days.map((d) => (
            <Text key={d} variant="small" tone="secondary" style={styles.head} importantForAccessibility="no">
              {d}
            </Text>
          ))}
          {cells.map((iso) => {
            const x = byDay.get(iso);
            const inRange = iso >= p.starts_on && iso <= p.ends_on;
            const dc = dayColors(x?.day_type ?? "rest", scheme, c);
            const n = new Date(iso).getDate();
            const label = `${n} · ${x ? x.title : t.training.rest}`;
            const isToday = iso === todayIso;
            const isSel = iso === current;
            const target = moving && inRange && iso !== current;
            if (!inRange) return <View key={iso} style={styles.cell} />;
            return (
              <View key={iso} style={styles.cell}>
                <Pressable
                  onPress={target ? () => void moveTo(iso) : x ? () => setSelected(iso) : undefined}
                  disabled={!target && !x}
                  accessibilityRole="button"
                  accessibilityLabel={target ? `${t.training.moveTo} ${label}` : label}
                  accessibilityState={{ selected: isSel }}
                  style={[
                    styles.dayCell,
                    {
                      backgroundColor: dc.bg,
                      borderColor: isSel && !isToday ? c.text : dc.accent + (isToday ? "" : "55"),
                      borderWidth: isToday || isSel ? 2 : 1,
                    },
                    target ? { borderStyle: "dashed", borderColor: c.brand } : null,
                  ]}
                >
                  <Text variant="label" color={x ? dc.text : c.textSecondary} style={styles.strong}>
                    {n}
                  </Text>
                  <View style={[styles.dot, { backgroundColor: x?.done ? c.brand : "transparent" }]} />
                </Pressable>
              </View>
            );
          })}
        </View>
        <View style={styles.legend} accessibilityLabel={t.mobile.legend}>
          {LEGEND.map((k) => {
            const dc = dayColors(k, scheme, c);
            return (
              <View key={k} style={styles.row}>
                <View style={[styles.swatch, { backgroundColor: dc.bg, borderColor: dc.accent }]} />
                <Text variant="small" tone="body">
                  {t.mobile.legendNames.split("|")[LEGEND.indexOf(k)]}
                </Text>
              </View>
            );
          })}
        </View>
        {moving ? (
          <View style={styles.row}>
            <Text variant="label" tone="brand" style={styles.fill}>
              {t.training.moveTo}
            </Text>
            <Button label={t.settings.cancel} variant="ghost" onPress={() => setMoving(false)} />
          </View>
        ) : null}
      </Card>

      {msg ? <Notice tone={msg.tone}>{msg.text}</Notice> : null}

      {session ? (
        <Card>
          <View style={[styles.row, styles.wrap]}>
            <View style={[styles.tag, { backgroundColor: dayColors(session.day_type, scheme, c).bg }]}>
              <Text variant="small" color={dayColors(session.day_type, scheme, c).text} style={styles.strong}>
                {session.title}
              </Text>
            </View>
            <Text variant="small" tone="secondary">
              {dayName(session.scheduled_on)}, {dateLong(session.scheduled_on)} ·{" "}
              {status(session.scheduled_on, session.done)}
            </Text>
          </View>
          <Text variant="h2">
            {session.title}{" "}
            <Text variant="label" tone="secondary">
              · {fill(t.training.minutes, { n: session.minutes })}
            </Text>
          </Text>
          {session.items.map((it) => (
            <View key={it.index} style={[styles.item, { borderTopColor: c.line }]}>
              <Text variant="bodyStrong" style={styles.fill}>
                {it.name}
              </Text>
              <Text variant="label" tone="secondary">
                {doseText(it, t.training)}
                {it.suggested_load_kg ? ` · ${it.suggested_load_kg.toLocaleString(locale)} kg` : ""}
              </Text>
            </View>
          ))}
          {session.note ? (
            <View style={[styles.coachNote, { backgroundColor: c.page }]}>
              <Text variant="label" tone="body">
                <Text variant="label" style={styles.strong}>
                  {fill(t.training.coachNote, { coach: coachName(coach) })}
                </Text>{" "}
                {session.note}
              </Text>
            </View>
          ) : null}
          <Button
            label={t.training.openWorkout}
            onPress={() => router.push(`/workout/${session.session_id}`)}
          />
          {!session.done ? (
            <Button label={t.training.move} variant="secondary" onPress={() => setMoving(true)} />
          ) : null}
        </Card>
      ) : (
        <StateScreen kind="empty" compact title={t.training.rest} body={t.training.restBody} />
      )}
      <Button
        label={t.training.rewrite}
        variant="ghost"
        loading={write.isPending}
        onPress={() => void rewrite()}
      />
      <Text variant="small" tone="secondary">
        {t.medical}
      </Text>
    </Screen>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  strong: { fontFamily: fontFor[600] },
  row: { flexDirection: "row", alignItems: "center", gap: 8 },
  wrap: { flexWrap: "wrap" },
  hero: { borderRadius: 24, padding: 20, gap: 8 },
  chip: {
    alignSelf: "flex-start",
    height: 26,
    paddingHorizontal: 10,
    borderRadius: radius.chip,
    backgroundColor: "rgba(255,255,255,0.09)",
    justifyContent: "center",
  },
  heroButtons: { flexDirection: "row", gap: 8, marginTop: 4 },
  outline: {
    flex: 1,
    minHeight: 48,
    borderRadius: radius.input,
    borderWidth: 1,
    borderColor: "rgba(255,255,255,0.3)",
    alignItems: "center",
    justifyContent: "center",
  },
  grid: { flexDirection: "row", flexWrap: "wrap", rowGap: 4 },
  head: { width: `${100 / 7}%`, textAlign: "center" },
  cell: { width: `${100 / 7}%`, height: 44, paddingHorizontal: 2 },
  dayCell: { flex: 1, borderRadius: 12, alignItems: "center", justifyContent: "center", gap: 2 },
  dot: { width: 5, height: 5, borderRadius: 999 },
  legend: { flexDirection: "row", flexWrap: "wrap", columnGap: 12, rowGap: 6 },
  swatch: { width: 10, height: 10, borderRadius: 3, borderWidth: 2 },
  tag: { paddingHorizontal: 10, paddingVertical: 3, borderRadius: radius.chip },
  item: { flexDirection: "row", gap: 10, paddingVertical: 9, borderTopWidth: 1, alignItems: "center" },
  coachNote: { padding: 12, borderRadius: radius.input },
});
