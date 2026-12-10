import { expect, test } from "@playwright/test";

import { signUpAndSkipOnboarding } from "./helpers";

test("writing a program and starting a trial land in the bell; reading clears the badge", async ({
  page,
}) => {
  await signUpAndSkipOnboarding(page);
  for (let i = 0; i < 6; i++) await page.getByRole("button", { name: "Şimdilik geç" }).click();
  await page.getByRole("button", { name: "Programıma geç" }).click();
  await page.getByRole("button", { name: "Programımı yaz" }).click();
  await expect(page.getByRole("link", { name: "Bildirimler, 1 okunmamış" })).toBeVisible();

  await page.goto("/premium");
  await page.getByRole("button", { name: "7 gün ücretsiz dene" }).click();
  await page.getByRole("checkbox", { name: /Deneme koşullarını/ }).check();
  await page.getByRole("button", { name: "Denemeyi başlat" }).click();
  await expect(page.getByRole("heading", { name: "Premium açık" })).toBeVisible();

  await page.goto("/notifications");
  await expect(page.getByRole("link", { name: "Bildirimler, 2 okunmamış" })).toBeVisible();
  await expect(page.getByText("Premium denemen başladı")).toBeVisible();
  await page.getByRole("button", { name: "Programı aç" }).click();
  await expect(page).toHaveURL(/\/program$/);
  await expect(page.getByRole("link", { name: "Bildirimler, 1 okunmamış" })).toBeVisible();

  await page.goto("/notifications");
  await page.getByRole("button", { name: "Tümünü okundu işaretle" }).click();
  await expect(page.getByRole("link", { name: "Bildirimler", exact: true })).toBeVisible();
});
