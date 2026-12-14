/** M9b flows: upload a lesson video, cut a clip with a member's consent, share it, and decide. */
import { act, fireEvent, screen, waitFor } from "@testing-library/react-native";
import { renderRouter } from "expo-router/testing-library";
import { File } from "expo-file-system";
import * as ImagePicker from "expo-image-picker";
import * as SecureStore from "expo-secure-store";
import * as Sharing from "expo-sharing";

import { MODE_KEY } from "../lib/auth";
import { REFRESH_KEY } from "../lib/api";
import { type Call, fakeApi, type Handler, makeMe, PAIR } from "../test-api";

const store = SecureStore as unknown as { __reset: () => void };
const upload = (File as unknown as { upload: jest.Mock }).upload;
const download = (File as unknown as { downloadFileAsync: jest.Mock }).downloadFileAsync;
const gallery = ImagePicker.launchImageLibraryAsync as jest.Mock;

const SOURCE = {
  source_id: "s1",
  title: "Salı dersi",
  status: "ready",
  size_bytes: 1_000_000,
  duration_s: 95,
  highlights: [{ start: 10, end: 40, score: 82, reason: "energetic" }],
  error: null,
  created_at: "2026-12-01T10:00:00Z",
  raw_expires_at: "2026-12-31T10:00:00Z",
  preview_url: "/api/v1/media/shorts/src/s1?exp=1&sig=a",
};
const clip = (over: object = {}) => ({
  clip_id: "c1",
  source_id: "s1",
  title: "Diz açısı",
  start_s: 10,
  end_s: 40,
  hook: "",
  caption: "",
  style: "bold",
  audio: "original",
  solo: false,
  consents_requested: 1,
  portfolio: false,
  status: "ready",
  error: null,
  created_at: "2026-12-01T10:00:00Z",
  consents: { pending: 0, approved: 1, declined: 0 },
  publishable: true,
  video_url: "/api/v1/media/shorts/clip/c1?exp=1&sig=a",
  download_url: "/api/v1/media/shorts/dl/c1?exp=1&sig=a",
  ...over,
});
const REQUEST = {
  consent_id: "k1",
  clip_id: "c1",
  clip_title: "Diz açısı",
  trainer_name: "Elif Kaya",
  status: "pending",
  created_at: "2026-12-01T10:00:00Z",
  video_url: "/api/v1/media/shorts/clip/c1?exp=1&sig=a",
};

function backend(extra: Record<string, Handler> = {}, trainer = "approved") {
  return fakeApi({
    "POST /api/v1/auth/refresh": () => [200, PAIR],
    "GET /api/v1/me": () => [200, makeMe({ trainer })],
    "GET /api/v1/notifications/unread-count": () => [200, { unread: 0 }],
    "GET /api/v1/conversations/unread-count": () => [200, { unread: 0 }],
    "GET /api/v1/trainer/shorts/sources": () => [200, [SOURCE]],
    "GET /api/v1/trainer/shorts/clips": () => [200, [clip()]],
    "GET /api/v1/trainer/shorts/students": () => [200, [{ user_id: "m1", name: "Deniz Y." }]],
    "POST /api/v1/trainer/shorts/sources/s1/clips": () => [202, clip({ clip_id: "c2" })],
    "PATCH /api/v1/trainer/shorts/clips/c1": () => [200, clip({ portfolio: true })],
    ...extra,
  });
}
const last = (calls: Call[], key: string) =>
  [...calls].reverse().find((c) => `${c.method} ${c.path}` === key);
const press = async (name: string | RegExp, role: "button" | "checkbox" | "radio" = "button") =>
  act(async () => fireEvent.press(screen.getByRole(role, { name })));
const type = async (label: string, value: string) =>
  act(async () => fireEvent.changeText(screen.getByLabelText(label), value));
const open = async (initialUrl: string, mode = "trainer") => {
  await SecureStore.setItemAsync(REFRESH_KEY, "r0");
  await SecureStore.setItemAsync(MODE_KEY, mode);
  await renderRouter("./app", { initialUrl });
};

beforeEach(() => {
  store.__reset();
  jest.clearAllMocks();
});

test("a gallery video is uploaded from disk with the session token", async () => {
  backend();
  gallery.mockResolvedValueOnce({
    canceled: false,
    assets: [
      { uri: "file:///cache/sali.mov", fileName: "sali.mov", fileSize: 2048, mimeType: "video/quicktime" },
    ],
  });
  upload.mockResolvedValueOnce({ status: 202, body: JSON.stringify({ source_id: "s1" }), headers: {} });
  await open("/shorts");
  await waitFor(() => screen.getByText("Salı dersi"));
  await press("Galeriden seç");
  await press("Yükle");
  await waitFor(() => expect(upload).toHaveBeenCalled());
  const [url, options] = upload.mock.calls[0] as [string, Record<string, unknown>];
  expect(url).toMatch(/\/api\/v1\/trainer\/shorts\/sources$/);
  expect(options).toMatchObject({
    fieldName: "file",
    mimeType: "video/quicktime",
    parameters: { title: "sali" },
    headers: { Authorization: "Bearer a1" },
  });
});

test("an oversized video is refused and a failed upload says why", async () => {
  backend();
  const pick = (fileSize: number) =>
    gallery.mockResolvedValueOnce({
      canceled: false,
      assets: [{ uri: "file:///cache/x.mp4", fileName: "uzun.mp4", fileSize }],
    });
  await open("/shorts");
  await waitFor(() => screen.getByText("Salı dersi"));
  pick(600 * 1024 * 1024);
  await press("Galeriden seç");
  screen.getByText("Video 500 MB'tan büyük.");
  expect(screen.queryByRole("button", { name: "Yükle" })).toBeNull();

  pick(2048);
  upload.mockResolvedValueOnce({
    status: 503,
    body: '{"detail":"video_processing_unavailable"}',
    headers: {},
  });
  await press("Galeriden seç");
  await press("Yükle");
  await waitFor(() => screen.getByText("Video işleme şu an kullanılamıyor."));
});

test("a clip with a member is created, shown in the portfolio and shared", async () => {
  const calls = backend();
  await open("/shorts");
  await waitFor(() => screen.getByText("Salı dersi"));
  await press(/Salı dersi/, "radio");
  await press(/0:10 – 0:40/, "radio");
  await press("Yalnızca ben varım", "checkbox");
  expect(screen.getByRole("button", { name: "Klibi oluştur" })).toBeDisabled();
  await press("Deniz Y.", "checkbox");
  await type("Bitiş (sn)", "75");
  expect(screen.getByRole("button", { name: "Klibi oluştur" })).toBeDisabled(); // 65 s is too long
  await type("Bitiş (sn)", "45");
  await type("Giriş cümlesi (ilk 2 saniye)", "Dizine dikkat");
  await press("Klibi oluştur");
  await waitFor(() => screen.getByText("Klip sıraya alındı; birkaç dakika içinde hazır olur."));
  expect(last(calls, "POST /api/v1/trainer/shorts/sources/s1/clips")!.body).toEqual({
    title: "Salı dersi · 1",
    start_s: 10,
    end_s: 45,
    hook: "Dizine dikkat",
    caption: "",
    style: "bold",
    audio: "original",
    solo: false,
    member_ids: ["m1"],
  });

  await press("Portfolyomda göster", "checkbox");
  expect(last(calls, "PATCH /api/v1/trainer/shorts/clips/c1")!.body).toEqual({ portfolio: true });
  await press("MP4 indir: Diz açısı");
  await waitFor(() => expect(Sharing.shareAsync).toHaveBeenCalled());
  expect(download.mock.calls[0]![0]).toMatch(/\/media\/shorts\/dl\/c1/);
});

test("a member approves a video they appear in", async () => {
  let status = "pending";
  const calls = backend(
    {
      "GET /api/v1/shorts/consents": () => [200, [{ ...REQUEST, status }]],
      "POST /api/v1/shorts/consents/k1": () => {
        status = "approved";
        return [200, { ...REQUEST, status }];
      },
    },
    "none",
  );
  await open("/video-consents", "member");
  await waitFor(() => screen.getByText("Elif Kaya · Diz açısı"));
  await press("Onay veriyorum: Diz açısı");
  await waitFor(() => screen.getByRole("button", { name: "Onayımı geri al: Diz açısı" }));
  expect(last(calls, "POST /api/v1/shorts/consents/k1")!.body).toEqual({ approve: true });
});
