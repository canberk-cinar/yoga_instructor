import { expect, test } from "@playwright/test";

import { becomeTrainer, signUpReady } from "./helpers";

test("a trainer opens times at a gym; a member finds the gym, books, the trainer accepts", async ({
  page,
  browser,
  request,
}) => {
  test.setTimeout(90_000); // two accounts, an application and a booking
  const name = `Selin Demir ${Date.now().toString(36)}`;
  await becomeTrainer(page, request, name);

  // prices, gym (imported OSM sample), publish
  await page.goto("/trainer/profile");
  await page.getByLabel("Salonda ders ücreti (₺)").fill("800");
  await page.getByRole("button", { name: "İkisi de" }).click();
  await page.getByRole("button", { name: "Kaydet" }).click();
  await page.getByLabel("Salon ara").fill("Demir");
  await page.getByRole("button", { name: /\+ Demir Salon Moda/ }).click();
  await expect(page.getByRole("button", { name: "Demir Salon Moda ×" })).toBeVisible();
  await page.getByRole("button", { name: "Yayınla" }).click();
  await expect(page.getByText("Profilin yayında: öğrenciler seni Keşfet'te görüyor.")).toBeVisible();

  // every evening at 20:00 is open
  await page.goto("/trainer");
  for (const d of ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"])
    await page.getByRole("button", { name: `${d} 20:00 · Kapalı` }).click();
  await page.getByRole("button", { name: "Kaydet" }).click();
  await expect(page.getByRole("button", { name: "Pzt 20:00 · Açık" })).toBeVisible();

  // the member finds the gym on Explore and books at it
  const member = await (await browser.newContext()).newPage();
  await signUpReady(member, "Deniz Yılmaz");
  await member.goto("/explore");
  await member
    .getByRole("region", { name: "Salonlar" })
    .getByRole("button", { name: /^Demir Salon Moda/ })
    .click();
  await member.getByRole("region", { name: "Demir Salon Moda" }).getByRole("link", { name }).click();
  await member.getByRole("link", { name: "Randevu al" }).click();
  await member.getByRole("button", { name: "20:00" }).first().click();
  await member.getByRole("checkbox", { name: /İptal koşullarını/ }).check();
  await member.getByRole("button", { name: "Talep gönder" }).click();
  await expect(member.getByRole("heading", { name: "Talebin gönderildi" })).toBeVisible();

  // the trainer accepts; the member sees it confirmed
  await page.reload();
  await page.getByRole("button", { name: "Kabul et" }).click();
  await expect(page.getByText("Bekleyen talep yok.")).toBeVisible();
  await member.goto("/bookings");
  await expect(member.getByText("Onaylandı")).toBeVisible();
  await expect(member.getByText(/Demir Salon Moda · ₺800/)).toBeVisible();
});
