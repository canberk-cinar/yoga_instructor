import { contrast } from "@forma/shared/tokens";

import { categoryColors, palette, resolveScheme, textStyle } from "../theme";

describe("theme", () => {
  it("picks the light or dark half of every token pair", () => {
    expect(palette("light").page).toBe("#F6F6F3");
    expect(palette("dark").page).toBe("#121416");
    expect(categoryColors("live", "dark").bg).toBe("#2A2450");
  });

  it("follows the account setting, then the phone", () => {
    expect(resolveScheme("system", "dark")).toBe("dark");
    expect(resolveScheme("system", null)).toBe("light");
    expect(resolveScheme("light", "dark")).toBe("light");
  });

  it("keeps text readable in both schemes (WCAG AA)", () => {
    for (const s of ["light", "dark"] as const) {
      const c = palette(s);
      expect(contrast(c.text, c.page)).toBeGreaterThanOrEqual(4.5);
      expect(contrast(c.textSecondary, c.card)).toBeGreaterThanOrEqual(4.5);
      expect(contrast(c.onInverse, c.brand)).toBeGreaterThanOrEqual(4.5);
      expect(contrast(c.warningText, c.warningBg)).toBeGreaterThanOrEqual(4.5);
    }
  });

  it("maps weights to the loaded Inter files (never 700)", () => {
    expect(textStyle("title")).toMatchObject({ fontSize: 28, fontFamily: "Inter_600SemiBold" });
    expect(textStyle("body").fontFamily).toBe("Inter_400Regular");
  });
});
