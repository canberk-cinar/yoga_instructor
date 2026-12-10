import { expect, type Page } from "@playwright/test";

import { lastMail } from "./mail";

export const PASSWORD = "Uzun-sifre-2026";

/** Signs up, verifies the e-mail code and skips onboarding (defaults). Lands on Today. */
export async function signUpAndSkipOnboarding(page: Page, name = "Ece Kaya"): Promise<string> {
  const address = `e2e-${Date.now()}-${Math.random().toString(16).slice(2, 8)}@example.com`;
  await page.goto("/signup");
  await page.getByLabel("Ad soyad").fill(name);
  await page.getByLabel("E-posta").fill(address);
  await page.getByLabel("Şifre", { exact: true }).fill(PASSWORD);
  await page.getByRole("checkbox", { name: /Kullanım koşullarını/ }).check();
  await page.getByRole("button", { name: "Hesap oluştur" }).click();
  const code = /\b(\d{6})\b/.exec((await lastMail(address)).body)![1]!;
  await page.getByLabel("Doğrulama kodu").fill(code);
  await page.getByRole("button", { name: "Doğrula" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Hedefin ne?" })).toBeVisible();
  return address;
}
