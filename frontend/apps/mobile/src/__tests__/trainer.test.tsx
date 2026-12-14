/**
 * M6b flows through the real router: applying to be a trainer, the trainer's home and requests,
 * availability, the portfolio, and a tapped trainer notification.
 */
import { act, fireEvent, screen, waitFor } from "@testing-library/react-native";
import * as DocumentPicker from "expo-document-picker";
import * as ImagePicker from "expo-image-picker";
import { renderRouter } from "expo-router/testing-library";
import * as SecureStore from "expo-secure-store";

import { MODE_KEY } from "../lib/auth";
import { REFRESH_KEY } from "../lib/api";
import { type Call, fakeApi, type Handler, makeMe, PAIR } from "../test-api";

const store = SecureStore as unknown as { __reset: () => void };
const BID = "cccccccc-2222-3333-4444-555555555555";

const booking = (over: object = {}) => ({
  booking_id: BID,
  role: "trainer",
  other_id: "m1",
  other_name: "Deniz Y.",
  mode: "online",
  gym: null,
  starts_at: "2027-01-05T15:00:00Z",
  minutes: 50,
  price: 650,
  status: "requested",
  note: "Dizime dikkat",
  shared_summary: null,
  canceled_by: null,
  free_cancel: true,
  ended: false,
  can_review: false,
  paid: false,
  ...over,
});
const PROFILE = {
  user_id: "u1",
  display_name: "Elif Kaya",
  headline: "",
  bio: "Teknik.",
  branches: ["yoga"],
  experience_years: 6,
  place: "online",
  city: null,
  has_photo: false,
  published: false,
  certificates: [],
  price_online: null,
  price_in_person: null,
  gyms: [],
};

function backend(trainer: string, extra: Record<string, Handler> = {}) {
  return fakeApi({
    "POST /api/v1/auth/refresh": () => [200, PAIR],
    "GET /api/v1/me": () => [200, makeMe({ trainer })],
    "GET /api/v1/catalog": () => [200, { branches: [{ slug: "yoga", tr: "Yoga", variants: [] }] }],
    "GET /api/v1/notifications/unread-count": () => [200, { unread: 0 }],
    "GET /api/v1/conversations/unread-count": () => [200, { unread: 0 }],
    "GET /api/v1/bookings": () => [200, [booking()]],
    "GET /api/v1/trainer/availability": () => [200, { slots: [{ weekday: 0, minute: 570 }] }],
    "GET /api/v1/trainer/profile": () => [200, PROFILE],
    ...extra,
  });
}
const last = (calls: Call[], key: string) =>
  [...calls].reverse().find((c) => `${c.method} ${c.path}` === key);
const press = async (name: string | RegExp, role: "button" | "checkbox" | "radio" | "tab" = "button") =>
  act(async () => fireEvent.press(screen.getByRole(role, { name })));
const type = async (label: string, value: string) =>
  act(async () => fireEvent.changeText(screen.getByLabelText(label), value));
const open = async (url: string, mode?: "trainer") => {
  if (mode) await SecureStore.setItemAsync(MODE_KEY, mode);
  await renderRouter("./app", { initialUrl: url });
};

beforeEach(async () => {
  store.__reset();
  jest.clearAllMocks();
  await SecureStore.setItemAsync(REFRESH_KEY, "r0");
});

describe("Trainer application", () => {
  it("uploads identity and certificate, then sends the application", async () => {
    jest.mocked(ImagePicker.launchImageLibraryAsync).mockResolvedValue({
      canceled: false,
      assets: [{ uri: "file:///cache/id.jpg", width: 1, height: 1 }],
    });
    jest.mocked(DocumentPicker.getDocumentAsync).mockResolvedValue({
      canceled: false,
      assets: [{ uri: "file:///cache/ryt.pdf", name: "ryt.pdf", lastModified: 0 }],
    });
    let n = 0;
    const kinds = ["id_front", "id_back", "certificate"];
    const calls = backend("none", {
      "POST /api/v1/trainer/application/documents": () => {
        const kind = kinds[n++]!;
        return [201, { document_id: `d${n}`, kind, title: kind }];
      },
      "POST /api/v1/trainer/application": () => [201, { status: "pending" }],
    });
    await open("/profile");
    await screen.findByRole("button", { name: "Başvuruya başla" });
    await press("Başvuruya başla");
    await screen.findByLabelText("T.C. kimlik no");
    await type("T.C. kimlik no", "10000000146");
    await press("Galeriden seç: Kimlik ön yüz");
    await press("Galeriden seç: Kimlik arka yüz");
    await press("Devam");
    await press("Yoga");
    await press("Dosya seç");
    await screen.findByText("certificate");
    await press("Devam");
    await type("Kısa tanıtım (0 / 400)", "Yoga ve mobilite dersleri veriyorum.");
    await press("Devam");
    for (const box of [/Hoca koşullarını/, /Kimlik ve belgelerimin/, /tıbbi teşhis/])
      await press(box, "checkbox");
    await press("Başvuruyu gönder");
    await screen.findByText("Başvurun inceleniyor");
    expect(last(calls, "POST /api/v1/trainer/application")?.body).toMatchObject({
      national_id: "10000000146",
      branches: ["yoga"],
      document_ids: ["d1", "d2", "d3"],
    });
    expect(last(calls, "POST /api/v1/trainer/application/documents")?.body).toMatchObject({
      kind: "certificate",
      title: "ryt.pdf",
    });
  });
});

describe("Trainer mode", () => {
  it("takes a tapped trainer notification into trainer mode and accepts a request", async () => {
    const calls = backend("approved", { [`POST /api/v1/bookings/${BID}/accept`]: () => [200, {}] });
    await open("/open-trainer");
    await waitFor(() => expect(screen).toHavePathname("/trainer"));
    expect(await screen.findByText("1 yeni talep")).toBeTruthy();
    await press(/^1 yeni talep/);
    await screen.findByText("“Dizime dikkat”");
    await press("Kabul et");
    await waitFor(() => expect(last(calls, `POST /api/v1/bookings/${BID}/accept`)).toBeTruthy());
  });

  it("sends a member without the trainer role to the profile", async () => {
    backend("none");
    await open("/open-trainer");
    await waitFor(() => expect(screen).toHavePathname("/profile"));
  });

  it("opens hours for a day and keeps half hours set elsewhere", async () => {
    const calls = backend("approved", {
      "PUT /api/v1/trainer/availability": (body) => [200, body as object],
    });
    await open("/availability", "trainer");
    await screen.findByText("Haftada 1 açık saat");
    expect(screen.getByLabelText("Pzt 09:30").props.value).toBe(true);
    await press(/^Sal,/, "tab");
    await act(async () => fireEvent(screen.getByLabelText("Sal 18:00"), "valueChange", true));
    await press("Kaydet");
    await screen.findByText("Kaydedildi");
    expect(last(calls, "PUT /api/v1/trainer/availability")?.body).toEqual({
      slots: [
        { weekday: 0, minute: 570 },
        { weekday: 1, minute: 1080 },
      ],
    });
  });

  it("saves prices and publishes the portfolio", async () => {
    const calls = backend("approved", {
      "PATCH /api/v1/trainer/profile": (body) => [200, { ...PROFILE, ...(body as object) }],
    });
    await open("/trainer/portfolio", "trainer");
    await screen.findByLabelText("Online ders ücreti (₺)");
    await type("Online ders ücreti (₺)", "650 TL");
    await press("Kaydet");
    await screen.findByText("Kaydedildi");
    expect(last(calls, "PATCH /api/v1/trainer/profile")?.body).toMatchObject({
      price_online: 650,
      price_in_person: null,
      city: null,
    });
    await press("Yayınla");
    await screen.findByText("Profilin yayında: öğrenciler seni Keşfet'te görüyor.");
    expect(last(calls, "PATCH /api/v1/trainer/profile")?.body).toEqual({ published: true });
  });
});
