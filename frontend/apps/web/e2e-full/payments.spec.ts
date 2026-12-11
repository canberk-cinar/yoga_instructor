import { expect, test } from "@playwright/test";

import { signUpReady } from "./helpers";

test("buy a year of Premium through the (test) hosted checkout; a declined card changes nothing", async ({
  page,
}) => {
  await signUpReady(page, "Deniz Yılmaz");
  await page.goto("/premium");

  await page.getByRole("button", { name: /Yıllık satın al/ }).click();
  await expect(page.getByRole("heading", { name: "Test ödeme sayfası" })).toBeVisible();
  await page.getByRole("button", { name: "Kart reddedildi (test)" }).click();
  await expect(page.getByRole("heading", { name: "Ödeme tamamlanamadı" })).toBeVisible();

  await page.getByRole("link", { name: "Yeniden dene" }).click();
  await page.getByRole("button", { name: /Yıllık satın al/ }).click();
  await page.getByRole("button", { name: "Ödemeyi tamamla" }).click();
  await expect(page.getByRole("heading", { name: "Ödeme alındı" })).toBeVisible();
  await page.getByRole("link", { name: "Devam et" }).click();
  await expect(page.getByRole("heading", { name: "Premium açık" })).toBeVisible();
  await expect(page.getByText("Otomatik yenileme yok; süre bitmeden hatırlatırız.")).toBeVisible();
  await expect(page.getByText(/Forma Premium · yıllık/).first()).toBeVisible();

  await page.goto("/program/edit");
  await expect(page.getByText("Premium'da açık")).toHaveCount(0);
});
