/// <reference types="node" />
import { File as NodeFile } from "node:buffer";

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import { fakeApi, ME } from "../../test/fake-api";
import { renderRoute } from "../../test/render";

const WEEK = (start: string, done: number, volume: number) => ({
  start, done, planned: 4, volume_kg: volume, avg_rpe: 7.3, adherence: 75,
  comment: "4 planlı antrenmandan 3 tanesini yaptın.", goal: "Haftada en az 3 antrenman",
}); // prettier-ignore
const WEEKS = [WEEK("2026-12-07", 3, 9120), WEEK("2026-11-30", 4, 8210), WEEK("2026-11-23", 3, 7730)];
const CONSENTED = { ...ME, health_processing_allowed: true };

beforeAll(() => {
  URL.createObjectURL = vi.fn(() => "blob:photo");
  URL.revokeObjectURL = vi.fn();
});
afterEach(() => vi.restoreAllMocks());

describe("progress", () => {
  it("weekly report: KPIs, the volume chart with a data table, the coach's comment", async () => {
    fakeApi({ "GET /api/v1/progress/weeks": () => WEEKS });
    renderRoute("/progress");
    expect(await screen.findByText("3 / 4")).toBeInTheDocument();
    expect(screen.getByText("+%11")).toBeInTheDocument(); // 9120 vs 8210
    expect(screen.getByText("%75")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Haftalık hacim (kg)" })).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Haftalık hacim (kg)" })).toHaveTextContent("9.120 kg");
    expect(screen.getByText("Gelecek hafta hedefi: Haftada en az 3 antrenman")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Geçen hafta" }));
    expect(screen.getByText("4 / 4")).toBeInTheDocument();
  });

  it("measurements and photos ask for the health consent first", async () => {
    fakeApi();
    renderRoute("/progress?tab=body");
    expect(
      await screen.findByRole("heading", { name: "Bu bölüm sağlık verisi kullanır" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Gizlilik ve rıza" })).toHaveAttribute(
      "href",
      "/settings/privacy",
    );
  });

  it("adds a weight and shows the trend", async () => {
    let rows = [{ metric_id: "m1", kind: "weight", value: 86.4, measured_on: "2026-11-01" }];
    const posted: unknown[] = [];
    fakeApi(
      {
        "GET /api/v1/progress/body": () => rows,
        "POST /api/v1/progress/body": async (req) => {
          const body = await req.json();
          posted.push(body);
          rows = [...rows, { metric_id: "m2", ...body }];
          return rows.at(-1);
        },
      },
      { me: CONSENTED },
    );
    renderRoute("/progress?tab=body");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Değer (kg)"), "84,9");
    await user.clear(screen.getByLabelText("Tarih"));
    await user.type(screen.getByLabelText("Tarih"), "2026-12-10");
    await user.click(screen.getByRole("button", { name: "Ekle" }));
    await waitFor(() => expect(posted).toEqual([{ kind: "weight", value: 84.9, measured_on: "2026-12-10" }]));
    expect(await screen.findByText("−1,5 kg ilk ölçümden bu yana")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Kilo" })).toBeInTheDocument();
  });

  it("lists records with the improvement over the previous best", async () => {
    fakeApi({
      "GET /api/v1/progress/records": () => [
        {
          exercise: "back_squat",
          name: "Barbell back squat",
          load_kg: 82.5,
          reps: 6,
          on: "2026-12-09",
          e1rm: 99,
          previous_e1rm: 96.5,
        },
      ],
    });
    renderRoute("/progress?tab=records");
    const row = (await screen.findByText("Barbell back squat")).closest("li")!;
    expect(within(row).getByText("82,5 kg × 6")).toBeInTheDocument();
    expect(within(row).getByText("+2,5 kg")).toBeInTheDocument();
  });

  it("uploads a photo as multipart and compares two dates", async () => {
    let photos = [{ photo_id: "p1", taken_on: "2026-11-01", pose: "front", width: 300, height: 400 }];
    const uploads: FormData[] = [];
    fakeApi(
      {
        "GET /api/v1/progress/photos": () => photos,
        "GET /api/v1/progress/photos/p1/file": () => new Response(new Blob(["x"], { type: "image/jpeg" })),
        "GET /api/v1/progress/photos/p2/file": () => new Response(new Blob(["y"], { type: "image/jpeg" })),
        "POST /api/v1/progress/photos": async (req) => {
          uploads.push(await req.formData());
          photos = [
            ...photos,
            { photo_id: "p2", taken_on: "2026-12-10", pose: "side", width: 300, height: 400 },
          ];
          return photos.at(-1);
        },
      },
      { me: CONSENTED },
    );
    renderRoute("/progress?tab=photos");
    const user = userEvent.setup();
    await user.upload(
      await screen.findByLabelText("Fotoğraf dosyası"),
      new NodeFile(["img"], "me.jpg", { type: "image/jpeg" }) as unknown as File,
    );
    await user.clear(screen.getByLabelText("Tarih"));
    await user.type(screen.getByLabelText("Tarih"), "2026-12-10");
    await user.click(screen.getByRole("button", { name: "Yandan" }));
    await user.click(screen.getByRole("button", { name: "Fotoğraf ekle" }));
    await waitFor(() => expect(uploads).toHaveLength(1));
    expect(uploads[0]!.get("pose")).toBe("side");
    expect(uploads[0]!.get("taken_on")).toBe("2026-12-10");
    expect(uploads[0]!.has("file")).toBe(true); // the bytes themselves are checked by e2e-full (jsdom FormData)
    expect(
      await screen.findByRole("img", { name: "10 Ara tarihli yandan ilerleme fotoğrafı" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "1 Kas tarihli önden ilerleme fotoğrafı" })).toBeInTheDocument();
  });
});
