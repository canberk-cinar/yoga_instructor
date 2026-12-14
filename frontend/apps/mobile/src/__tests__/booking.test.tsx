/**
 * M6a flows through the real router: explore (map, gym, trainers), a portfolio, booking a lesson,
 * and the member's bookings (pay, cancel, review).
 */
import { act, fireEvent, screen, waitFor } from "@testing-library/react-native";
import { renderRouter } from "expo-router/testing-library";
import * as SecureStore from "expo-secure-store";
import * as WebBrowser from "expo-web-browser";
import { Alert } from "react-native";

import { REFRESH_KEY } from "../lib/api";
import { type Call, fakeApi, type Handler, makeMe, PAIR } from "../test-api";

jest.mock("expo-web-browser", () => ({ openBrowserAsync: jest.fn(async () => ({ type: "dismiss" })) }));

const store = SecureStore as unknown as { __reset: () => void };
const TID = "aaaaaaaa-2222-3333-4444-555555555555";
const GID = "bbbbbbbb-2222-3333-4444-555555555555";

const TRAINER = {
  user_id: TID,
  display_name: "Elif Kaya",
  headline: "Fonksiyonel antrenman",
  bio: "Teknik ve mobilite.",
  branches: ["yoga:vinyasa"],
  experience_years: 6,
  place: "both",
  city: "İstanbul",
  has_photo: false,
  published: true,
  certificates: ["RYT-200"],
  price_online: 650,
  price_in_person: 800,
  rating_avg: 4.9,
  rating_count: 3,
  lessons: 12,
  gyms: [{ gym_id: GID, name: "Sahil Pilates" }],
  shorts: [],
};
const GYM = {
  gym_id: GID,
  name: "Sahil Pilates",
  lat: 40.99,
  lon: 29.03,
  address: "Moda Cd. 1",
  district: "Kadıköy",
  trainers: 1,
};
const booking = (over: object = {}) => ({
  booking_id: "cccccccc-2222-3333-4444-555555555555",
  role: "member",
  other_id: TID,
  other_name: "Elif Kaya",
  mode: "online",
  gym: null,
  starts_at: "2027-01-05T15:00:00Z",
  minutes: 50,
  price: 650,
  status: "confirmed",
  note: null,
  shared_summary: null,
  canceled_by: null,
  free_cancel: true,
  ended: false,
  can_review: false,
  paid: false,
  ...over,
});
const BID = booking().booking_id;

function backend(extra: Record<string, Handler> = {}) {
  return fakeApi({
    "POST /api/v1/auth/refresh": () => [200, PAIR],
    "GET /api/v1/me": () => [200, makeMe()],
    "GET /api/v1/catalog": () => [
      200,
      {
        branches: [
          { slug: "yoga", category: "mind", tr: "Yoga", variants: [{ slug: "vinyasa", tr: "Vinyasa" }] },
        ],
      },
    ],
    "GET /api/v1/gyms": () => [200, [GYM]],
    [`GET /api/v1/gyms/${GID}`]: () => [200, { ...GYM, tags: {}, trainer_ids: [TID] }],
    "GET /api/v1/trainers": () => [200, [TRAINER]],
    [`GET /api/v1/trainers/${TID}`]: () => [200, TRAINER],
    [`GET /api/v1/trainers/${TID}/reviews`]: () => [200, { items: [] }],
    [`GET /api/v1/trainers/${TID}/slots`]: () => [
      200,
      {
        modes: { online: 650, in_person: 800 },
        minutes: 50,
        gyms: [{ gym_id: GID, name: "Sahil Pilates" }],
        slots: [
          { starts_at: "2027-01-05T06:00:00Z", taken: true },
          { starts_at: "2027-01-05T15:00:00Z", taken: false },
        ],
      },
    ],
    ...extra,
  });
}
const last = (calls: Call[], key: string) =>
  [...calls].reverse().find((c) => `${c.method} ${c.path}` === key);
const press = async (name: string | RegExp, role: "button" | "checkbox" | "radio" = "button") =>
  act(async () => fireEvent.press(screen.getByRole(role, { name })));
const open = async (url: string) => {
  await renderRouter("./app", { initialUrl: url });
};

beforeEach(async () => {
  store.__reset();
  jest.clearAllMocks();
  await SecureStore.setItemAsync(REFRESH_KEY, "r0");
});

describe("Explore", () => {
  it("asks for the area the map shows and opens a gym", async () => {
    const calls = backend();
    await open("/explore");
    await screen.findByText("Sahil Pilates");
    await act(async () =>
      fireEvent(screen.getByTestId("map"), "regionDidChange", {
        nativeEvent: { bounds: [28.0, 40.0, 31.0, 42.0] },
      }),
    );
    // clamped to the API's one degree per side
    await waitFor(() => expect(calls.filter((c) => c.path === "/api/v1/gyms")).toHaveLength(2));
    await press(/Sahil Pilates.*Burada/);
    await waitFor(() => expect(screen).toHavePathname(`/gyms/${GID}`));
    expect(await screen.findByText("Elif Kaya")).toBeTruthy();
  });

  it("lists trainers and starts a conversation from a portfolio", async () => {
    const conv = "dddddddd-2222-3333-4444-555555555555";
    const calls = backend({
      "POST /api/v1/conversations": () => [201, { conversation_id: conv }],
      "GET /api/v1/conversations": () => [200, []],
      [`GET /api/v1/conversations/${conv}/messages`]: () => [200, []],
    });
    await open("/explore");
    await press("Hocalar", "radio");
    await screen.findByText("Elif Kaya");
    expect(screen.getByText("Yoga · Vinyasa")).toBeTruthy();
    await press(/Elif Kaya/);
    await screen.findByText("Teknik ve mobilite.");
    await press("Mesaj gönder");
    await waitFor(() => expect(screen).toHavePathname(`/messages/${conv}`));
    expect(last(calls, "POST /api/v1/conversations")?.body).toEqual({ trainer_id: TID });
  });
});

describe("Booking", () => {
  it("requests an in-person hour after accepting the policy", async () => {
    const calls = backend({ "POST /api/v1/bookings": () => [201, booking({ status: "requested" })] });
    await open(`/trainers/${TID}/book`);
    await screen.findByText("Elif Kaya ile 50 dakikalık ders.");
    await press("Salonda", "radio");
    const taken = screen.getByRole("button", { name: "09:00" });
    expect(taken.props.accessibilityState.disabled).toBe(true);
    await press("18:00");
    expect(screen.getByRole("button", { name: "Talep gönder" }).props.accessibilityState.disabled).toBe(true);
    await press(/İptal koşullarını okudum/, "checkbox");
    await press("Talep gönder");
    await screen.findByText("Elif Kaya onayladığında bildirim alacaksın.");
    expect(last(calls, "POST /api/v1/bookings")?.body).toEqual({
      trainer_id: TID,
      starts_at: "2027-01-05T15:00:00Z",
      mode: "in_person",
      gym_id: GID,
      note: null,
      share_program: false,
      accept_policy: true,
    });
  });

  it("pays in the browser and cancels after asking", async () => {
    const alert = jest
      .spyOn(Alert, "alert")
      .mockImplementation((_t, _m, buttons) => buttons?.[1]?.onPress?.());
    const calls = backend({
      "GET /api/v1/bookings": () => [200, [booking()]],
      [`POST /api/v1/payments/booking/${BID}`]: () => [
        201,
        { order_id: "o1", page_url: "https://pay.example/x", amount: 65000 },
      ],
      [`POST /api/v1/bookings/${BID}/cancel`]: () => [200, {}],
    });
    await open("/bookings");
    await screen.findByText("Elif Kaya");
    await press("Öde · ₺650");
    await waitFor(() => expect(WebBrowser.openBrowserAsync).toHaveBeenCalledWith("https://pay.example/x"));
    await press("İptal et");
    await waitFor(() => expect(last(calls, `POST /api/v1/bookings/${BID}/cancel`)).toBeTruthy());
    expect(alert).toHaveBeenCalled();
    alert.mockRestore();
  });

  it("reviews a finished lesson", async () => {
    const calls = backend({
      "GET /api/v1/bookings": () => [
        200,
        [booking({ status: "completed", ended: true, can_review: true, paid: true })],
      ],
      [`POST /api/v1/bookings/${BID}/review`]: () => [201, {}],
    });
    await open("/bookings");
    await screen.findByText("Geçmiş");
    await press("Değerlendir");
    await press("5 yıldız");
    await press("Gönder");
    await waitFor(() =>
      expect(last(calls, `POST /api/v1/bookings/${BID}/review`)?.body).toEqual({ rating: 5, comment: null }),
    );
  });
});
