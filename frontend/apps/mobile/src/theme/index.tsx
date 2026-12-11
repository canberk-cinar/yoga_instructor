/**
 * The React Native theme, built from the same tokens as the web (@forma/shared/tokens).
 *
 * The web turns the [light, dark] pairs into CSS variables; here they become plain objects picked
 * per colour scheme. The scheme follows the account setting (profile.theme) and falls back to the
 * phone's setting ("system").
 */
import {
  category,
  type CategoryName,
  coach,
  type CoachSlug,
  color,
  type ColorName,
  markFill,
  minTouch,
  radius,
  space,
} from "@forma/shared/tokens";
import { createContext, type ReactNode, useContext, useMemo, useState } from "react";
import { type TextStyle, useColorScheme } from "react-native";

export type Scheme = "light" | "dark";
export type ThemePreference = "system" | Scheme;
export type Palette = Record<ColorName, string>;

const index = (scheme: Scheme) => (scheme === "dark" ? 1 : 0);

export function palette(scheme: Scheme): Palette {
  const i = index(scheme);
  return Object.fromEntries(Object.entries(color).map(([k, pair]) => [k, pair[i]])) as Palette;
}

export function categoryColors(name: CategoryName, scheme: Scheme) {
  const c = category[name];
  return { bg: c.bg[index(scheme)], text: c.text[index(scheme)], accent: c.accent };
}

export function coachColors(slug: CoachSlug, scheme: Scheme) {
  const c = coach[slug];
  const i = index(scheme);
  return { bg: c.bg[i], text: c.text[i], strong: c.strong, line: c.line[i] };
}

/** Fills of the AI coaches' marks (CoachMark). */
export function markColors(scheme: Scheme) {
  const i = index(scheme);
  return Object.fromEntries(Object.entries(markFill).map(([k, pair]) => [k, pair[i]])) as Record<
    keyof typeof markFill,
    string
  >;
}

/**
 * Inter is loaded as three separate families (React Native picks a font file by name, not by
 * weight). 700 is never loaded, as on the web.
 */
export const fontFor = { 400: "Inter_400Regular", 500: "Inter_500Medium", 600: "Inter_600SemiBold" } as const;

/**
 * The phone type scale, from the mobile artboards (MobileHome: 28 page title, 20 header title,
 * 15 body, 13 label, 12 small). The web's 72 / 40 hero sizes do not exist on a 390 px screen.
 */
export const typeScale = {
  display: [34, 600, -0.035],
  title: [28, 600, -0.025],
  h2: [20, 600, -0.015],
  h3: [17, 600, -0.01],
  body: [15, 400, 0],
  bodyStrong: [15, 600, 0],
  label: [13, 500, 0],
  small: [12, 500, 0],
} as const satisfies Record<string, readonly [number, 400 | 500 | 600, number]>;

export type TypeVariant = keyof typeof typeScale;

export function textStyle(variant: TypeVariant): TextStyle {
  const [size, weight, tracking] = typeScale[variant];
  return {
    fontSize: size,
    fontFamily: fontFor[weight],
    letterSpacing: size * tracking,
    lineHeight: Math.round(size * (size >= 20 ? 1.15 : 1.45)),
  };
}

export { color, minTouch, radius, space };

interface ThemeValue {
  scheme: Scheme;
  c: Palette;
  preference: ThemePreference;
  setPreference: (p: ThemePreference) => void;
}

const ThemeContext = createContext<ThemeValue | null>(null);

export function resolveScheme(preference: ThemePreference, system: string | null | undefined): Scheme {
  if (preference !== "system") return preference;
  return system === "dark" ? "dark" : "light";
}

export function ThemeProvider({
  children,
  initial = "system",
}: {
  children: ReactNode;
  initial?: ThemePreference;
}) {
  const system = useColorScheme();
  const [preference, setPreference] = useState<ThemePreference>(initial);
  const scheme = resolveScheme(preference, system);
  const value = useMemo(
    () => ({ scheme, c: palette(scheme), preference, setPreference }),
    [scheme, preference],
  );
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeValue {
  const v = useContext(ThemeContext);
  if (!v) throw new Error("useTheme outside ThemeProvider");
  return v;
}
