import { Pressable, StyleSheet, View } from "react-native";

import { radius, useTheme } from "../theme";
import { Icon } from "./Icon";
import { Text } from "./Text";

export interface MenuItem {
  label: string;
  onPress: () => void;
  hint?: string;
  /** A coloured letter badge (settings sections), as in SettingsPanel. */
  badge?: { letter: string; bg: string; fg: string };
}

/** A white card of tappable rows with chevrons (MobileProfile, settings index). */
export function MenuList({ items }: { items: MenuItem[] }) {
  const { c } = useTheme();
  return (
    <View style={[styles.card, { backgroundColor: c.card, borderColor: c.line }]}>
      {items.map((item, i) => (
        <Pressable
          key={item.label}
          onPress={item.onPress}
          accessibilityRole="button"
          accessibilityHint={item.hint}
          style={({ pressed }) => [
            styles.row,
            i > 0 ? { borderTopWidth: 1, borderTopColor: c.line } : null,
            pressed ? { backgroundColor: c.subtle } : null,
          ]}
        >
          {item.badge ? (
            <View style={[styles.badge, { backgroundColor: item.badge.bg }]}>
              <Text variant="label" color={item.badge.fg} style={styles.strong}>
                {item.badge.letter}
              </Text>
            </View>
          ) : null}
          <Text style={styles.fill}>{item.label}</Text>
          <Icon name="chevron" size={20} color={c.textSecondary} strokeWidth={2} />
        </Pressable>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { borderRadius: radius.inner, borderWidth: 1, overflow: "hidden" },
  row: { flexDirection: "row", alignItems: "center", gap: 12, minHeight: 52, paddingHorizontal: 16 },
  badge: { width: 30, height: 30, borderRadius: 9, alignItems: "center", justifyContent: "center" },
  strong: { fontFamily: "Inter_600SemiBold" },
  fill: { flex: 1 },
});
