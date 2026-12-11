import type { CategoryName } from "@forma/shared/tokens";

import { categoryColors, type Scheme } from "../theme";

export const SECTIONS = ["profile", "notifications", "privacy", "data", "security"] as const;
export type Section = (typeof SECTIONS)[number];

/** The SettingsPanel's letter badges, coloured by category as on the web. */
const BADGE: Record<Section, [string, CategoryName]> = {
  profile: ["P", "yoga"],
  notifications: ["B", "cardio"],
  privacy: ["G", "health"],
  data: ["V", "strength"],
  security: ["S", "live"],
};

export function sectionBadge(s: Section, scheme: Scheme) {
  const [letter, cat] = BADGE[s];
  const cc = categoryColors(cat, scheme);
  return { letter, bg: cc.bg, fg: cc.text };
}

export const dateTr = (iso: string) =>
  new Date(iso).toLocaleDateString("tr-TR", { day: "numeric", month: "long", year: "numeric" });
