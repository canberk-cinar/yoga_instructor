import { expect, test } from "@playwright/test";

import { becomeTrainer } from "./helpers";

test("an approved trainer is warned, sets up the payout account and sees it masked", async ({
  page,
  request,
}) => {
  test.setTimeout(90_000);
  await becomeTrainer(page, request, `Selin Kaya ${Date.now().toString(36)}`);
  await page.goto("/trainer");
  await page.getByRole("link", { name: "Ödeme hesabını ekle" }).click();

  await page.getByLabel("Ad soyad ya da şirket unvanı").fill("Selin Kaya");
  await page.getByLabel("IBAN").fill("TR330006100519786457841326");
  await page.getByLabel("T.C. kimlik no").fill("10000000146");
  await page.getByLabel("Adres").fill("Moda Cad. 1");
  await page.getByLabel("Şehir").fill("İstanbul");
  await page.getByRole("checkbox", { name: /Pazaryeri koşullarını/ }).check();
  await page.getByRole("button", { name: "Kaydet" }).click();
  await expect(page.getByText("TR•• •••• •••• •••• •••• 1326")).toBeVisible();
  await expect(page.getByText("0006 1005")).toHaveCount(0);

  await page.getByRole("button", { name: "7 gün Pro dene" }).click();
  await expect(page.getByText("Komisyon: %8", { exact: false })).toBeVisible();
  await page.goto("/trainer");
  await expect(page.getByRole("link", { name: "Ödeme hesabını ekle" })).toHaveCount(0);
});
