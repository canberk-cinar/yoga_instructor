import { useRouter } from "expo-router";
import { StyleSheet, View } from "react-native";

import { useAuth, useT } from "../lib/auth";
import { radius, useTheme } from "../theme";
import { Button } from "./Button";
import { Icon } from "./Icon";
import { Text } from "./Text";

/** True when the member plan includes `feature` (plan features come with /me). */
export function useFeature(feature: string): boolean {
  const { me } = useAuth();
  return !!me?.plan.features.includes(feature);
}

/** Design: LockedFeature, shown instead of a Premium screen on the Free plan. */
export function LockedFeature({ title, body, perks }: { title: string; body: string; perks: string[] }) {
  const t = useT();
  const { c } = useTheme();
  const router = useRouter();
  const premium = () => router.push({ pathname: "/soon", params: { title: t.nav.premium } });
  return (
    <View style={[styles.card, { backgroundColor: c.card, borderColor: c.line }]}>
      <View style={[styles.hero, { backgroundColor: c.brandDark }]}>
        <View style={styles.row}>
          <View style={styles.lock}>
            <Icon name="lock" color={c.lime} strokeWidth={2} />
          </View>
          <View style={[styles.chip, { backgroundColor: c.lime }]}>
            <Text variant="small" color={c.onLime}>
              {t.premium.lockedChip}
            </Text>
          </View>
        </View>
        <Text variant="title" color="#FFFFFF">
          {title}
        </Text>
        <Text color="rgba(255,255,255,0.8)">{body}</Text>
      </View>
      <View style={styles.body}>
        {perks.map((p) => (
          <View key={p} style={styles.perk}>
            <View style={[styles.tick, { backgroundColor: c.brandLight }]}>
              <Icon name="check" size={12} color={c.brandOnLight} strokeWidth={3} />
            </View>
            <Text variant="label" style={styles.fill}>
              {p}
            </Text>
          </View>
        ))}
        <Button label={t.premium.tryFree} size="lg" onPress={premium} />
        <View style={styles.links}>
          <Button label={t.premium.compare} variant="ghost" onPress={premium} />
          <Button label={t.premium.notNow} variant="ghost" onPress={() => router.back()} />
        </View>
        <Text variant="small" tone="secondary" style={styles.center}>
          {t.premium.lockedNote}
        </Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { borderRadius: 26, borderWidth: 1, overflow: "hidden" },
  hero: { padding: 22, gap: 12 },
  row: { flexDirection: "row", alignItems: "center", gap: 10 },
  lock: {
    width: 44,
    height: 44,
    borderRadius: 14,
    backgroundColor: "rgba(255,255,255,0.12)",
    alignItems: "center",
    justifyContent: "center",
  },
  chip: { paddingHorizontal: 12, paddingVertical: 4, borderRadius: radius.chip },
  body: { padding: 22, gap: 12 },
  perk: { flexDirection: "row", gap: 10, alignItems: "flex-start" },
  tick: { width: 20, height: 20, borderRadius: 999, alignItems: "center", justifyContent: "center" },
  fill: { flex: 1 },
  links: { flexDirection: "row", justifyContent: "center", flexWrap: "wrap" },
  center: { textAlign: "center" },
});
