import { Text as RNText, type TextProps } from "react-native";

import { type Palette, textStyle, type TypeVariant, useTheme } from "../theme";

type Tone = "default" | "body" | "secondary" | "brand" | "warning" | "negative" | "inverse";

const toneColor: Record<Tone, keyof Palette> = {
  default: "text",
  body: "textBody",
  secondary: "textSecondary",
  brand: "brandText",
  warning: "warningText",
  negative: "negativeText",
  inverse: "onInverse",
};

export interface FormaTextProps extends TextProps {
  variant?: TypeVariant;
  tone?: Tone;
  /** Overrides the tone (on coloured surfaces such as the dark hero). */
  color?: string;
}

/** Inter in the phone type scale; titles are marked as headers for screen readers. */
export function Text({ variant = "body", tone = "default", color, style, ...rest }: FormaTextProps) {
  const { c } = useTheme();
  const header = variant === "display" || variant === "title" || variant === "h2";
  return (
    <RNText
      accessibilityRole={header ? "header" : undefined}
      maxFontSizeMultiplier={1.6}
      {...rest}
      style={[textStyle(variant), { color: color ?? c[toneColor[tone]] }, style]}
    />
  );
}
