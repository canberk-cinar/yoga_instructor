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

const ME = {
  user: {
    user_id: "00000000-0000-0000-0000-000000000001",
    email: "deniz@example.com",
    display_name: "Deniz Yılmaz",
    role: "member",
    expertise: null,
    email_verified_at: "2026-12-10T10:00:00Z",
    email_verified: true,
    created_at: "2026-12-01T10:00:00Z",
  },
  profile: {
    signup_intent: "member",
    goals: ["muscle"],
    level: "new",
    days_per_week: 3,
    session_minutes: 45,
    pain_areas: [],
    sports: ["kuvvet"],
    place: "home",
    equipment: {},
    coach: "atlas",
    city: null,
    phone: null,
    locale: "tr",
    units: "metric",
    theme: "system",
    notifications: {},
    marketing_opt_in: false,
    onboarding_completed_at: "2026-12-10T10:05:00Z",
  },
  health_processing_allowed: false,
};

/** Mocked backend: a signed-in, onboarded account (the real-backend flows live in e2e-full/). */
test.beforeEach(async ({ page }) => {
  await page.route("**/api/v1/auth/refresh", (route) =>
    route.fulfill({ json: { access_token: "t", refresh_token: null, expires_in: 900 } }),
  );
  await page.route("**/api/v1/me", (route) => route.fulfill({ json: ME }));
});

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
  await expect(page.getByRole("navigation", { name: "Ana menü" })).toBeVisible(); // after the session check
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "İçeriğe geç" })).toBeFocused();
});

test("sign-up and login pages have no serious a11y issues", async ({ page }) => {
  await page.unroute("**/api/v1/auth/refresh");
  await page.route("**/api/v1/auth/refresh", (route) =>
    route.fulfill({ status: 401, json: { detail: "x" } }),
  );
  await page.route("**/api/v1/consent-texts", (route) => route.fulfill({ json: [] }));
  for (const [path, heading] of [
    ["/login", "Tekrar hoş geldin"],
    ["/signup", "Hesap oluştur"],
  ] as const) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    await expectNoSeriousA11yIssues(page);
  }
});
