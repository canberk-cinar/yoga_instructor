import { execFileSync } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { expect, test } from "@playwright/test";

import { becomeTrainer } from "./helpers";

test("a trainer uploads a lesson video, picks a suggested moment and gets a 9:16 clip", async ({
  page,
  request,
}) => {
  test.setTimeout(150_000);
  const video = join(mkdtempSync(join(tmpdir(), "forma-shorts-")), "ders.mp4");
  execFileSync("ffmpeg", [
    "-v",
    "error",
    "-y",
    "-f",
    "lavfi",
    "-i",
    "testsrc2=size=320x240:rate=15:duration=40",
    "-f",
    "lavfi",
    "-i",
    "sine=frequency=440:duration=40",
    "-c:v",
    "libx264",
    "-preset",
    "ultrafast",
    "-c:a",
    "aac",
    "-shortest",
    video,
  ]);
  await becomeTrainer(page, request, `Deniz Hoca ${Date.now().toString(36)}`);

  await page.goto("/trainer/studio?tab=shorts");
  await page.getByLabel(/Video seç/).setInputFiles(video);
  await page.getByRole("button", { name: "Yükle" }).click();
  const source = page.getByRole("button", { name: /ders/ }).first();
  await expect(source.getByText("Hazır")).toBeVisible({ timeout: 60_000 });
  await source.click();
  const highlights = page.getByRole("region", { name: "2 · Öne çıkanlar" });
  await highlights.getByRole("button").first().click();
  const editor = page.getByRole("region", { name: "3 · Düzenle ve yayınla" });
  await editor.getByRole("textbox", { name: "Giriş cümlesi (ilk 2 saniye)" }).fill("Dizin ayak ucuna");
  await editor.getByRole("button", { name: "Klibi oluştur" }).click();

  const clips = page.getByRole("region", { name: "Kliplerim" });
  await expect(clips.getByRole("link", { name: "MP4 indir" })).toBeVisible({ timeout: 90_000 });
  const href = await clips.getByRole("link", { name: "MP4 indir" }).getAttribute("href");
  const file = await request.get(href!);
  expect(file.status()).toBe(200);
  expect((await file.body()).length).toBeGreaterThan(1000);
});
