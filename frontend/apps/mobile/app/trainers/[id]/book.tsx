import { unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { Pressable, StyleSheet, View } from "react-native";

import { Button } from "../../../src/components/Button";
import { Field } from "../../../src/components/Field";
import { Checkbox, Notice, Segmented } from "../../../src/components/Form";
import { Page } from "../../../src/components/Page";
import { RequireAccount } from "../../../src/components/RequireAccount";
import { StateScreen } from "../../../src/components/StateScreen";
import { Card, Chip } from "../../../src/components/Surface";
import { Text } from "../../../src/components/Text";
import { api } from "../../../src/lib/api";
import { useT } from "../../../src/lib/auth";
import { dayKey, useLessonTime } from "../../../src/lib/lesson";
import { radius, useTheme } from "../../../src/theme";

type Mode = "online" | "in_person";

/** MobileBook: a request the trainer confirms; payment follows from "My bookings". */
function Book() {
  const t = useT();
  const router = useRouter();
  const qc = useQueryClient();
  const time = useLessonTime();
  const { c } = useTheme();
  const { id } = useLocalSearchParams<{ id: string }>();
  const profile = useQuery({
    queryKey: ["trainer", id],
    queryFn: () => unwrap(api.GET("/api/v1/trainers/{trainer_id}", { params: { path: { trainer_id: id } } })),
  });
  const slots = useQuery({
    queryKey: ["slots", id],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/trainers/{trainer_id}/slots", {
          params: { path: { trainer_id: id }, query: { days: 14 } },
        }),
      ),
  });
  const [mode, setMode] = useState<Mode | null>(null);
  const [gym, setGym] = useState<string | null>(null);
  const [day, setDay] = useState<string | null>(null);
  const [slot, setSlot] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [share, setShare] = useState(false);
  const [agree, setAgree] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  const p = profile.data;
  const s = slots.data;
  if (!p || !s)
    return (
      <Page title={t.booking.bookTitle}>
        <StateScreen
          kind={profile.isError || slots.isError ? "error" : "loading"}
          onAction={() => void Promise.all([profile.refetch(), slots.refetch()])}
        />
      </Page>
    );
  const modes = Object.keys(s.modes) as Mode[];
  const m = mode ?? modes[0] ?? null;
  const days = [...new Set(s.slots.map((x) => dayKey(x.starts_at)))];
  const d = day ?? days[0] ?? null;
  const daySlots = s.slots.filter((x) => dayKey(x.starts_at) === d);
  const g = gym ?? s.gyms[0]?.gym_id ?? null;
  const price = m ? s.modes[m] : undefined;
  const ready = !!m && !!slot && agree && (m === "online" || !!g);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await unwrap(
        api.POST("/api/v1/bookings", {
          body: {
            trainer_id: p.user_id,
            starts_at: slot!,
            mode: m!,
            gym_id: m === "in_person" ? g : null,
            note: note.trim() || null,
            share_program: share,
            accept_policy: true,
          },
        }),
      );
      setDone(true);
      void qc.invalidateQueries({ queryKey: ["bookings"] });
    } catch (e) {
      // Usually the hour was taken meanwhile: show the reason and the current hours.
      setError(errorText(e, t.states.errorBody));
      setSlot(null);
      void slots.refetch();
    } finally {
      setBusy(false);
    }
  };

  if (done)
    return (
      <Page title={t.booking.requested}>
        <Card>
          <Text variant="h2">{t.booking.requested}</Text>
          <Text tone="body">{fill(t.booking.requestedBody, { name: p.display_name })}</Text>
          <Text variant="bodyStrong">
            {time.longDay(dayKey(slot!))}, {time.hhmm(slot!)} · {t.booking[`mode_${m!}`]} ·{" "}
            {fill(t.booking.price, { n: price ?? 0 })}
          </Text>
        </Card>
        <Button label={t.booking.myBookings} onPress={() => router.replace("/bookings")} />
      </Page>
    );

  return (
    <Page title={t.booking.bookTitle}>
      <Text tone="secondary">{fill(t.booking.bookLead, { name: p.display_name, min: s.minutes })}</Text>
      {modes.length > 1 ? (
        <Segmented
          label={t.booking.mode}
          value={m!}
          onChange={setMode}
          options={modes.map((x) => [x, t.booking[`mode_${x}`]] as [Mode, string])}
        />
      ) : null}
      {m ? (
        <Text variant="bodyStrong">
          {t.booking[`mode_${m}`]} · {fill(t.booking.price, { n: price ?? 0 })}
        </Text>
      ) : null}
      {m === "in_person" && s.gyms.length ? (
        <View style={styles.wrap} accessibilityLabel={t.booking.gym}>
          {s.gyms.map((x) => (
            <Chip key={x.gym_id} label={x.name} selected={g === x.gym_id} onPress={() => setGym(x.gym_id)} />
          ))}
        </View>
      ) : null}

      <Text variant="bodyStrong">{t.booking.date}</Text>
      <View style={styles.wrap}>
        {days.map((k) => (
          <Pressable
            key={k}
            onPress={() => {
              setDay(k);
              setSlot(null);
            }}
            accessibilityRole="button"
            accessibilityLabel={time.longDay(k)}
            accessibilityState={{ selected: d === k }}
            style={[
              styles.day,
              d === k
                ? { borderColor: c.brand, borderWidth: 2, backgroundColor: c.brandLight }
                : { borderColor: c.lineInput, borderWidth: 1, backgroundColor: c.card },
            ]}
          >
            <Text variant="small" tone="secondary">
              {time.weekday(k)}
            </Text>
            <Text variant="h3">{time.dayOfMonth(k)}</Text>
          </Pressable>
        ))}
      </View>

      <Text variant="bodyStrong">{t.booking.time}</Text>
      {!daySlots.length ? <Text tone="secondary">{t.booking.noSlots}</Text> : null}
      <View style={styles.wrap}>
        {daySlots.map((x) => {
          const on = slot === x.starts_at;
          return (
            <Pressable
              key={x.starts_at}
              onPress={() => setSlot(x.starts_at)}
              disabled={x.taken}
              accessibilityRole="button"
              accessibilityLabel={time.hhmm(x.starts_at)}
              accessibilityState={{ selected: on, disabled: x.taken }}
              style={[
                styles.hour,
                on
                  ? { backgroundColor: c.brand, borderColor: c.brand }
                  : { backgroundColor: c.card, borderColor: x.taken ? c.line : c.lineInput },
              ]}
            >
              <Text
                variant="bodyStrong"
                color={on ? c.onInverse : x.taken ? c.textSecondary : c.text}
                style={x.taken ? styles.taken : null}
              >
                {time.hhmm(x.starts_at)}
              </Text>
            </Pressable>
          );
        })}
      </View>
      <Text variant="small" tone="secondary">
        {t.booking.takenNote}
      </Text>

      <Field label={t.booking.note} value={note} onChangeText={setNote} maxLength={400} multiline />
      <Checkbox checked={share} onChange={setShare}>
        {t.booking.shareProgram}
      </Checkbox>
      <Card>
        <Text variant="bodyStrong">{t.booking.policyTitle}</Text>
        {[t.booking.policy1, t.booking.policy2, t.booking.policy3, t.booking.payNote].map((line) => (
          <Text key={line} variant="label" tone="body">
            {line}
          </Text>
        ))}
      </Card>
      <Checkbox checked={agree} onChange={setAgree}>
        {t.booking.acceptPolicy}
      </Checkbox>
      {error ? <Notice>{error}</Notice> : null}
      <Button label={t.booking.request} disabled={!ready} loading={busy} onPress={() => void submit()} />
    </Page>
  );
}

export default function BookScreen() {
  return (
    <RequireAccount>
      <Book />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  wrap: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  day: { width: 60, height: 60, borderRadius: radius.input, alignItems: "center", justifyContent: "center" },
  hour: {
    minWidth: 96,
    minHeight: 44,
    borderRadius: radius.input,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  taken: { textDecorationLine: "line-through" },
});
