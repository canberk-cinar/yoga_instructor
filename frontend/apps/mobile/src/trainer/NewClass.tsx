/** The form for a new group class. Date and time are Istanbul wall time. */
import { unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ScrollView, StyleSheet, View } from "react-native";

import { Button } from "../components/Button";
import { Field } from "../components/Field";
import { Notice, Segmented, Stepper } from "../components/Form";
import { Card, Chip } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useT } from "../lib/auth";
import { useCatalog } from "../lib/catalog";
import { dayKey, useLessonTime } from "../lib/lesson";

type Level = "all" | "beginner" | "intermediate" | "advanced";
const LEVELS: Level[] = ["all", "beginner", "intermediate", "advanced"];
const TIMES = Array.from({ length: 29 }, (_, i) => {
  const minutes = 7 * 60 + i * 30; // 07:00 … 21:00
  return `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${minutes % 60 ? "30" : "00"}`;
});
/** Istanbul has no summer time: its wall clock is always UTC+3. */
export const istanbul = (day: string, time: string) => new Date(`${day}T${time}:00+03:00`);

const EMPTY = {
  title: "",
  branch: "",
  level: "all" as Level,
  mode: "online" as "online" | "in_person",
  gym: "",
  inDays: 1,
  time: "",
  minutes: 60,
  capacity: 8,
  min: 3,
  price: "250",
  description: "",
  lesson: "",
};

export function NewClass() {
  const t = useT();
  const qc = useQueryClient();
  const catalog = useCatalog();
  const time = useLessonTime();
  const profile = useQuery({
    queryKey: ["my-trainer-profile"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/profile")),
  });
  const lessons = useQuery({
    queryKey: ["my-lessons"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/lessons")),
  });
  const [f, setF] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [now] = useState(() => Date.now());
  const set = (patch: Partial<typeof EMPTY>) => {
    setF({ ...f, ...patch });
    setDone(false);
  };
  const gyms = profile.data?.gyms ?? [];
  const day = dayKey(new Date(now + f.inDays * 86_400_000).toISOString());
  const price = Number(f.price || 0);
  const ok =
    f.title.trim().length >= 3 &&
    !!f.branch &&
    !!f.time &&
    f.min <= f.capacity &&
    price <= 20000 &&
    (f.mode === "online" || !!f.gym);

  const create = async () => {
    setBusy(true);
    setError(null);
    try {
      await unwrap(
        api.POST("/api/v1/trainer/classes", {
          body: {
            title: f.title.trim(),
            branch: f.branch,
            level: f.level,
            description: f.description.trim(),
            mode: f.mode,
            gym_id: f.mode === "in_person" ? f.gym : null,
            starts_at: istanbul(day, f.time).toISOString(),
            minutes: f.minutes,
            capacity: f.capacity,
            min_participants: f.min,
            price,
            lesson_id: f.lesson || null,
          },
        }),
      );
      setF({ ...f, title: "", time: "", description: "" });
      setDone(true);
      await qc.invalidateQueries({ queryKey: ["trainer-classes"] });
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  };

  const chips = (label: string, items: Array<[string, string]>, value: string, pick: (v: string) => void) => (
    <>
      <Text variant="bodyStrong">{label}</Text>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips}>
        {items.map(([key, text]) => (
          <Chip key={key} label={text} selected={value === key} onPress={() => pick(key)} />
        ))}
      </ScrollView>
    </>
  );
  const number = (
    label: string,
    value: number,
    min: number,
    max: number,
    step: number,
    key: "minutes" | "capacity" | "min",
  ) => (
    <View style={styles.number}>
      <Text variant="bodyStrong" style={styles.fill}>
        {label}
      </Text>
      <Stepper
        label={label}
        value={value}
        min={min}
        max={max}
        step={step}
        onChange={(v) => set({ [key]: v })}
      />
    </View>
  );

  return (
    <Card>
      <Text variant="h3">{t.live.newClass}</Text>
      {lessons.data?.length
        ? chips(
            t.live.lessonPlan,
            lessons.data.map((l) => [l.lesson_id, l.title]),
            f.lesson,
            (v) => set({ lesson: v === f.lesson ? "" : v }),
          )
        : null}
      <Field
        label={t.live.classTitle}
        value={f.title}
        onChangeText={(v) => set({ title: v })}
        maxLength={80}
      />
      {chips(t.live.branch, catalog.data?.branches.map((b) => [b.slug, b.tr]) ?? [], f.branch, (v) =>
        set({ branch: v }),
      )}
      {chips(
        t.live.level,
        LEVELS.map((l) => [l, t.live[`level_${l}`]]),
        f.level,
        (v) => set({ level: v as Level }),
      )}
      <Text variant="bodyStrong">{t.live.startsAt}</Text>
      <Text>{time.longDay(day)}</Text>
      <View style={styles.number}>
        <Button
          label={t.mobile.previousDay}
          variant="secondary"
          disabled={f.inDays <= 0}
          onPress={() => set({ inDays: f.inDays - 1 })}
          style={styles.fill}
        />
        <Button
          label={t.mobile.nextDay}
          variant="secondary"
          disabled={f.inDays >= 60}
          onPress={() => set({ inDays: f.inDays + 1 })}
          style={styles.fill}
        />
      </View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips}>
        {TIMES.map((x) => (
          <Chip key={x} label={x} selected={f.time === x} onPress={() => set({ time: x })} />
        ))}
      </ScrollView>
      <Segmented
        label={t.live.mode}
        value={f.mode}
        onChange={(v) => set({ mode: v })}
        options={[
          ["online", t.booking.mode_online],
          ["in_person", t.booking.mode_in_person],
        ]}
      />
      {f.mode === "in_person" ? (
        gyms.length ? (
          chips(
            t.live.gym,
            gyms.map((g) => [g.gym_id, g.name]),
            f.gym,
            (v) => set({ gym: v }),
          )
        ) : (
          <Notice>{t.live.noGyms}</Notice>
        )
      ) : null}
      {number(t.live.minutes, f.minutes, 20, 120, 5, "minutes")}
      {number(t.live.capacity, f.capacity, 2, 50, 1, "capacity")}
      {number(t.live.minParticipants, f.min, 1, 50, 1, "min")}
      <Field
        label={t.live.price}
        value={f.price}
        onChangeText={(v) => set({ price: v.replace(/\D/g, "") })}
        keyboardType="number-pad"
        maxLength={5}
      />
      <Text variant="small" tone="secondary">
        {t.live.minWarning}
      </Text>
      <Field
        label={t.live.description}
        value={f.description}
        onChangeText={(v) => set({ description: v })}
        maxLength={600}
        multiline
      />
      {error ? <Notice>{error}</Notice> : null}
      {done ? <Notice tone="ok">{t.live.created}</Notice> : null}
      <Button label={t.live.create} disabled={!ok} loading={busy} onPress={() => void create()} />
    </Card>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  chips: { gap: 8 },
  number: { flexDirection: "row", alignItems: "center", gap: 12 },
});
