/**
 * MobileTabBar (5 member tabs) and MobileTrainerTabBar (3 trainer tabs, with a count badge).
 * Presentational: the router layout passes the active key and the press handler.
 */
import type { Messages } from "@forma/shared/i18n";
import { Pressable, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useTheme } from "../theme";
import { Icon, type IconName } from "./Icon";
import { Text } from "./Text";

export interface TabItem {
  key: string;
  label: string;
  icon: IconName;
  badge?: number;
}

export const memberTabs = (t: Messages): TabItem[] => [
  { key: "index", label: t.nav.today, icon: "home" },
  { key: "program", label: t.nav.program, icon: "program" },
  { key: "coach", label: t.nav.coach, icon: "chat" },
  { key: "explore", label: t.nav.explore, icon: "map" },
  { key: "live", label: t.nav.live, icon: "live" },
];

export const trainerTabs = (t: Messages): TabItem[] => [
  { key: "index", label: t.nav.today, icon: "home" },
  { key: "requests", label: t.mobile.requests, icon: "requests" },
  { key: "portfolio", label: t.mobile.portfolio, icon: "profile" },
];

export function TabBar({
  items,
  active,
  onPress,
  label,
}: {
  items: TabItem[];
  active: string;
  onPress: (key: string) => void;
  label: string;
}) {
  const { c } = useTheme();
  const insets = useSafeAreaInsets();
  return (
    <View
      accessibilityRole="tablist"
      accessibilityLabel={label}
      style={[
        styles.bar,
        { backgroundColor: c.card, borderTopColor: c.line, paddingBottom: Math.max(insets.bottom, 14) },
      ]}
    >
      {items.map((item) => {
        const on = item.key === active;
        const fg = on ? c.brandText : c.textSecondary;
        const badge = item.badge ? (item.badge > 99 ? "99+" : String(item.badge)) : null;
        return (
          <Pressable
            key={item.key}
            testID={`tab-${item.key}`}
            onPress={() => onPress(item.key)}
            accessibilityRole="tab"
            accessibilityLabel={badge ? `${item.label}, ${badge}` : item.label}
            accessibilityState={{ selected: on }}
            style={styles.tab}
          >
            <Icon name={item.icon} color={fg} />
            <Text variant="small" color={fg} style={on ? styles.on : null} numberOfLines={1}>
              {item.label}
            </Text>
            {badge ? (
              <View style={[styles.badge, { backgroundColor: c.brand }]}>
                <Text variant="small" color={c.onInverse} style={styles.on}>
                  {badge}
                </Text>
              </View>
            ) : null}
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  bar: { flexDirection: "row", paddingTop: 8, paddingHorizontal: 8, borderTopWidth: 1 },
  tab: { flex: 1, minHeight: 48, alignItems: "center", justifyContent: "center", gap: 3 },
  on: { fontFamily: "Inter_600SemiBold" },
  badge: {
    position: "absolute",
    top: 0,
    left: "56%",
    minWidth: 18,
    height: 18,
    paddingHorizontal: 5,
    borderRadius: 999,
    alignItems: "center",
    justifyContent: "center",
  },
});
