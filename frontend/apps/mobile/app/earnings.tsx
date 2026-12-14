/** MobileTrainerEarnings: earnings by state, the payout account, commission. */
import { unwrap } from "@forma/shared/api";
import { lira } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../src/components/Button";
import { Page } from "../src/components/Page";
import { RequireAccount } from "../src/components/RequireAccount";
import { StateScreen } from "../src/components/StateScreen";
import { Card } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { api } from "../src/lib/api";
import { useLocale, useT } from "../src/lib/auth";
import { useTheme } from "../src/theme";
import { AccountForm } from "../src/trainer/AccountForm";

function Earnings() {
  const t = useT();
  const locale = useLocale();
  const router = useRouter();
  const { c } = useTheme();
  const q = useQuery({ queryKey: ["earnings"], queryFn: () => unwrap(api.GET("/api/v1/trainer/earnings")) });
  const [editing, setEditing] = useState(false);
  const e = q.data;
  if (!e)
    return (
      <Page title={t.income.title}>
        <StateScreen kind={q.isError ? "error" : "loading"} onAction={() => void q.refetch()} />
      </Page>
    );
  const stat = (label: string, value: number) => (
    <View>
      <Text variant="small" color="rgba(255,255,255,0.74)">
        {label}
      </Text>
      <Text variant="title" color="#FFFFFF">
        ₺{lira(value)}
      </Text>
    </View>
  );
  return (
    <Page title={t.income.title}>
      <Card tint={c.brandDark}>
        {stat(t.income.month, e.month_net)}
        {stat(t.income.pending, e.pending)}
        {stat(t.income.released, e.released)}
        <Text variant="small" color="rgba(255,255,255,0.74)">
          {fill(t.income.commission, { n: e.commission_pct })} · {t.income.pendingNote}
        </Text>
      </Card>
      {e.commission_pct > 8 ? (
        <Card>
          <Text>{t.income.proHint}</Text>
          <Button
            label={t.income.tryPro}
            variant="secondary"
            onPress={() => router.push({ pathname: "/premium", params: { audience: "trainer" } })}
          />
        </Card>
      ) : null}

      {!e.account || editing ? (
        <AccountForm onDone={() => setEditing(false)} />
      ) : (
        <Card>
          <Text variant="h3">{t.income.account}</Text>
          <Text>
            {e.account.legal_name} · {t.income[`kind_${e.account.kind as "personal"}`]}
          </Text>
          <Text variant="label">{e.account.iban_masked}</Text>
          <Text variant="small" tone="secondary">
            {t.income.secureNote}
          </Text>
          <Button label={t.income.change} variant="secondary" onPress={() => setEditing(true)} />
        </Card>
      )}

      <Card>
        <Text variant="h3">{t.income.ledger}</Text>
        {!e.items.length ? <Text tone="secondary">{t.income.ledgerEmpty}</Text> : null}
        {e.items.map((it) => (
          <View key={it.earning_id} style={[styles.row, { borderTopColor: c.line }]}>
            <View style={styles.fill}>
              <Text variant="bodyStrong">{t.income[`lesson_${it.purpose as "booking"}`]}</Text>
              <Text variant="small" tone="secondary">
                {new Date(it.lesson_at).toLocaleDateString(locale)} · {t.income.gross} ₺{lira(it.gross)} ·{" "}
                {t.income[`status_${it.status as "pending"}`]}
              </Text>
            </View>
            <Text variant="bodyStrong">₺{lira(it.net - it.reversed)}</Text>
          </View>
        ))}
      </Card>
    </Page>
  );
}

export default function EarningsScreen() {
  return (
    <RequireAccount>
      <Earnings />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  row: { flexDirection: "row", alignItems: "center", gap: 12, paddingTop: 10, borderTopWidth: 1 },
});
