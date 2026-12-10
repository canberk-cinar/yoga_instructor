import { describe, expect, it } from "vitest";

import { category, coach, color, contrast, themeCss } from "./index";

const THEMES = [0, 1] as const;

describe("design tokens", () => {
  it("never uses a red hue for any colour", () => {
    const hexes = JSON.stringify({ color, category, coach }).match(/#[0-9A-F]{6}/gi) ?? [];
    const reds = hexes.filter((hex) => {
      const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255) as [
        number,
        number,
        number,
      ];
      const max = Math.max(r, g, b);
      const min = Math.min(r, g, b);
      if (max - min < 0.25) return false; // greys and pale tints
      const d = max - min;
      const hue =
        max === r
          ? (60 * ((g - b) / d) + 360) % 360
          : max === g
            ? 60 * ((b - r) / d) + 120
            : 60 * ((r - g) / d) + 240;
      return hue < 15 || hue > 340; // the design's orange sits at ~24°, its pinks at ~330°
    });
    expect(reds).toEqual([]);
  });

  it.each(THEMES)("text colours reach 4.5:1 on page and card (theme %i)", (theme) => {
    for (const fg of [
      color.text,
      color.textBody,
      color.textSecondary,
      color.brandText,
      color.warningText,
      color.negativeText,
    ]) {
      for (const bg of [color.page, color.card]) {
        expect(contrast(fg[theme], bg[theme]), `${fg[theme]} on ${bg[theme]}`).toBeGreaterThanOrEqual(4.5);
      }
    }
  });

  it.each(THEMES)("category and coach labels reach 4.5:1 on their own background (theme %i)", (theme) => {
    for (const c of [...Object.values(category), ...Object.values(coach)]) {
      expect(
        contrast(c.text[theme], c.bg[theme]),
        `${c.text[theme]} on ${c.bg[theme]}`,
      ).toBeGreaterThanOrEqual(4.5);
    }
  });

  it("button text reaches 4.5:1 (white on brand, ink on lime, light and dark)", () => {
    for (const theme of THEMES) expect(contrast("#FFFFFF", color.brand[theme])).toBeGreaterThanOrEqual(4.5);
    expect(contrast(color.onLime[0], color.lime[0])).toBeGreaterThanOrEqual(4.5);
    for (const c of Object.values(coach)) expect(contrast("#FFFFFF", c.strong)).toBeGreaterThanOrEqual(4.5);
  });

  it("emits light, forced dark and system dark blocks with the same variables", () => {
    const css = themeCss();
    expect(css).toContain(":root {");
    expect(css).toContain(':root[data-theme="dark"]');
    expect(css).toContain("prefers-color-scheme: dark");
    const names = (block: string) =>
      [...block.matchAll(/(--(?:color|cat|coach|mark)-[a-z-]+):/g)].map((m) => m[1]);
    const [light, dark] = css.split(':root[data-theme="dark"]') as [string, string];
    expect(new Set(names(dark.split("@media")[0]!))).toEqual(new Set(names(light)));
  });
});
