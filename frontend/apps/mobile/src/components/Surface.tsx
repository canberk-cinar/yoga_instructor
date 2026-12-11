/** Card, Chip and the screen frame: the plain building blocks every mobile screen uses. */
import type { ReactNode } from "react";
import { Pressable, ScrollView, type StyleProp, StyleSheet, View, type ViewStyle } from "react-native";
import { type Edge, SafeAreaView } from "react-native-safe-area-context";

import { minTouch, radius, useTheme } from "../theme";
import { Icon } from "./Icon";
import { Text } from "./Text";

export function Card({
  children,
  style,
  tint,
}: {
  children: ReactNode;
  style?: StyleProp<ViewStyle>;
  /** A category background instead of the white card (no border then). */
  tint?: string;
}) {
  const { c } = useTheme();
  return (
    <View
      style={[
        styles.card,
        tint ? { backgroundColor: tint } : { backgroundColor: c.card, borderColor: c.line, borderWidth: 1 },
        style,
      ]}
    >
      {children}
    </View>
  );
}

export function Chip({
  label,
  selected = false,
  onPress,
}: {
  label: string;
  selected?: boolean;
  onPress?: () => void;
}) {
  const { c } = useTheme();
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole={onPress ? "button" : "text"}
      accessibilityState={onPress ? { selected } : undefined}
      style={[
        styles.chip,
        selected
          ? { backgroundColor: c.brandLight, borderColor: c.brand }
          : { backgroundColor: c.card, borderColor: c.lineInput },
      ]}
    >
      <Text variant="label" color={selected ? c.brandOnLight : c.textBody}>
        {label}
      </Text>
    </Pressable>
  );
}

/** Safe-area frame with the page background; scrolls unless `scroll` is false. */
export function Screen({
  children,
  scroll = true,
  edges = ["top"],
  padded = true,
}: {
  children: ReactNode;
  scroll?: boolean;
  edges?: Edge[];
  padded?: boolean;
}) {
  const { c } = useTheme();
  const pad = padded ? styles.pad : null;
  return (
    <SafeAreaView edges={edges} style={[styles.fill, { backgroundColor: c.page }]}>
      {scroll ? (
        <ScrollView contentContainerStyle={[pad, styles.gap]} keyboardShouldPersistTaps="handled">
          {children}
        </ScrollView>
      ) : (
        <View style={[styles.fill, pad, styles.gap]}>{children}</View>
      )}
    </SafeAreaView>
  );
}

/** The 64 px white header of inner screens (MobileStates): back button and a title. */
export function Header({
  title,
  onBack,
  backLabel,
}: {
  title: string;
  onBack?: () => void;
  backLabel: string;
}) {
  const { c } = useTheme();
  return (
    <View style={[styles.header, { backgroundColor: c.card, borderBottomColor: c.line }]}>
      {onBack ? (
        <Pressable
          onPress={onBack}
          accessibilityRole="button"
          accessibilityLabel={backLabel}
          hitSlop={4}
          style={styles.back}
        >
          <Icon name="back" color={c.text} strokeWidth={2} />
        </Pressable>
      ) : null}
      <Text variant="h2" style={styles.fill}>
        {title}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  pad: { paddingHorizontal: 20, paddingTop: 20, paddingBottom: 32 },
  gap: { gap: 14 },
  card: { borderRadius: radius.card, padding: 16, gap: 8 },
  chip: {
    minHeight: minTouch,
    paddingHorizontal: 14,
    borderRadius: radius.chip,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
    alignSelf: "flex-start",
  },
  header: {
    height: 64,
    paddingHorizontal: 16,
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    borderBottomWidth: 1,
  },
  back: { width: 44, height: 44, marginLeft: -8, alignItems: "center", justifyContent: "center" },
});
