/**
 * M4 flows through the real router: the weekly report, today's measurement, records, the health
 * consent gate, and progress photos (compare, upload from the gallery, camera refusal).
 */
import { act, fireEvent, screen, waitFor } from "@testing-library/react-native";
import * as ImagePicker from "expo-image-picker";
import * as SecureStore from "expo-secure-store";
import { renderRouter } from "expo-router/testing-library";

import { REFRESH_KEY } from "../lib/api";
import { localDay } from "../lib/format";
import { takenOn } from "../lib/photos";
import { type Call, fakeApi, type Handler, makeMe, PAIR } from "../test-api";

const store = SecureStore as unknown as { __reset: () => void };

const WEEK = {
  start: "2026-12-07",
  done: 3,
  planned: 5,
  volume_kg: 9120,
  avg_rpe: 7.3,
  adherence: 82,
  comment: "Uyumun yüksek.",
  goal: "Haftada 4 antrenman",
};
const WEEKS = [WEEK, { ...WEEK, start: "2026-11-30", volume_kg: 8000, comment: "Geçen hafta iyiydi." }];
const metric = (id: string, kind: string, value: number, measured_on: string) => ({
  metric_id: id,
  kind,
  value,
  measured_on,
});
const photo = (id: string, taken_on: string) => ({
  photo_id: id,
  taken_on,
  pose: "front",
  width: 900,
  height: 1200,
  created_at: `${taken_on}T10:00:00Z`,
});

function backend(extra: Record<string, Handler> = {}, consent = true) {
  return fakeApi({
    "POST /api/v1/auth/refresh": () => [200, PAIR],
    "GET /api/v1/me": () => [200, { ...makeMe(), health_processing_allowed: consent }],
    "GET /api/v1/progress/weeks": () => [200, WEEKS],
    ...extra,
  });
}
const last = (calls: Call[], key: string) =>
  [...calls].reverse().find((c) => `${c.method} ${c.path}` === key);
const open = async (tab?: string) => {
  await renderRouter("./app", { initialUrl: tab ? `/progress?tab=${tab}` : "/progress" });
};

beforeEach(async () => {
  store.__reset();
  jest.clearAllMocks();
  await SecureStore.setItemAsync(REFRESH_KEY, "r0");
});

describe("Progress", () => {
  it("shows the weekly numbers with the change and switches to last week", async () => {
    backend();
    await open();
    expect(await screen.findByLabelText("Toplam hacim, 9.120 kg, +%14")).toBeTruthy();
    expect(screen.getByLabelText("Antrenman, 3 / 5")).toBeTruthy();
    expect(screen.getByText("Uyumun yüksek.")).toBeTruthy();
    expect(screen.getByLabelText(/^Haftalık hacim \(kg\): .*9\.120 kg$/)).toBeTruthy();
    await act(async () => fireEvent.press(screen.getByRole("button", { name: "Geçen hafta" })));
    expect(screen.getByText("Geçen hafta iyiydi.")).toBeTruthy();
  });

  it("saves today's weight with a decimal comma and refuses nonsense", async () => {
    let rows = [metric("m1", "weight", 84, "2026-11-01")];
    const calls = backend({
      "GET /api/v1/progress/body": () => [200, rows],
      "POST /api/v1/progress/body": () => {
        rows = [...rows, metric("m2", "weight", 82.5, localDay())];
        return [201, rows[1]];
      },
    });
    await open("body");
    const input = await screen.findByLabelText("Kilo (kg)");
    await act(async () => fireEvent.changeText(input, "900"));
    await act(async () => fireEvent.press(screen.getByRole("button", { name: "Ekle" })));
    expect(screen.getByText("0 ile 400 arasında bir değer yaz.")).toBeTruthy();
    await act(async () => fireEvent.changeText(input, "82,5"));
    await act(async () => fireEvent.press(screen.getByRole("button", { name: "Ekle" })));
    expect(await screen.findByText("Kaydedildi: Kilo 82,5 kg")).toBeTruthy();
    expect(last(calls, "POST /api/v1/progress/body")?.body).toEqual({
      kind: "weight",
      value: 82.5,
      measured_on: localDay(),
    });
    expect(await screen.findByText("−1,5 kg ilk ölçümden bu yana")).toBeTruthy();
  });

  it("asks for the health consent before any measurement and leads to the privacy settings", async () => {
    const calls = backend({}, false);
    await open("body");
    expect(await screen.findByText("Bu bölüm sağlık verisi kullanır")).toBeTruthy();
    expect(last(calls, "GET /api/v1/progress/body")).toBeUndefined();
    await act(async () => fireEvent.press(screen.getByRole("button", { name: "Gizlilik ve rıza" })));
    await waitFor(() => expect(screen).toHavePathname("/settings/privacy"));
  });

  it("lists the records with the estimated 1RM and the gain", async () => {
    backend({
      "GET /api/v1/progress/records": () => [
        200,
        [
          {
            exercise: "back_squat",
            name: "Squat",
            load_kg: 82.5,
            reps: 6,
            on: "2026-12-09",
            e1rm: 99,
            previous_e1rm: 96.5,
          },
        ],
      ],
    });
    await open("records");
    expect(
      await screen.findByLabelText(/Squat, 82,5 kg × 6, \+2,5 kg, 9 Ara · tahmini 1TM 99 kg/),
    ).toBeTruthy();
  });

  it("compares the oldest and newest photo and uploads one from the gallery", async () => {
    jest.mocked(ImagePicker.launchImageLibraryAsync).mockResolvedValue({
      canceled: false,
      assets: [
        {
          uri: "file:///photos/a.jpg",
          width: 900,
          height: 1200,
          exif: { DateTimeOriginal: "2026:12:01 08:00:00" },
        },
      ],
    });
    const calls = backend({
      // Newest first, as the API returns them.
      "GET /api/v1/progress/photos": () => [200, [photo("p2", "2026-12-09"), photo("p1", "2026-11-16")]],
      "GET /api/v1/progress/photos/p1/file": () => [200, "x"],
      "GET /api/v1/progress/photos/p2/file": () => [200, "y"],
      "POST /api/v1/progress/photos": () => [201, photo("p3", "2026-12-01")],
    });
    await open("photos");
    expect(await screen.findByLabelText("16 Kas tarihli önden ilerleme fotoğrafı")).toBeTruthy();
    expect(screen.getByLabelText("9 Ara tarihli önden ilerleme fotoğrafı")).toBeTruthy();
    await act(async () => fireEvent.press(screen.getByRole("radio", { name: "Yandan" })));
    await act(async () => fireEvent.press(screen.getByRole("button", { name: "Galeriden seç" })));
    expect(await screen.findByText("Kaydedildi: 1 Ara · Yandan")).toBeTruthy();
    const sent = last(calls, "POST /api/v1/progress/photos")?.body as Record<string, string>;
    expect(sent).toMatchObject({ taken_on: "2026-12-01", pose: "side" });
    expect(sent.file).toBeDefined();
    await waitFor(() => expect(last(calls, "GET /api/v1/progress/photos/p1/file")).toBeTruthy());
  });

  it("says how to allow the camera when the permission is refused", async () => {
    jest
      .mocked(ImagePicker.requestCameraPermissionsAsync)
      .mockResolvedValueOnce({ granted: false } as ImagePicker.CameraPermissionResponse);
    backend({ "GET /api/v1/progress/photos": () => [200, []] });
    await open("photos");
    expect(await screen.findByText("Henüz fotoğraf yok.")).toBeTruthy();
    await act(async () => fireEvent.press(screen.getByRole("button", { name: "Kamerayla çek" })));
    expect(screen.getByText(/Kamera izni verilmedi/)).toBeTruthy();
    expect(ImagePicker.launchCameraAsync).not.toHaveBeenCalled();
  });

  it("takes the photo's day from EXIF, never from the future", () => {
    expect(takenOn({ DateTimeOriginal: "2026:11:02 10:00:00" }, "2026-12-14")).toBe("2026-11-02");
    expect(takenOn({ DateTime: "2027:01:01 00:00:00" }, "2026-12-14")).toBe("2026-12-14");
    expect(takenOn(null, "2026-12-14")).toBe("2026-12-14");
  });
});
