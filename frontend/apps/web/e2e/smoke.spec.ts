import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

const COACHES = [
  {
    slug: "lina",
    name: "Lina",
    focus: { tr: "Yoga & mobilite", en: "Yoga" },
    description: { tr: "Sakin ve destekleyici.", en: "" },
    ready: true,
    personal_health: true,
    lesson_plans: true,
  },
  {
    slug: "atlas",
    name: "Atlas",
    focus: { tr: "Kuvvet & hipertrofi", en: "Strength" },
    description: { tr: "Net ve veri odaklı.", en: "" },
    ready: false,
    personal_health: false,
    lesson_plans: false,
  },
];

async function expectNoSeriousA11yIssues(page: Page) {
  const result = await new AxeBuilder({ page }).analyze();
  const serious = result.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
}

for (const theme of ["light", "dark"] as const) {
  test(`design system page renders without serious a11y issues (${theme})`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: theme });
    await page.goto("/design-system");
    await expect(page.getByRole("heading", { level: 1, name: "Tasarım sistemi" })).toBeVisible();
    await expectNoSeriousA11yIssues(page);
  });
}

test("coaches page shows the catalog from the API", async ({ page }) => {
  await page.route("**/api/v1/coaches", (route) => route.fulfill({ json: COACHES }));
  await page.goto("/coaches");
  await expect(page.getByRole("heading", { name: "Lina" })).toBeVisible();
  await expect(page.getByText("Yakında")).toBeVisible();
  await page.getByRole("button", { name: "Bu koçu seç" }).first().click();
  await expect(page.getByRole("button", { name: "Seçili koçun" })).toBeVisible();
  await expectNoSeriousA11yIssues(page);
});

test("keyboard users can skip to the content", async ({ page }) => {
  await page.goto("/program");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "İçeriğe geç" })).toBeFocused();
});
