import { expect, test } from "@playwright/test";

import { becomeTrainer } from "./helpers";

test("a trainer converts a library lesson, asks the assistant and saves an animation into the lesson", async ({
  page,
  request,
}) => {
  test.setTimeout(90_000);
  await becomeTrainer(page, request, `Deniz Hoca ${Date.now().toString(36)}`);

  await page.goto("/trainer/library");
  await expect(page.getByText(/21 spor dalı · 252 hazır ders/)).toBeVisible();
  await page.getByRole("link", { name: "Planı gör →" }).first().click();
  await page.getByRole("button", { name: "Derse dönüştür" }).click();
  await expect(page.getByRole("button", { name: "Düzenle" })).toBeVisible();

  await page.goto("/trainer/assistant");
  await page.getByRole("button", { name: "Derslerimi analiz et" }).click();
  await expect(page.getByText(/1 dersine baktım/)).toBeVisible();
  await expect(page.getByText("Derslerinin kapsadığı alanlar")).toBeVisible();

  await page.goto("/trainer/studio");
  await page.getByRole("textbox", { name: "Hareketi anlat" }).fill("Warrior II animasyonu yap");
  await page.getByRole("button", { name: "Gönder" }).click();
  await expect(page.getByRole("heading", { name: "Önizleme · Warrior II" })).toBeVisible();
  await page.getByLabel("Hangi derse eklensin?").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Animasyonu kaydet" }).click();
  await expect(page.getByRole("button", { name: "Warrior II" })).toBeVisible();
});
