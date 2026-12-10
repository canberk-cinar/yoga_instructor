/**
 * Forma design tokens, from the design canvas's "Tasarım sistemi" artboard and its dark-mode map.
 *
 * Every color is a [light, dark] pair. Rules carried over from the design:
 * - no red anywhere: warnings are orange, negative / cancelled states are brown;
 * - colour says what kind of thing something is (category, coach), never decoration;
 * - at most one dark hero and one lime button per screen.
 */

export type Pair = readonly [light: string, dark: string];

export const color = {
  page: ["#F6F6F3", "#121416"],
  card: ["#FFFFFF", "#1B1E22"],
  subtle: ["#EFF0EC", "#23272B"],
  line: ["#E6E7E2", "#2C3035"],
  lineInput: ["#D5D7D1", "#3A3F45"],
  lineMuted: ["#A5A9AF", "#4A5057"],
  text: ["#17191C", "#ECEDEA"],
  textBody: ["#3D4147", "#C8CBD0"],
  textSecondary: ["#62676E", "#A0A5AC"],
  disabled: ["#E6E7E2", "#2C3035"],
  inverse: ["#17191C", "#343A41"],
  onInverse: ["#FFFFFF", "#FFFFFF"],

  brandDark: ["#0E3B30", "#0E3B30"],
  brand: ["#1E6F5C", "#238069"],
  brandText: ["#1E6F5C", "#5FCDB0"],
  brandLight: ["#E4F1EC", "#173A31"],
  brandOnLight: ["#14513F", "#8FE0C8"],
  lime: ["#C9F26B", "#C9F26B"],
  onLime: ["#0E3B30", "#0E3B30"],
  focus: ["#1E6F5C", "#7FD1B5"],
  dot: ["#F26A0C", "#F26A0C"],

  warningBg: ["#FFDFC0", "#4A2D14"],
  warningText: ["#9A3F00", "#FFB06B"],
  negativeBg: ["#F1E7DD", "#3A2D22"],
  negativeText: ["#6B4423", "#D9B28A"],
} as const satisfies Record<string, Pair>;

export type ColorName = keyof typeof color;

/** Category triplets: one colour per kind of content, the same on every screen. */
export const category = {
  strength: {
    bg: ["#FFDFC0", "#4A2D14"],
    text: ["#9A3F00", "#FFB06B"],
    accent: "#F26A0C",
    label: "Üst vücut · kuvvet",
  },
  health: {
    bg: ["#D4F2EE", "#12403E"],
    text: ["#0B5C57", "#6FD8D0"],
    accent: "#14A89E",
    label: "Alt vücut · sağlık",
  },
  dance: {
    bg: ["#FBE6F0", "#4A2236"],
    text: ["#9A2A63", "#F3A0C8"],
    accent: "#DD4F93",
    label: "Tam vücut · dans",
  },
  yoga: {
    bg: ["#E4F1EC", "#173A31"],
    text: ["#14513F", "#8FE0C8"],
    accent: "#1E6F5C",
    label: "Mobilite · yoga",
  },
  cardio: {
    bg: ["#E2F0FB", "#15324A"],
    text: ["#0B5F94", "#7CC1F2"],
    accent: "#2E94DB",
    label: "Kardiyo · açık hava",
  },
  live: { bg: ["#ECE7FB", "#2A2450"], text: ["#4F3AAE", "#B3A5F5"], accent: "#7B61E0", label: "Canlı ders" },
  nutrition: {
    bg: ["#EAF6D3", "#36411F"],
    text: ["#3F6212", "#B8E05A"],
    accent: "#7DB81F",
    label: "Beslenme",
  },
  combat: { bg: ["#F1E7DD", "#3A2D22"], text: ["#6B4423", "#D9B28A"], accent: "#8B5E3C", label: "Dövüş" },
} as const satisfies Record<string, { bg: Pair; text: Pair; accent: string; label: string }>;

export type CategoryName = keyof typeof category;

/** Coach colours (cards, chat accents) and the fills of their marks. */
export const coach = {
  atlas: {
    bg: ["#FFDFC0", "#4A2D14"],
    text: ["#9A3F00", "#FFB06B"],
    strong: "#B34700",
    line: ["#F7C79B", "#41301F"],
  },
  lina: {
    bg: ["#E4F1EC", "#173A31"],
    text: ["#14513F", "#8FE0C8"],
    strong: "#1E6F5C",
    line: ["#BFDCD0", "#1F4A3E"],
  },
  tempo: {
    bg: ["#E2F0FB", "#15324A"],
    text: ["#0B5F94", "#7CC1F2"],
    strong: "#1673B8",
    line: ["#B9D8EF", "#1F3341"],
  },
  nova: {
    bg: ["#D4F2EE", "#12403E"],
    text: ["#0B5C57", "#6FD8D0"],
    strong: "#0F766E",
    line: ["#A9DDD7", "#1F413D"],
  },
} as const satisfies Record<string, { bg: Pair; text: Pair; strong: string; line: Pair }>;

export type CoachSlug = keyof typeof coach;

export const markFill = {
  atlasFace: ["#1E6F5C", "#238069"],
  atlasSmile: ["#BFE3D8", "#8FD2BE"],
  lina: ["#D8E6DF", "#2A4A40"],
  tempo: ["#E6E4DC", "#30332F"],
  nova: ["#C9D8D1", "#3A5148"],
} as const satisfies Record<string, Pair>;

/** Inter only, weights 400 / 500 / 600 (700 is never loaded). [size px, weight, letter-spacing em] */
export const typeScale = {
  hero: [72, 600, -0.04],
  h1: [40, 600, -0.03],
  h2: [28, 600, -0.02],
  h3: [20, 600, -0.015],
  body: [15, 400, 0],
  label: [13, 500, 0],
  small: [12, 500, 0],
} as const satisfies Record<string, readonly [number, 400 | 500 | 600, number]>;

export const radius = { input: 12, inner: 16, card: 20, hero: 28, chip: 999 } as const;
export const space = { 1: 4, 2: 8, 3: 12, 4: 16, 5: 20, 6: 24, 8: 32, 10: 40, 12: 48 } as const;
export const breakpoint = { mobile: 390, tablet: 768, small: 1024, web: 1440 } as const;
export const minTouch = 40;
export const fontFamily = "Inter, system-ui, sans-serif";

/** WCAG relative-luminance contrast ratio of two #RRGGBB colours. */
export function contrast(a: string, b: string): number {
  const lum = (hex: string) => {
    const [r, g, bl] = [1, 3, 5].map((i) => {
      const c = parseInt(hex.slice(i, i + 2), 16) / 255;
      return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    }) as [number, number, number];
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}

const kebab = (s: string) => s.replace(/[A-Z]/g, (m) => `-${m.toLowerCase()}`);

/** CSS custom properties for one theme (0 = light, 1 = dark). */
export function cssVariables(theme: 0 | 1): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [name, pair] of Object.entries(color)) out[`--color-${kebab(name)}`] = pair[theme];
  for (const [name, c] of Object.entries(category)) {
    out[`--cat-${name}-bg`] = c.bg[theme];
    out[`--cat-${name}-text`] = c.text[theme];
    out[`--cat-${name}-accent`] = c.accent;
  }
  for (const [name, c] of Object.entries(coach)) {
    out[`--coach-${name}-bg`] = c.bg[theme];
    out[`--coach-${name}-text`] = c.text[theme];
    out[`--coach-${name}-strong`] = c.strong;
    out[`--coach-${name}-line`] = c.line[theme];
  }
  for (const [name, pair] of Object.entries(markFill)) out[`--mark-${kebab(name)}`] = pair[theme];
  return out;
}

/** The whole stylesheet: light on :root, dark on [data-theme=dark] and on system dark unless forced light. */
export function themeCss(): string {
  const block = (vars: Record<string, string>) =>
    Object.entries(vars)
      .map(([k, v]) => `  ${k}: ${v};`)
      .join("\n");
  const scalars = [
    ...Object.entries(radius).map(([k, v]) => `  --radius-${k}: ${v}px;`),
    ...Object.entries(typeScale).flatMap(([k, [size, weight, ls]]) => [
      `  --type-${k}-size: ${size}px;`,
      `  --type-${k}-weight: ${weight};`,
      `  --type-${k}-tracking: ${ls}em;`,
    ]),
    `  --font: ${fontFamily};`,
    `  --touch: ${minTouch}px;`,
  ].join("\n");
  return [
    "/* Generated from @forma/shared/tokens by `npm run gen:tokens`. Do not edit. */",
    `:root {\n  color-scheme: light;\n${scalars}\n${block(cssVariables(0))}\n}`,
    `:root[data-theme="dark"] {\n  color-scheme: dark;\n${block(cssVariables(1))}\n}`,
    `@media (prefers-color-scheme: dark) {\n  :root:not([data-theme="light"]) {\n    color-scheme: dark;\n${block(cssVariables(1)).replace(/^/gm, "  ")}\n  }\n}`,
    "",
  ].join("\n\n");
}
