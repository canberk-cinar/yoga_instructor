import { messages } from "@forma/shared/i18n";
import { category, type CategoryName } from "@forma/shared/tokens";
import { useRouter } from "expo-router";
import { useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../src/components/Button";
import { Field } from "../src/components/Field";
import { StateScreen, type StateKind } from "../src/components/StateScreen";
import { Card, Chip, Header, Screen } from "../src/components/Surface";
import { memberTabs, TabBar, trainerTabs } from "../src/components/TabBar";
import { Text } from "../src/components/Text";
import { categoryColors, type ThemePreference, typeScale, type TypeVariant, useTheme } from "../src/theme";

const t = messages.tr;
const kinds: StateKind[] = ["loading", "error", "offline", "empty", "cancelled", "denied", "soon"];

/** Living style guide built from the real components (the mobile side of WebDesignSystem). */
export default function Design() {
  const router = useRouter();
  const { c, scheme, preference, setPreference } = useTheme();
  const [chip, setChip] = useState("yoga");
  const [tab, setTab] = useState("index");
  const [trainerTab, setTrainerTab] = useState("requests");
  return (
    <Screen padded={false} scroll={false}>
      <Header title={t.mobile.designSystem} onBack={() => router.back()} backLabel={t.mobile.back} />
      <Screen edges={["bottom"]}>
        <Text variant="h2">Tema</Text>
        <View style={styles.wrap}>
          {(["system", "light", "dark"] as ThemePreference[]).map((p) => (
            <Chip key={p} label={p} selected={preference === p} onPress={() => setPreference(p)} />
          ))}
        </View>
        <Text tone="secondary">Etkin şema: {scheme}</Text>

        <Text variant="h2">Yazı</Text>
        {(Object.keys(typeScale) as TypeVariant[]).map((v) => (
          <Text key={v} variant={v}>
            {v} · {typeScale[v][0]}
          </Text>
        ))}

        <Text variant="h2">Renk</Text>
        <View style={styles.wrap}>
          {(
            [
              "page",
              "card",
              "text",
              "brand",
              "brandLight",
              "brandDark",
              "lime",
              "warningBg",
              "negativeBg",
            ] as const
          ).map((k) => (
            <View key={k} style={styles.swatch}>
              <View style={[styles.dot, { backgroundColor: c[k], borderColor: c.line }]} />
              <Text variant="small" tone="secondary">
                {k}
              </Text>
            </View>
          ))}
        </View>
        <View style={styles.wrap}>
          {(Object.keys(category) as CategoryName[]).map((k) => {
            const cc = categoryColors(k, scheme);
            return (
              <View key={k} style={[styles.cat, { backgroundColor: cc.bg }]}>
                <Text variant="small" color={cc.text}>
                  {category[k].label}
                </Text>
              </View>
            );
          })}
        </View>

        <Text variant="h2">Düğmeler</Text>
        <Button label="Birincil" />
        <Button label="İkincil" variant="secondary" />
        <Button label="Sade" variant="ghost" />
        <Button label="Yükleniyor" loading />
        <Button label="Kapalı" disabled />
        <View style={[styles.limeBox, { backgroundColor: c.brandDark }]}>
          <Button label="Antrenmanı başlat" variant="lime" size="lg" icon="arrow" />
        </View>

        <Text variant="h2">Seçim ve alan</Text>
        <View style={styles.wrap}>
          {["yoga", "pilates", "kuvvet"].map((k) => (
            <Chip key={k} label={k} selected={chip === k} onPress={() => setChip(k)} />
          ))}
        </View>
        <Field label={t.auth.email} placeholder="ad@ornek.com" />
        <Field label={t.auth.password} secureTextEntry error={t.mobile.loginFailed} />
        <Field label="Kapalı alan" editable={false} value="Değiştirilemez" />

        <Text variant="h2">Kart</Text>
        <Card>
          <Text variant="h3">İlerleme ve rekorlar</Text>
          <Text tone="secondary">Bu hafta +%11 hacim · 1 yeni PR</Text>
        </Card>

        <Text variant="h2">Alt menüler</Text>
        <TabBar items={memberTabs(t)} active={tab} onPress={setTab} label={t.mobile.tabs} />
        <TabBar
          items={trainerTabs(t).map((x) => (x.key === "requests" ? { ...x, badge: 3 } : x))}
          active={trainerTab}
          onPress={setTrainerTab}
          label={t.mobile.trainerTabs}
        />

        <Text variant="h2">{t.mobile.stateScreens}</Text>
        {kinds.map((k) => (
          <StateScreen key={k} kind={k} compact onAction={() => undefined} />
        ))}
      </Screen>
    </Screen>
  );
}

const styles = StyleSheet.create({
  wrap: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  swatch: { alignItems: "center", gap: 4, width: 64 },
  dot: { width: 40, height: 40, borderRadius: 12, borderWidth: 1 },
  cat: { paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999 },
  limeBox: { padding: 16, borderRadius: 26 },
});
