import { expect, test } from "@playwright/test";

import { signUpAndSkipOnboarding } from "./helpers";

test("write a program, do today's workout, review it and see the coach's feedback", async ({ page }) => {
  await signUpAndSkipOnboarding(page, "Deniz Yılmaz");
  // Onboarding with 7 training days, so today is always a training day.
  await page.getByRole("button", { name: "Devam" }).click(); // goal: muscle (preselected)
  for (let i = 0; i < 4; i++) await page.getByRole("button", { name: "Haftada kaç gün: Artır" }).click();
  await page.getByRole("button", { name: "Devam" }).click();
  await page.getByRole("button", { name: "Devam" }).click(); // sport: strength (preselected)
  await page.getByRole("button", { name: "Devam" }).click(); // place: home
  await page.getByRole("button", { name: "Temel seti seç" }).click();
  await page.getByRole("button", { name: "Devam" }).click();
  await page.getByRole("button", { name: "Devam" }).click(); // coach: Atlas (recommended)
  await page.getByRole("button", { name: "Programıma geç" }).click();

  await page.getByRole("button", { name: "Programımı yaz" }).click();
  await expect(page.getByText(/Bugünün antrenmanı/)).toBeVisible();
  await page.getByRole("link", { name: "Antrenmanı başlat" }).click();

  const exercise = page.getByRole("heading", { level: 2 }).first();
  await expect(exercise).toBeVisible();
  await page.getByRole("button", { name: "Seti tamamla" }).click();
  // Today's session type follows the weekday: the first exercise may have no rest, or a single set.
  const skipRest = page.getByRole("button", { name: "Dinlenmeyi atla" });
  const completeSet = page.getByRole("button", { name: "Seti tamamla" });
  const nextExercise = page.getByRole("button", { name: /^Sonraki hareket/ });
  await expect(skipRest.or(completeSet).or(nextExercise).first()).toBeVisible();
  if (await skipRest.isVisible()) await skipRest.click();
  if (await completeSet.isVisible()) await completeSet.click();
  await page.getByRole("button", { name: "Antrenmanı bitir" }).first().click();

  await expect(page.getByRole("heading", { level: 1, name: "Antrenman tamamlandı" })).toBeVisible();
  await page.getByRole("button", { name: /^7 ·/ }).click();
  await page.getByRole("button", { name: "Gönder" }).click();
  await expect(page.getByText("Program ayarı: Aynı yük, +1 tekrar")).toBeVisible();

  await page.getByRole("link", { name: "Bugün'e dön" }).click();
  await expect(page.getByText("Bugünün antrenmanı tamam")).toBeVisible();
  await expect(page.getByText("Seri 1 gün", { exact: false }).first()).toBeVisible(); // streak

  await page.goto("/program");
  await expect(page.getByRole("group", { name: "Takvim" })).toBeVisible();
  await expect(page.getByText(/· Tamamlandı/)).toBeVisible(); // today, selected by default
});
