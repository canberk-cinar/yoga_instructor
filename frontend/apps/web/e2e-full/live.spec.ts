import { expect, test } from "@playwright/test";

import { becomeTrainer, signUpReady } from "./helpers";

test("a trainer opens a group class; a member joins it and sees it in their classes", async ({
  page,
  browser,
  request,
}) => {
  test.setTimeout(90_000);
  const name = `Zeynep Arslan ${Date.now().toString(36)}`;
  await becomeTrainer(page, request, name);
  await page.goto("/trainer/profile");
  await page.getByRole("button", { name: "Yayınla" }).click();
  await expect(page.getByText("Profilin yayında: öğrenciler seni Keşfet'te görüyor.")).toBeVisible();

  const at = new Date(Date.now() + 2 * 86_400_000);
  const local = `${at.getFullYear()}-${String(at.getMonth() + 1).padStart(2, "0")}-${String(at.getDate()).padStart(2, "0")}T18:00`;
  const title = `Akşam Akışı ${Date.now().toString(36)}`;
  await page.goto("/trainer/groups");
  await page.getByLabel("Ders adı").fill(title);
  await page.getByLabel("Alan").selectOption("yoga");
  await page.getByLabel("Tarih ve saat").fill(local);
  await page.getByLabel("En az katılımcı").fill("1");
  await page.getByRole("button", { name: "Dersi aç" }).click();
  await expect(page.getByRole("heading", { name: title })).toBeVisible();

  const member = await (await browser.newContext()).newPage();
  await signUpReady(member, "Deniz Yılmaz");
  await member.goto("/live");
  const card = member.getByRole("article", { name: title });
  await card.getByRole("button", { name: "Kaydol" }).click();
  await expect(card.getByText("Kayıtlısın")).toBeVisible();
  await expect(member.getByRole("region", { name: "Derslerim" }).getByText(title)).toBeVisible();
  await expect(member.getByText("Oda dersten 15 dakika önce açılır.")).toBeVisible();

  await page.reload();
  await expect(page.getByText(/Katılımcılar \(1\)/)).toBeVisible();
});
