import { resolve } from "node:path";

import { type APIRequestContext, expect, type Page } from "@playwright/test";

import { lastMail } from "./mail";

export const PASSWORD = "Uzun-sifre-2026";
export const API = "http://localhost:8765";
/** Seeded by playwright.full.config.ts (seed_admin.py); used through the API only. */
export const ADMIN = { email: "e2e-admin@example.com", password: "e2e-admin-password-2026" };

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

/** Signs up and clicks through onboarding with the defaults; lands on Today. */
export async function signUpReady(page: Page, name = "Ece Kaya"): Promise<string> {
  const address = await signUpAndSkipOnboarding(page, name);
  for (let i = 0; i < 6; i++) await page.getByRole("button", { name: "Şimdilik geç" }).click();
  await page.getByRole("button", { name: "Programıma geç" }).click();
  return address;
}

/** Signs up as `name`, applies as a trainer (UI) and gets approved by the e2e admin (API). */
export async function becomeTrainer(
  page: Page,
  request: APIRequestContext,
  name = "Elif Kaya",
): Promise<void> {
  const photo = resolve(import.meta.dirname, "fixtures/photo.jpg");
  const cert = resolve(import.meta.dirname, "fixtures/certificate.pdf");
  // 1. The trainer applies
  await signUpReady(page, name);
  await page.goto("/trainer");
  await page.getByRole("link", { name: "Başvuruya başla" }).click();
  await page.getByLabel("T.C. kimlik no").fill("10000000146");
  await page.getByLabel("Kimlik ön yüz").setInputFiles(photo);
  await expect(page.getByText(/Yüklendi · /).first()).toBeVisible();
  await page.getByLabel("Kimlik arka yüz").setInputFiles(photo);
  await expect(page.getByText(/Yüklendi · /)).toHaveCount(2);
  await page.getByRole("button", { name: "Devam" }).click();
  await page.getByRole("button", { name: "Yoga", exact: true }).click();
  await page.getByLabel("Sertifika adı").fill("Yoga Alliance RYT-200");
  await page.getByLabel("Belge yükle").setInputFiles(cert);
  await expect(page.getByText("Yoga Alliance RYT-200")).toBeVisible();
  await page.getByRole("button", { name: "Devam" }).click();
  await page
    .getByRole("textbox", { name: /Kısa tanıtım/ })
    .fill("Altı yıldır bireysel ve grup derslerinde çalışıyorum.");
  await page.getByRole("button", { name: "Devam" }).click();
  for (const box of await page.getByRole("checkbox").all()) await box.check();
  await page.getByRole("button", { name: "Başvuruyu gönder" }).click();
  await expect(page.getByRole("heading", { name: "Başvurun inceleniyor" })).toBeVisible();

  // 2. An admin approves (through the API; the review screen is covered by component tests)
  const login = await request.post(`${API}/api/v1/auth/login`, { data: ADMIN });
  const auth = { Authorization: `Bearer ${(await login.json()).access_token}` };
  const pending = await (
    await request.get(`${API}/api/v1/admin/trainer-applications`, { headers: auth })
  ).json();
  const app = pending.items.find((a: { legal_name: string }) => a.legal_name === name);
  const detail = await (
    await request.get(`${API}/api/v1/admin/trainer-applications/${app.application_id}`, { headers: auth })
  ).json();
  expect(detail.national_id).toBe("10000000146");
  const certDoc = detail.documents.find((d: { kind: string }) => d.kind === "certificate");
  const opened = await request.get(
    `${API}/api/v1/admin/trainer-applications/${app.application_id}/documents/${certDoc.document_id}`,
    { headers: auth },
  );
  expect((await opened.body()).subarray(0, 5).toString()).toBe("%PDF-");
  await request.post(`${API}/api/v1/admin/trainer-applications/${app.application_id}/decision`, {
    headers: auth,
    data: { approve: true },
  });
}
