import { render } from "@testing-library/react-native";
import type { ReactElement } from "react";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { type ThemePreference, ThemeProvider } from "./theme";

const metrics = {
  frame: { x: 0, y: 0, width: 390, height: 844 },
  insets: { top: 47, left: 0, right: 0, bottom: 34 },
};

/** render() inside the providers every screen has; rerender keeps them. */
export async function renderThemed(ui: ReactElement, theme: ThemePreference = "light") {
  const wrap = (el: ReactElement) => (
    <SafeAreaProvider initialMetrics={metrics}>
      <ThemeProvider initial={theme}>{el}</ThemeProvider>
    </SafeAreaProvider>
  );
  const result = await render(wrap(ui));
  return { ...result, rerender: (el: ReactElement) => result.rerender(wrap(el)) };
}
