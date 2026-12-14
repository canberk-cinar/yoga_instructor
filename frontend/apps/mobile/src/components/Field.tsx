import { useState } from "react";
import { Platform, StyleSheet, TextInput, type TextInputProps, View } from "react-native";

import { fontFor, radius, useTheme } from "../theme";
import { Text } from "./Text";

export interface FieldProps extends Omit<TextInputProps, "style"> {
  label: string;
  /** Shown under the input in orange (the design has no red). */
  error?: string | null;
  hint?: string;
}

export function Field({ label, error, hint, editable = true, ...rest }: FieldProps) {
  const { c } = useTheme();
  const [focused, setFocused] = useState(false);
  const border = error ? c.warningText : focused ? c.focus : c.lineInput;
  return (
    <View style={styles.wrap}>
      <Text variant="label" tone="body" nativeID={`${label}-label`}>
        {label}
      </Text>
      <TextInput
        accessibilityLabel={label}
        // A fuller `accessibilityLabel` from the caller must not be overridden by the visible text.
        accessibilityLabelledBy={rest.accessibilityLabel ? undefined : `${label}-label`}
        accessibilityState={{ disabled: !editable }}
        placeholderTextColor={c.lineMuted}
        editable={editable}
        {...rest}
        onFocus={(e) => {
          setFocused(true);
          rest.onFocus?.(e);
        }}
        onBlur={(e) => {
          setFocused(false);
          rest.onBlur?.(e);
        }}
        style={[
          styles.input,
          {
            color: c.text,
            backgroundColor: editable ? c.card : c.disabled,
            borderColor: border,
            borderWidth: focused || error ? 2 : 1,
          },
          rest.multiline ? styles.multiline : null,
          // The browser preview would add its own ring on top of the focus border.
          Platform.OS === "web" ? styles.noOutline : null,
        ]}
      />
      {error ? (
        <Text variant="small" tone="warning" accessibilityLiveRegion="polite">
          {error}
        </Text>
      ) : hint ? (
        <Text variant="small" tone="secondary">
          {hint}
        </Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: 6 },
  noOutline: { outlineWidth: 0 },
  multiline: { minHeight: 112, paddingVertical: 12, textAlignVertical: "top" },
  input: {
    minHeight: 48,
    borderRadius: radius.input,
    paddingHorizontal: 14,
    fontSize: 15,
    fontFamily: fontFor[400],
  },
});
