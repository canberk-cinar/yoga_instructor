import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

import { lastMail } from "./mail";

const PASSWORD = "Uzun-sifre-2026";
const email = () => `e2e-${Date.now()}-${Math.random().toString(16).slice(2, 8)}@example.com`;

async function noSeriousA11y(page: Page) {
  const r = await new AxeBuilder({ page }).analyze();
  expect(
    r.violations.filter((v) => v.impact === "serious" || v.impact === "critical").map((v) => v.id),
  ).toEqual([]);
}

async function signUp(page: Page, address: string) {
  await page.goto("/signup");
  await page.getByLabel("Ad soyad").fill("Deniz Yılmaz");
  await page.getByLabel("E-posta").fill(address);
  await page.getByLabel("Şifre", { exact: true }).fill(PASSWORD);
  await page.getByRole("checkbox", { name: /Kullanım koşullarını/ }).check();
  await page.getByRole("checkbox", { name: /Sağlık verilerimin/ }).check();
  await page.getByRole("checkbox", { name: /yurt dışındaki AI/ }).check();
  await noSeriousA11y(page);
  await page.getByRole("button", { name: "Hesap oluştur" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "E-postanı doğrula" })).toBeVisible();
}

test("sign up, verify, onboard, stay signed in across a reload, sign out and back in", async ({ page }) => {
  const address = email();
  await signUp(page, address);

  const code = /\b(\d{6})\b/.exec((await lastMail(address)).body)![1]!;
  await page.getByLabel("Doğrulama kodu").fill(code);
  await page.getByRole("button", { name: "Doğrula" }).click();

  await expect(page.getByRole("heading", { level: 1, name: "Hedefin ne?" })).toBeVisible();
  await noSeriousA11y(page);
  await page.getByRole("button", { name: "Devam" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Seni biraz tanıyalım" })).toBeVisible();
  await page.getByRole("button", { name: "Diz" }).click(); // health consent given at sign-up: pain areas are asked
  await page.getByRole("button", { name: "Devam" }).click();
  await page.getByRole("button", { name: "Yoga ve mobilite" }).click();
  await page.getByRole("button", { name: "Devam" }).click();
  await page.getByRole("button", { name: /Salonda/ }).click(); // gym: the equipment step is skipped
  await page.getByRole("button", { name: "Devam" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Koçunu seç" })).toBeVisible();
  await page.getByRole("button", { name: "Devam" }).click();
  await page.getByRole("button", { name: "Programıma geç" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Merhaba Deniz" })).toBeVisible();

  // The access token lives in memory only: a reload must restore the session from the httpOnly cookie.
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Merhaba Deniz" })).toBeVisible();
  expect((await page.context().cookies()).find((c) => c.name === "forma_refresh")?.httpOnly).toBe(true);

  await page.goto("/settings/privacy");
  await expect(page.getByRole("switch", { name: "Sağlık verisi işleme" })).toHaveAttribute(
    "aria-checked",
    "true",
  );
  await page.goto("/settings");
  await page.getByRole("button", { name: "Çıkış yap" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Tekrar hoş geldin" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Tekrar hoş geldin" })).toBeVisible(); // cookie gone

  await page.getByLabel("E-posta").fill(address);
  await page.getByLabel("Şifre", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Giriş yap" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Merhaba Deniz" })).toBeVisible();
});

test("forgot password: the e-mailed link sets a new password and old sessions end", async ({
  page,
  browser,
}) => {
  const address = email();
  await signUp(page, address);
  const other = await browser.newPage(); // a second, still signed-in device
  await other.goto("/forgot-password");
  await other.getByLabel("E-posta").fill(address);
  await other.getByRole("button", { name: "Bağlantı gönder" }).click();
  await expect(other.getByText(/hesap olup olmadığını söylemiyoruz/)).toBeVisible();

  const link = /(http\S+reset-password\?token=\S+)/.exec((await lastMail(address)).body)![1]!;
  await other.goto(link);
  await other.getByLabel("Yeni şifre").fill("Yepyeni-sifre-2027");
  await other.getByRole("button", { name: "Şifreyi güncelle" }).click();
  await expect(other.getByRole("heading", { level: 1, name: "Şifren güncellendi" })).toBeVisible();

  await page.reload(); // the first device's refresh cookie was revoked by the reset
  await expect(page.getByRole("heading", { level: 1, name: "Tekrar hoş geldin" })).toBeVisible();
  await page.getByLabel("E-posta").fill(address);
  await page.getByLabel("Şifre", { exact: true }).fill("Yepyeni-sifre-2027");
  await page.getByRole("button", { name: "Giriş yap" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "E-postanı doğrula" })).toBeVisible(); // still unverified
});
