import { expect, test } from "@playwright/test";

import { lastMail } from "./mail";

const PASSWORD = "Uzun-sifre-2026";

test("chat with the coach: emergencies are answered locally, history is replayed masked", async ({
  page,
}) => {
  const address = `chat-${Date.now()}@example.com`;
  await page.goto("/signup");
  await page.getByLabel("Ad soyad").fill("Ece Kaya");
  await page.getByLabel("E-posta").fill(address);
  await page.getByLabel("Şifre", { exact: true }).fill(PASSWORD);
  await page.getByRole("checkbox", { name: /Kullanım koşullarını/ }).check();
  await page.getByRole("button", { name: "Hesap oluştur" }).click();
  const code = /\b(\d{6})\b/.exec((await lastMail(address)).body)![1]!;
  await page.getByLabel("Doğrulama kodu").fill(code);
  await page.getByRole("button", { name: "Doğrula" }).click();
  for (let i = 0; i < 6; i++) await page.getByRole("button", { name: "Şimdilik geç" }).click();
  await page.getByRole("button", { name: "Programıma geç" }).click();

  await page.getByRole("navigation", { name: "Ana menü" }).getByRole("link", { name: "AI koçum" }).click();
  const input = page.getByLabel("Lina'ya mesaj yaz");
  await input.fill("Merhaba, e-postam ece@example.com");
  await page.getByRole("button", { name: "Gönder" }).click();
  await expect(page.getByText("Lina yanıtlıyor…")).toBeHidden({ timeout: 15_000 });
  await expect(page.getByText(/Bugün 1 \/ \d+ mesaj/)).toBeVisible();

  await input.fill("Göğsümde şiddetli ağrı var, nefes alamıyorum");
  await page.getByRole("button", { name: "Gönder" }).click();
  await expect(page.getByRole("alert")).toContainText("112");

  // Reload: the conversation comes back from the agent's memory, masked and redacted.
  await page.reload();
  await expect(page.getByText("Bu mesaj güvenlik için saklanmadı.")).toBeVisible();
  await expect(page.getByText("ece@example.com")).toHaveCount(0);
  await expect(page.locator('nav a[aria-current="true"]')).toBeVisible(); // the thread in the sidebar
});
