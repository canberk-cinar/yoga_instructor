import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery } from "@tanstack/react-query";
import { StyleSheet, View } from "react-native";

import { StateScreen } from "../components/StateScreen";
import { Card } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useT } from "../lib/auth";
import { useFormat } from "../lib/format";
import { useTheme } from "../theme";

/** Best set per exercise by estimated 1RM. */
export function Records() {
  const t = useT();
  const { c } = useTheme();
  const { num, day } = useFormat();
  const records = useQuery({
    queryKey: ["records"],
    queryFn: () => unwrap(api.GET("/api/v1/progress/records")),
  });
  if (records.isPending) return <StateScreen kind="loading" compact />;
  if (records.isError) return <StateScreen kind="error" compact onAction={() => void records.refetch()} />;
  return (
    <Card>
      <Text variant="h3">{t.progress.records}</Text>
      <Text variant="small" tone="secondary">
        {t.progress.recordsLead}
      </Text>
      {!records.data.length ? <Text>{t.progress.noRecords}</Text> : null}
      {records.data.map((r) => {
        const change = r.previous_e1rm
          ? fill(t.progress.improved, { kg: num(r.e1rm - r.previous_e1rm) })
          : t.progress.first;
        const best = `${num(r.load_kg)} kg × ${r.reps}`;
        const detail = `${day(r.on)} · ${fill(t.progress.e1rm, { kg: num(r.e1rm) })}`;
        return (
          <View
            key={r.exercise}
            accessible
            accessibilityLabel={`${r.name}, ${best}, ${change}, ${detail}`}
            style={[styles.row, { borderTopColor: c.line }]}
          >
            <View style={styles.fill}>
              <Text variant="bodyStrong">{r.name}</Text>
              <Text variant="small" tone="secondary">
                {detail}
              </Text>
            </View>
            <View style={styles.end}>
              <Text variant="bodyStrong">{best}</Text>
              <Text variant="small" tone={r.previous_e1rm ? "brand" : "secondary"}>
                {change}
              </Text>
            </View>
          </View>
        );
      })}
    </Card>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  end: { alignItems: "flex-end" },
  row: { flexDirection: "row", alignItems: "center", gap: 12, borderTopWidth: 1, paddingVertical: 10 },
});
