import { unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { type ReactNode, useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../src/components/Button";
import { Notice } from "../src/components/Form";
import { LockedFeature, useFeature } from "../src/components/LockedFeature";
import { RequireAccount } from "../src/components/RequireAccount";
import { StateScreen } from "../src/components/StateScreen";
import { Card, Chip, Header, Screen } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { api } from "../src/lib/api";
import { useAuth, useT } from "../src/lib/auth";
import { useCatalog } from "../src/lib/catalog";

/** MobileEquipment (EquipmentPicker) and, on the Free plan, MobileLockedEquipment. */
function Equipment() {
  const t = useT();
  const router = useRouter();
  const qc = useQueryClient();
  const { me, setMe } = useAuth();
  const catalog = useCatalog();
  const allowed = useFeature("equipment_program");
  const [sel, setSel] = useState<Record<string, string | null>>(() => ({ ...(me?.profile.equipment ?? {}) }));
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ tone: "ok" | "warning"; text: string } | null>(null);

  const frame = (title: string, body: ReactNode) => (
    <Screen padded={false} scroll={false}>
      <Header title={title} onBack={() => router.back()} backLabel={t.mobile.back} />
      <Screen edges={["bottom"]}>{body}</Screen>
    </Screen>
  );

  if (!allowed)
    return frame(
      t.training.equipTitle,
      <LockedFeature
        title={t.premium.lockedEquipTitle}
        body={t.premium.lockedEquipBody}
        perks={t.premium.lockedEquipPerks.split("|")}
      />,
    );
  if (catalog.isPending) return frame(t.training.equipTitle, <StateScreen kind="loading" compact />);
  if (catalog.isError)
    return frame(
      t.training.equipTitle,
      <StateScreen kind="error" compact onAction={() => void catalog.refetch()} />,
    );
  const c = catalog.data;
  const sports = me?.profile.sports ?? [];

  const save = async () => {
    setBusy(true);
    setMsg(null);
    try {
      setMe(await unwrap(api.PATCH("/api/v1/me/profile", { body: { equipment: sel } })));
      qc.setQueryData(["program"], await unwrap(api.POST("/api/v1/program", {})));
      await qc.invalidateQueries({ queryKey: ["today"] });
      setMsg({ tone: "ok", text: t.training.equipSaved });
    } catch (e) {
      setMsg({ tone: "warning", text: errorText(e, t.states.errorBody) });
    } finally {
      setBusy(false);
    }
  };

  return frame(
    t.training.equipTitle,
    <>
      <Text tone="secondary">{t.training.equipLead}</Text>
      {!sports.length ? (
        <StateScreen kind="empty" compact title={t.training.equipTitle} body={t.training.noSports} />
      ) : null}
      {sports.map((sp) => (
        <Card key={sp}>
          <Text variant="h3">{c.sports[sp]?.tr}</Text>
          {(c.sports[sp]?.groups ?? []).map((g) => (
            <View key={g.tr} style={styles.group}>
              <Text variant="label" tone="secondary">
                {g.tr}
              </Text>
              <View style={styles.chips}>
                {g.items.map((item) => {
                  const on = item in sel;
                  return (
                    <Chip
                      key={item}
                      label={c.equipment[item]?.tr ?? item}
                      selected={on}
                      onPress={() => {
                        const next = { ...sel };
                        if (on) delete next[item];
                        else next[item] = null;
                        setSel(next);
                      }}
                    />
                  );
                })}
              </View>
              {g.items
                .filter((item) => item in sel && c.equipment[item]?.details)
                .map((item) => (
                  <View key={item} style={styles.details}>
                    <Text variant="small" tone="secondary">
                      {c.equipment[item]!.tr}
                    </Text>
                    <View style={styles.chips}>
                      {c.equipment[item]!.details!.map((d) => (
                        <Chip
                          key={d}
                          label={d}
                          selected={sel[item] === d}
                          onPress={() => setSel({ ...sel, [item]: sel[item] === d ? null : d })}
                        />
                      ))}
                    </View>
                  </View>
                ))}
            </View>
          ))}
        </Card>
      ))}
      {msg ? <Notice tone={msg.tone}>{msg.text}</Notice> : null}
      <Button
        label={t.training.saveEquipment}
        size="lg"
        loading={busy}
        disabled={!sports.length}
        onPress={() => void save()}
      />
    </>,
  );
}

export default function EquipmentScreen() {
  return (
    <RequireAccount>
      <Equipment />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  group: { gap: 8 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  details: { gap: 6, paddingLeft: 8 },
});
