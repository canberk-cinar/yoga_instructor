import { expect, test } from "@playwright/test";

import { ADMIN, API, signUpReady } from "./helpers";

test("a finance admin finds a member in the panel and gives them Premium", async ({
  page,
  browser,
  request,
}) => {
  test.setTimeout(90_000);
  const staffEmail = await signUpReady(page, "Nehir Özkan");
  const login = await request.post(`${API}/api/v1/auth/login`, { data: ADMIN });
  const auth = { Authorization: `Bearer ${(await login.json()).access_token}` };
  const granted = await request.post(`${API}/api/v1/admin/admins`, {
    headers: auth,
    data: { email: staffEmail, role: "finance" },
  });
  expect(granted.ok()).toBeTruthy();

  const member = await (await browser.newContext()).newPage();
  const memberEmail = await signUpReady(member, "Deniz Yılmaz");
  await member.goto("/program/edit");
  await expect(member.getByText("Premium'da açık")).toBeVisible();

  await page.goto("/");
  await page.getByRole("link", { name: "Yönetici paneli" }).click();
  await expect(page.getByRole("region", { name: "Toplam üye" })).toBeVisible();
  await page.getByRole("link", { name: "Üyeler ve hocalar" }).click();
  await page.getByLabel("Ara (ad ya da e-posta)").fill(memberEmail);
  await page.getByRole("button", { name: /Deniz Yılmaz/ }).click();
  const panel = page.getByRole("region", { name: "Deniz Yılmaz" });
  await panel.getByRole("button", { name: "Planı uygula" }).click();
  await expect(panel.getByText("Plan: premium")).toBeVisible();
  // finance cannot suspend (support's permission)
  await expect(panel.getByRole("button", { name: "Askıya al" })).toBeDisabled();

  await member.reload();
  await expect(member.getByText("Premium'da açık")).toHaveCount(0);
});
