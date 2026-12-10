import { expect, test } from "@playwright/test";

import { signUpAndSkipOnboarding } from "./helpers";

test("a Free account sees the lock; a trial opens the Premium feature; cancel keeps access", async ({
  page,
}) => {
  await signUpAndSkipOnboarding(page);
  for (let i = 0; i < 6; i++) await page.getByRole("button", { name: "Şimdilik geç" }).click();
  await page.getByRole("button", { name: "Programıma geç" }).click();

  await page.goto("/program/edit");
  await expect(page.getByText("Premium'da açık")).toBeVisible();
  await page.getByRole("link", { name: "7 gün ücretsiz dene" }).click();

  await page.getByRole("button", { name: "7 gün ücretsiz dene" }).click();
  await page.getByRole("checkbox", { name: /Deneme koşullarını/ }).check();
  await page.getByRole("button", { name: "Denemeyi başlat" }).click();
  await expect(page.getByRole("heading", { name: "Premium açık" })).toBeVisible();

  await page.goto("/program/edit");
  await expect(page.getByText("Premium'da açık")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Henüz programın yok" })).toBeVisible();

  await page.goto("/premium");
  await page.getByRole("button", { name: "Denemeyi iptal et" }).click();
  await expect(page.getByText(/İptal edildi · erişim/)).toBeVisible();
  await page.goto("/program/edit");
  await expect(page.getByText("Premium'da açık")).toHaveCount(0); // access until the trial ends
});
