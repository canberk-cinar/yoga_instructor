/** MobileTrainerAvailability: the weekly grid, one day at a time. */
import { unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Pressable, StyleSheet, View } from "react-native";

import { Button } from "../src/components/Button";
import { Notice, SwitchRow } from "../src/components/Form";
import { Page } from "../src/components/Page";
import { RequireAccount } from "../src/components/RequireAccount";
import { StateScreen } from "../src/components/StateScreen";
import { Card } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { api } from "../src/lib/api";
import { useT } from "../src/lib/auth";
import { radius, useTheme } from "../src/theme";

const DAYS = [0, 1, 2, 3, 4, 5, 6];
const HOURS = Array.from({ length: 15 }, (_, i) => (7 + i) * 60); // 07:00 … 21:00, as on the web
const key = (w: number, m: number) => `${w}-${m}`;
const clock = (m: number) =>
  `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;

function Availability() {
  const t = useT();
  const qc = useQueryClient();
  const { c } = useTheme();
  const saved = useQuery({
    queryKey: ["availability"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/availability")),
  });
  const [day, setDay] = useState(0);
  const [draft, setDraft] = useState<Set<string> | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!saved.data)
    return (
      <Page title={t.booking.availability}>
        <StateScreen kind={saved.isError ? "error" : "loading"} onAction={() => void saved.refetch()} />
      </Page>
    );
  const on = draft ?? new Set(saved.data.slots.map((s) => key(s.weekday, s.minute)));
  const names = t.training.weekdays.split("|");
  // Half hours set elsewhere stay visible, so saving never drops them silently.
  const hours = [...new Set([...HOURS, ...[...on].map((k) => Number(k.split("-")[1]))])].sort(
    (a, b) => a - b,
  );

  const change = (next: Set<string>) => {
    setDraft(next);
    setDone(false);
  };
  const flip = (k: string, open: boolean) => {
    const next = new Set(on);
    if (open) next.add(k);
    else next.delete(k);
    change(next);
  };
  const setAll = (open: boolean) => {
    const next = new Set(on);
    for (const m of hours)
      if (open) next.add(key(day, m));
      else next.delete(key(day, m));
    change(next);
  };
  const copyDay = () => {
    const next = new Set<string>();
    for (const m of hours) if (on.has(key(day, m))) for (const w of DAYS) next.add(key(w, m));
    change(next);
  };
  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const slots = [...on].map((k) => {
        const [weekday, minute] = k.split("-").map(Number);
        return { weekday: weekday!, minute: minute! };
      });
      const out = await unwrap(api.PUT("/api/v1/trainer/availability", { body: { slots } }));
      qc.setQueryData(["availability"], out);
      setDraft(null);
      setDone(true);
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Page title={t.booking.availability}>
      <Text variant="label" tone="secondary">
        {fill(t.mobile.openHours, { n: on.size })}
      </Text>
      <View style={styles.week}>
        {DAYS.map((w) => {
          const count = hours.filter((m) => on.has(key(w, m))).length;
          return (
            <Pressable
              key={w}
              onPress={() => setDay(w)}
              accessibilityRole="tab"
              accessibilityLabel={`${names[w]}, ${count} ${t.booking.open}`}
              accessibilityState={{ selected: day === w }}
              style={[
                styles.day,
                day === w
                  ? { borderColor: c.brand, borderWidth: 2, backgroundColor: c.brandLight }
                  : { borderColor: c.line, borderWidth: 1, backgroundColor: c.card },
              ]}
            >
              <Text variant="small" tone="secondary">
                {names[w]}
              </Text>
              <Text variant="bodyStrong" tone="brand">
                {count}
              </Text>
            </Pressable>
          );
        })}
      </View>
      <View style={styles.row}>
        <Button
          label={t.mobile.openAll}
          variant="secondary"
          onPress={() => setAll(true)}
          style={styles.fill}
        />
        <Button
          label={t.mobile.closeAll}
          variant="secondary"
          onPress={() => setAll(false)}
          style={styles.fill}
        />
      </View>
      <Card>
        {hours.map((m) => {
          const k = key(day, m);
          return (
            <SwitchRow
              key={k}
              label={clock(m)}
              a11yLabel={`${names[day]} ${clock(m)}`}
              meta={on.has(k) ? t.booking.open : t.booking.closed}
              value={on.has(k)}
              onChange={(v) => flip(k, v)}
            />
          );
        })}
      </Card>
      <Button label={t.mobile.copyDay} variant="secondary" onPress={copyDay} />
      {error ? <Notice>{error}</Notice> : null}
      {done ? <Notice tone="ok">{t.trainer.saved}</Notice> : null}
      <Button
        label={t.booking.saveAvailability}
        disabled={!draft}
        loading={busy}
        onPress={() => void save()}
      />
    </Page>
  );
}

export default function AvailabilityScreen() {
  return (
    <RequireAccount>
      <Availability />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  row: { flexDirection: "row", gap: 8 },
  week: { flexDirection: "row", gap: 4 },
  day: { flex: 1, minHeight: 56, borderRadius: radius.input, alignItems: "center", justifyContent: "center" },
});
