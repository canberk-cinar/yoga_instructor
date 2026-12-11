/**
 * Form controls of the mobile screens: Switch row, Checkbox, Choice card, Stepper, Segmented,
 * PasswordField (show / hide, strength meter) and Notice (inline alert / status box).
 * Every control has a label for screen readers and a touch target of at least 40 px.
 */
import { passwordStrength } from "@forma/shared/domain";
import { type ReactNode, useState } from "react";
import { Pressable, Switch as RNSwitch, StyleSheet, View } from "react-native";

import { useLocale, useT } from "../lib/auth";
import { category } from "@forma/shared/tokens";

import { minTouch, radius, useTheme } from "../theme";
import { Field, type FieldProps } from "./Field";
import { Icon } from "./Icon";
import { Text } from "./Text";

export function SwitchRow({
  label,
  hint,
  meta,
  value,
  onChange,
  disabled = false,
  a11yLabel,
}: {
  label: string;
  hint?: string;
  meta?: string;
  /** Fuller name for screen readers when the visible label is short ("Topic · Channel"). */
  a11yLabel?: string;
  value: boolean;
  onChange: (v: boolean) => void;
  disabled?: boolean;
}) {
  const { c } = useTheme();
  return (
    <View style={styles.row}>
      <View style={styles.rowText}>
        <Text variant="bodyStrong">{label}</Text>
        {hint ? (
          <Text variant="label" tone="body">
            {hint}
          </Text>
        ) : null}
        {meta ? (
          <Text variant="small" tone="secondary">
            {meta}
          </Text>
        ) : null}
      </View>
      <RNSwitch
        accessibilityLabel={a11yLabel ?? label}
        value={value}
        onValueChange={onChange}
        disabled={disabled}
        trackColor={{ false: c.lineInput, true: c.brand }}
        thumbColor="#FFFFFF"
        ios_backgroundColor={c.lineInput}
        // react-native-web reads the "on" thumb colour from its own prop
        {...({ activeThumbColor: "#FFFFFF" } as object)}
      />
    </View>
  );
}

export function Checkbox({
  checked,
  onChange,
  children,
  required = false,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  children: string;
  required?: boolean;
}) {
  const { c } = useTheme();
  const t = useT();
  return (
    <Pressable
      onPress={() => onChange(!checked)}
      accessibilityRole="checkbox"
      accessibilityState={{ checked }}
      accessibilityLabel={required ? `${children} (${t.auth.required})` : children}
      style={styles.check}
    >
      <View
        style={[
          styles.box,
          checked ? { backgroundColor: c.brand, borderColor: c.brand } : { borderColor: c.lineMuted },
        ]}
      >
        {checked ? <Icon name="check" size={16} color="#FFFFFF" strokeWidth={3} /> : null}
      </View>
      <Text variant="label" tone="body" style={styles.fill}>
        {children}
        {required ? <Text variant="label" tone="secondary">{` (${t.auth.required})`}</Text> : null}
      </Text>
    </Pressable>
  );
}

/** A selectable card (onboarding goal / level / place). */
export function Choice({
  title,
  hint,
  selected,
  onPress,
  disabled = false,
  multi = false,
}: {
  title: string;
  hint?: string;
  selected: boolean;
  onPress: () => void;
  disabled?: boolean;
  multi?: boolean;
}) {
  const { c } = useTheme();
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      accessibilityRole={multi ? "checkbox" : "radio"}
      accessibilityState={{ checked: selected, disabled }}
      accessibilityLabel={hint ? `${title}. ${hint}` : title}
      style={[
        styles.choice,
        selected
          ? { borderColor: c.brand, borderWidth: 2, backgroundColor: c.brandLight }
          : { borderColor: c.line, borderWidth: 1, backgroundColor: c.card },
        disabled ? styles.dim : null,
      ]}
    >
      <View style={styles.fill}>
        <Text variant="bodyStrong" color={selected ? c.brandOnLight : c.text}>
          {title}
        </Text>
        {hint ? (
          <Text variant="label" tone="secondary">
            {hint}
          </Text>
        ) : null}
      </View>
      <View
        style={[
          styles.ring,
          selected ? { backgroundColor: c.brand, borderColor: c.brand } : { borderColor: c.lineMuted },
        ]}
      >
        {selected ? <Icon name="check" size={14} color="#FFFFFF" strokeWidth={3} /> : null}
      </View>
    </Pressable>
  );
}

export function Stepper({
  label,
  value,
  min,
  max,
  step = 1,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  onChange: (v: number) => void;
}) {
  const { c } = useTheme();
  const t = useT();
  const locale = useLocale();
  const btn = (dir: -1 | 1) => {
    const next = value + dir * step;
    const off = next < min || next > max;
    return (
      <Pressable
        onPress={() => onChange(next)}
        disabled={off}
        accessibilityRole="button"
        accessibilityLabel={`${dir < 0 ? t.onboarding.decrease : t.onboarding.increase}: ${label}`}
        style={[
          styles.stepBtn,
          { borderColor: c.lineInput, backgroundColor: c.card },
          off ? styles.dim : null,
        ]}
      >
        <Text variant="h3">{dir < 0 ? "−" : "+"}</Text>
      </Pressable>
    );
  };
  return (
    <View
      style={styles.stepper}
      accessibilityRole="adjustable"
      accessibilityLabel={label}
      accessibilityValue={{ min, max, now: value }}
    >
      {btn(-1)}
      <Text variant="h2" style={styles.stepValue}>
        {value.toLocaleString(locale)}
      </Text>
      {btn(1)}
    </View>
  );
}

export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: Array<[T, string]>;
  onChange: (v: T) => void;
}) {
  const { c } = useTheme();
  return (
    <View
      accessibilityRole="radiogroup"
      accessibilityLabel={label}
      style={[styles.segmented, { backgroundColor: c.subtle }]}
    >
      {options.map(([k, text]) => {
        const on = k === value;
        return (
          <Pressable
            key={k}
            onPress={() => onChange(k)}
            accessibilityRole="radio"
            accessibilityState={{ checked: on }}
            style={[
              styles.segment,
              on ? { backgroundColor: c.card, borderColor: c.line, borderWidth: 1 } : null,
            ]}
          >
            <Text variant="label" color={on ? c.text : c.textSecondary} style={on ? styles.strong : null}>
              {text}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const STRENGTH = [null, category.strength.accent, "#C99A00", category.health.accent, null] as const;

export function PasswordField({ meter = false, ...rest }: FieldProps & { meter?: boolean }) {
  const { c } = useTheme();
  const t = useT();
  const [shown, setShown] = useState(false);
  const value = String(rest.value ?? "");
  const strength = passwordStrength(value);
  const levels = t.auth.strengthLevels.split("|");
  return (
    <View style={styles.gap6}>
      <View>
        <Field {...rest} secureTextEntry={!shown} autoCapitalize="none" autoCorrect={false} />
        <Pressable
          onPress={() => setShown(!shown)}
          accessibilityRole="button"
          accessibilityState={{ selected: shown }}
          accessibilityLabel={`${shown ? t.auth.hide : t.auth.show}: ${rest.label}`}
          style={styles.reveal}
        >
          <Text variant="label" tone="brand" style={styles.strong}>
            {shown ? t.auth.hide : t.auth.show}
          </Text>
        </Pressable>
      </View>
      {meter ? (
        <>
          <View style={styles.bars}>
            {[1, 2, 3, 4].map((i) => (
              <View
                key={i}
                style={[
                  styles.bar,
                  { backgroundColor: i <= strength ? (STRENGTH[strength] ?? c.brand) : c.line },
                ]}
              />
            ))}
          </View>
          <Text variant="small" tone="secondary" accessibilityLiveRegion="polite">
            {strength === 0 ? t.auth.strengthHint : `${t.auth.strength}: ${levels[strength - 1]}`}
          </Text>
        </>
      ) : null}
    </View>
  );
}

/** Inline message box: warning (orange, the design has no red), ok (green) or info. */
export function Notice({
  tone = "warning",
  children,
}: {
  tone?: "warning" | "ok" | "info";
  children: ReactNode;
}) {
  const { c } = useTheme();
  const bg = tone === "warning" ? c.warningBg : tone === "ok" ? c.brandLight : c.subtle;
  const fg = tone === "warning" ? c.warningText : tone === "ok" ? c.brandOnLight : c.textBody;
  return (
    <View
      accessibilityRole={tone === "warning" ? "alert" : "text"}
      accessibilityLiveRegion="polite"
      style={[styles.notice, { backgroundColor: bg }]}
    >
      <Text variant="label" color={fg}>
        {children}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  gap6: { gap: 6 },
  strong: { fontFamily: "Inter_600SemiBold" },
  dim: { opacity: 0.45 },
  row: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12 },
  rowText: { flex: 1, gap: 2 },
  check: { flexDirection: "row", alignItems: "flex-start", gap: 10, minHeight: minTouch, paddingVertical: 4 },
  box: {
    width: 22,
    height: 22,
    borderRadius: 6,
    borderWidth: 2,
    alignItems: "center",
    justifyContent: "center",
    marginTop: 1,
  },
  choice: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    padding: 14,
    borderRadius: radius.inner,
    minHeight: 56,
  },
  ring: {
    width: 22,
    height: 22,
    borderRadius: 999,
    borderWidth: 2,
    alignItems: "center",
    justifyContent: "center",
  },
  stepper: { flexDirection: "row", alignItems: "center", gap: 12 },
  stepBtn: {
    width: 44,
    height: 44,
    borderRadius: radius.input,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  stepValue: { minWidth: 36, textAlign: "center" },
  segmented: { flexDirection: "row", padding: 4, borderRadius: radius.input, gap: 4 },
  segment: {
    flex: 1,
    minHeight: minTouch,
    borderRadius: 9,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 8,
  },
  reveal: {
    position: "absolute",
    right: 4,
    top: 24,
    height: 48,
    paddingHorizontal: 12,
    justifyContent: "center",
  },
  bars: { flexDirection: "row", gap: 4 },
  bar: { flex: 1, height: 4, borderRadius: 2 },
  notice: { padding: 12, borderRadius: radius.input },
});
