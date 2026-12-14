import { unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../components/Button";
import { LineChart } from "../components/Charts";
import { Field } from "../components/Field";
import { Notice } from "../components/Form";
import { StateScreen } from "../components/StateScreen";
import { Card, Chip } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useT } from "../lib/auth";
import { confirm } from "../lib/confirm";
import { localDay, useFormat } from "../lib/format";
import { useTheme } from "../theme";

const KINDS = ["weight", "waist", "hip", "chest", "arm", "thigh"] as const;
type Kind = (typeof KINDS)[number];

/** Weight with its chart, the other measurements and today's entry. */
export function Body() {
  const t = useT();
  const { c } = useTheme();
  const qc = useQueryClient();
  const { num, signed, day } = useFormat();
  const metrics = useQuery({ queryKey: ["body"], queryFn: () => unwrap(api.GET("/api/v1/progress/body")) });
  const [kind, setKind] = useState<Kind>("weight");
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ tone: "ok" | "warning"; text: string } | null>(null);
  const names = t.progress.kinds.split("|");
  const name = (k: Kind) => names[KINDS.indexOf(k)]!;
  const unit = (k: Kind) => (k === "weight" ? t.progress.unitKg : t.progress.unitCm);

  const fail = (e: unknown) => setMsg({ tone: "warning", text: errorText(e, t.states.errorBody) });

  const add = async () => {
    const v = Number(value.trim().replace(",", "."));
    if (!(v > 0 && v < 400)) return setMsg({ tone: "warning", text: t.progress.invalidValue });
    setBusy(true);
    setMsg(null);
    try {
      await unwrap(api.POST("/api/v1/progress/body", { body: { kind, value: v, measured_on: localDay() } }));
      setValue("");
      setMsg({ tone: "ok", text: `${t.progress.saved}: ${name(kind)} ${num(v)} ${unit(kind)}` });
      await qc.invalidateQueries({ queryKey: ["body"] });
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const remove = async (id: string, label: string) => {
    if (!(await confirm(fill(t.mobile.deleteEntry, { what: label }), t.progress.remove, t.settings.cancel)))
      return;
    try {
      await unwrap(api.DELETE("/api/v1/progress/body/{metric_id}", { params: { path: { metric_id: id } } }));
      await qc.invalidateQueries({ queryKey: ["body"] });
    } catch (e) {
      fail(e);
    }
  };

  if (metrics.isPending) return <StateScreen kind="loading" compact />;
  if (metrics.isError) return <StateScreen kind="error" compact onAction={() => void metrics.refetch()} />;
  const by = (k: Kind) => metrics.data.filter((m) => m.kind === k); // oldest first
  const weight = by("weight");

  return (
    <>
      <Card>
        <View style={styles.between}>
          <View style={styles.fill}>
            <Text variant="h3">{t.progress.weight}</Text>
            {weight.length > 1 ? (
              <Text variant="small" tone="secondary">
                {fill(t.progress.since, {
                  delta: `${signed(weight.at(-1)!.value - weight[0]!.value)} kg`,
                })}
              </Text>
            ) : null}
          </View>
          {weight.length ? <Text variant="h2">{`${num(weight.at(-1)!.value)} kg`}</Text> : null}
        </View>
        {weight.length ? (
          <>
            <LineChart
              title={t.progress.weight}
              points={weight.map((m) => ({
                label: day(m.measured_on),
                value: m.value,
                short: num(m.value),
                display: `${num(m.value)} kg`,
              }))}
            />
            <View style={styles.between}>
              <Text variant="small" tone="secondary">
                {day(weight[0]!.measured_on)}
              </Text>
              <Text variant="small" tone="secondary">
                {day(weight.at(-1)!.measured_on)}
              </Text>
            </View>
            <Button
              label={t.mobile.deleteLast}
              variant="ghost"
              onPress={() => {
                const last = weight.at(-1)!;
                void remove(last.metric_id, `${t.progress.weight} ${day(last.measured_on)}`);
              }}
            />
          </>
        ) : (
          <Text tone="secondary">{t.progress.noWeight}</Text>
        )}
      </Card>

      <Card>
        <Text variant="h3">{t.mobile.addToday}</Text>
        <View style={styles.chips}>
          {KINDS.map((k) => (
            <Chip key={k} label={name(k)} selected={k === kind} onPress={() => setKind(k)} />
          ))}
        </View>
        <Field
          label={`${name(kind)} (${unit(kind)})`}
          value={value}
          onChangeText={(v) => {
            setValue(v);
            setMsg(null);
          }}
          keyboardType="decimal-pad"
          inputMode="decimal"
        />
        {msg ? <Notice tone={msg.tone}>{msg.text}</Notice> : null}
        <Button label={t.progress.add} loading={busy} disabled={!value.trim()} onPress={() => void add()} />
      </Card>

      <Card>
        <Text variant="h3">{t.progress.measurements}</Text>
        {KINDS.slice(1).map((k) => {
          const rows = by(k);
          const last = rows.at(-1);
          return (
            <View key={k} style={[styles.row, { borderTopColor: c.line }]}>
              <Text style={styles.fill}>{name(k)}</Text>
              <Text variant="bodyStrong">{last ? `${num(last.value)} cm` : "—"}</Text>
              <Text variant="small" tone="secondary" style={styles.delta}>
                {rows.length > 1 ? `${signed(last!.value - rows[0]!.value)} cm` : ""}
              </Text>
              {last ? (
                <Button
                  label={t.progress.remove}
                  variant="ghost"
                  accessibilityHint={`${name(k)} ${day(last.measured_on)}`}
                  onPress={() => void remove(last.metric_id, `${name(k)} ${day(last.measured_on)}`)}
                  style={styles.remove}
                />
              ) : (
                <View style={styles.remove} />
              )}
            </View>
          );
        })}
      </Card>
    </>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  between: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  row: { flexDirection: "row", alignItems: "center", gap: 8, borderTopWidth: 1, minHeight: 50 },
  delta: { minWidth: 58, textAlign: "right" },
  remove: { minWidth: 56, paddingHorizontal: 6 },
});
