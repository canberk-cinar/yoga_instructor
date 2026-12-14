import { ActivityIndicator, Pressable, type StyleProp, StyleSheet, type ViewStyle } from "react-native";

import { type Palette, radius, useTheme } from "../theme";
import { Icon, type IconName } from "./Icon";
import { Text } from "./Text";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "lime";

const look: Record<
  ButtonVariant,
  { bg: keyof Palette | null; fg: keyof Palette; border: keyof Palette | null }
> = {
  primary: { bg: "brand", fg: "onInverse", border: null },
  secondary: { bg: "card", fg: "text", border: "lineInput" },
  ghost: { bg: null, fg: "brandText", border: null },
  // At most one per screen, and only on the dark hero (design rule).
  lime: { bg: "lime", fg: "onLime", border: null },
};

export interface ButtonProps {
  label: string;
  onPress?: () => void;
  variant?: ButtonVariant;
  size?: "md" | "lg";
  icon?: IconName;
  loading?: boolean;
  disabled?: boolean;
  style?: StyleProp<ViewStyle>;
  accessibilityHint?: string;
  /** Fuller name for screen readers when the same short label repeats on the screen. */
  a11yLabel?: string;
  testID?: string;
}

export function Button({
  label,
  onPress,
  variant = "primary",
  size = "md",
  icon,
  loading = false,
  disabled = false,
  style,
  accessibilityHint,
  a11yLabel,
  testID,
}: ButtonProps) {
  const { c } = useTheme();
  const l = look[variant];
  const off = disabled || loading;
  const fg = off && variant !== "ghost" ? c.textSecondary : c[l.fg];
  return (
    <Pressable
      testID={testID}
      onPress={onPress}
      disabled={off}
      accessibilityRole="button"
      accessibilityLabel={a11yLabel ?? label}
      accessibilityHint={accessibilityHint}
      accessibilityState={{ disabled: off, busy: loading }}
      style={({ pressed }) => [
        styles.base,
        { minHeight: size === "lg" ? 54 : 48, borderRadius: size === "lg" ? radius.inner : radius.input },
        l.bg ? { backgroundColor: off ? c.disabled : c[l.bg] } : null,
        l.border ? { borderWidth: 1, borderColor: c[l.border] } : null,
        pressed && !off ? styles.pressed : null,
        style,
      ]}
    >
      {loading ? <ActivityIndicator color={fg} /> : null}
      <Text variant={size === "lg" ? "h3" : "bodyStrong"} color={fg} style={styles.label}>
        {label}
      </Text>
      {icon && !loading ? <Icon name={icon} size={18} color={fg} strokeWidth={2.4} /> : null}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    paddingHorizontal: 18,
  },
  pressed: { opacity: 0.85 },
  label: { textAlign: "center", flexShrink: 1 },
});
