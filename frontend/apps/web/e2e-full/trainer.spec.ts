import { resolve } from "node:path";

import { expect, test } from "@playwright/test";

import { ADMIN, API, signUpReady } from "./helpers";

const photo = resolve(import.meta.dirname, "fixtures/photo.jpg");
const cert = resolve(import.meta.dirname, "fixtures/certificate.pdf");

test("apply as a trainer, get approved, publish; a member finds the trainer and they exchange messages", async ({
  page,
  browser,
  request,
}) => {
  // 1. The trainer applies
  await signUpReady(page, "Elif Kaya");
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
  const app = pending.items.find((a: { legal_name: string }) => a.legal_name === "Elif Kaya");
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

  // 3. The trainer publishes the profile
  await page.goto("/trainer/profile");
  await page.getByLabel("Kısa başlık").fill("Vinyasa ve nefes");
  await page.getByRole("button", { name: "Kaydet" }).click();
  await page.getByRole("button", { name: "Yayınla" }).click();
  await expect(page.getByText("Profilin yayında: öğrenciler seni Keşfet'te görüyor.")).toBeVisible();

  // 4. A member finds the trainer and writes
  const member = await (await browser.newContext()).newPage();
  await signUpReady(member, "Deniz Yılmaz");
  await member.goto("/explore");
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
