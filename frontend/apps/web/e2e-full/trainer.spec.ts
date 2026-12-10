import { expect, test } from "@playwright/test";

import { becomeTrainer, signUpReady } from "./helpers";

test("apply as a trainer, get approved, publish; a member finds the trainer and they exchange messages", async ({
  page,
  browser,
  request,
}) => {
  await becomeTrainer(page, request);

  // 3. The trainer publishes the profile
  await page.goto("/trainer/profile");
  await page.getByLabel("Kısa başlık").fill("Vinyasa ve nefes");
  await page.getByRole("button", { name: "Kaydet" }).click();
  await page.getByRole("button", { name: "Yayınla" }).click();
  await expect(page.getByText("Profilin yayında: öğrenciler seni Keşfet'te görüyor.")).toBeVisible();

  // 4. A member finds the trainer and writes
  const member = await (await browser.newContext()).newPage();
  await signUpReady(member, "Deniz Yılmaz");
  await member.goto("/explore?tab=trainers");
  await member.getByRole("button", { name: "Yoga", exact: true }).click();
  await member.getByRole("link", { name: "Elif Kaya" }).first().click();
  await expect(member.getByText("Yoga Alliance RYT-200")).toBeVisible();
  await member.getByRole("button", { name: "Mesaj gönder" }).click();
  await member.getByRole("textbox", { name: "Mesajın" }).fill("Merhaba hocam, ders saatleriniz nedir?");
  await member.getByRole("button", { name: "Gönder" }).click();
  await expect(member.getByText("Merhaba hocam, ders saatleriniz nedir?")).toBeVisible();

  // 5. The trainer sees it in the inbox and answers
  await page.goto("/trainer/inbox?tab=messages");
  await expect(page.getByRole("link", { name: /Bildirimler, \d+ okunmamış/ })).toBeVisible();
  await page.getByRole("link", { name: /Deniz Yılmaz/ }).click();
  await expect(page.getByText("Merhaba hocam, ders saatleriniz nedir?")).toBeVisible();
  await page.getByRole("textbox", { name: "Mesajın" }).fill("Merhaba Deniz, salı ve perşembe akşamları.");
  await page.getByRole("button", { name: "Gönder" }).click();

  await member.reload();
  await expect(member.getByText("Merhaba Deniz, salı ve perşembe akşamları.")).toBeVisible();
});
