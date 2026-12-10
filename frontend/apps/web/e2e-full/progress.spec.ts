import { readFileSync } from "node:fs";
import { join } from "node:path";

import { expect, test } from "@playwright/test";

import { lastMail } from "./mail";
import { PASSWORD } from "./helpers";

// A small JPEG with an EXIF camera tag; stripping it is asserted byte-wise in the backend tests.
const JPEG = readFileSync(join(import.meta.dirname, "fixtures", "photo.jpg"));

test("with the health consent: log weight, upload a photo and see it", async ({ page }) => {
  const address = `prog-${Date.now()}@example.com`;
  await page.goto("/signup");
  await page.getByLabel("Ad soyad").fill("Can Demir");
  await page.getByLabel("E-posta").fill(address);
  await page.getByLabel("Şifre", { exact: true }).fill(PASSWORD);
  await page.getByRole("checkbox", { name: /Kullanım koşullarını/ }).check();
  await page.getByRole("checkbox", { name: /Sağlık verilerimin/ }).check();
  await page.getByRole("checkbox", { name: /yurt dışındaki AI/ }).check();
  await page.getByRole("button", { name: "Hesap oluştur" }).click();
  const code = /\b(\d{6})\b/.exec((await lastMail(address)).body)![1]!;
  await page.getByLabel("Doğrulama kodu").fill(code);
  await page.getByRole("button", { name: "Doğrula" }).click();
  for (let i = 0; i < 6; i++) await page.getByRole("button", { name: "Şimdilik geç" }).click();
  await page.getByRole("button", { name: "Programıma geç" }).click();

  await page.goto("/progress?tab=body");
  await page.getByLabel("Değer (kg)").fill("84,9");
  await page.getByRole("button", { name: "Ekle" }).click();
  await expect(page.getByText("84,9 kg").first()).toBeVisible();

  await page.goto("/progress?tab=photos");
  await page
    .getByLabel("Fotoğraf dosyası")
    .setInputFiles({ name: "me.jpg", mimeType: "image/jpeg", buffer: JPEG });
  await page.getByRole("button", { name: "Fotoğraf ekle" }).click();
  const img = page.getByRole("img", { name: /ilerleme fotoğrafı/ }).first();
  await expect(img).toBeVisible();
  await expect.poll(() => img.evaluate((el) => (el as HTMLImageElement).naturalWidth)).toBeGreaterThan(0); // the blob URL loaded

  // The refresh cookie alone (no bearer token) does not open the photo list.
  const status = await page.evaluate(async () => {
    const r = await fetch(`${location.origin.replace("4174", "8765")}/api/v1/progress/photos`, {
      credentials: "include",
    });
    return r.status;
  });
  expect(status).toBe(401);
});
